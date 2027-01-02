"""从插件地址 / 名称 / @作者/作品@版本号 安装插件。

支持：
- AI Assistant 原生插件 JSON（prompt / tool）
- Claude Code 插件（.claude-plugin/plugin.json、skills、commands、agents）
- Kimi Code / Kimi Work 插件（kimi.plugin.json、.kimi-plugin/plugin.json、skills、commands、systemPrompt）
- Kimi 旧式工具插件（plugin.json 的 tools 数组，参数经 stdin JSON 传入脚本）
- 只有 SKILL.md / skills 的通用技能包

输入可以是 npm 包名（如 foo、@author/foo@1.2.3）、HTTP(S) 地址、GitHub 仓库地址、
或本机目录 / .json / .zip / .tgz / .tar.gz。DSH 插件依赖 DSH 的 Cordis 运行时，会明确报错。
"""
from __future__ import annotations

import io
import json
import os
import re
import shlex
import shutil
import stat
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from .netutil import build_opener
from .paths import PLUGINS_DIR

MAX_DOWNLOAD = 40 * 1024 * 1024
MAX_EXTRACT = 80 * 1024 * 1024
MAX_FILES = 3000
MAX_PROMPT = 100_000
_UA = "AI-Assistant-Plugin-Installer/1.0"
_NPM_NAME_RE = re.compile(r"^(?:@[A-Za-z0-9][A-Za-z0-9._~-]*/)?[A-Za-z0-9][A-Za-z0-9._~-]*$")
_VER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+~^-]*$")
_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")
_TOOL_RE = re.compile(r"^[a-z][a-z0-9_]{2,39}$")


def _u(base: str, *parts: str) -> str:
    return "/".join([base.rstrip("/"), *(p.strip("/") for p in parts)])


# --------------------------------------------------------------------------- #
# 下载与解包
# --------------------------------------------------------------------------- #
def _download(url: str) -> tuple[bytes, str]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("插件地址只支持 http:// 或 https:// 链接")
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": "*/*"})
    try:
        with build_opener(url).open(req, timeout=25) as resp:
            length = resp.headers.get("Content-Length")
            if length and length.isdigit() and int(length) > MAX_DOWNLOAD:
                raise ValueError(f"插件文件过大（上限 {MAX_DOWNLOAD // 1024 // 1024} MB）")
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_DOWNLOAD:
                    raise ValueError(f"插件文件过大（上限 {MAX_DOWNLOAD // 1024 // 1024} MB）")
                chunks.append(chunk)
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            return b"".join(chunks), ctype
    except urllib.error.HTTPError as e:
        raise ValueError(f"下载插件失败：HTTP {e.code}（{url}）") from e
    except urllib.error.URLError as e:
        raise ValueError(f"下载插件失败：{e.reason}") from e
    except TimeoutError as e:
        raise ValueError("下载插件超时，请检查网络后重试") from e


def _safe_target(dest: Path, name: str) -> Path:
    clean = name.replace("\\", "/")
    parts = PurePosixPath(clean).parts
    if not parts or clean.startswith("/") or ".." in parts:
        raise ValueError("插件压缩包包含不安全的路径")
    target = (dest.joinpath(*parts)).resolve()
    try:
        target.relative_to(dest.resolve())
    except ValueError as e:
        raise ValueError("插件压缩包包含不安全的路径") from e
    return target


def _extract_zip(data: bytes, dest: Path) -> None:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise ValueError("插件压缩包不是有效的 zip 文件") from e
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_FILES:
            raise ValueError(f"插件压缩包文件过多（上限 {MAX_FILES} 个）")
        total = sum(max(0, i.file_size) for i in infos)
        if total > MAX_EXTRACT:
            raise ValueError(f"插件解压后体积过大（上限 {MAX_EXTRACT // 1024 // 1024} MB）")
        for info in infos:
            target = _safe_target(dest, info.filename)
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                continue
            if info.is_dir() or info.filename.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, target.open("wb") as out:
                shutil.copyfileobj(src, out)


def _extract_tar(data: bytes, dest: Path) -> None:
    try:
        tf = tarfile.open(fileobj=io.BytesIO(data), mode="r:*")
    except tarfile.TarError as e:
        raise ValueError("插件压缩包不是有效的 tar 文件") from e
    with tf:
        members = tf.getmembers()
        if len(members) > MAX_FILES:
            raise ValueError(f"插件压缩包文件过多（上限 {MAX_FILES} 个）")
        total = sum(max(0, m.size) for m in members if m.isfile())
        if total > MAX_EXTRACT:
            raise ValueError(f"插件解压后体积过大（上限 {MAX_EXTRACT // 1024 // 1024} MB）")
        for m in members:
            if not (m.isfile() or m.isdir()):
                continue
            target = _safe_target(dest, m.name)
            if m.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            src = tf.extractfile(m)
            if src is None:
                continue
            with src, target.open("wb") as out:
                shutil.copyfileobj(src, out)
            try:
                mode = m.mode & 0o777
                if mode:
                    os.chmod(target, mode | 0o600)
            except Exception:
                pass


def _extract_archive(data: bytes, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    if data[:4] == b"PK\x03\x04":
        _extract_zip(data, dest)
        return
    if data[:2] == b"\x1f\x8b" or tarfile.is_tarfile(io.BytesIO(data)):
        _extract_tar(data, dest)
        return
    raise ValueError("无法识别的插件压缩包（支持 zip / tar.gz / tgz / tar）")


def _loads_json(data: bytes, label: str) -> Any:
    try:
        return json.loads(data.decode("utf-8-sig"))
    except Exception as e:
        raise ValueError(f"{label} 不是合法的 JSON：{e}") from e


def _read_json(path: Path) -> Any:
    try:
        data = path.read_bytes()
    except Exception as e:
        raise ValueError(f"读取插件清单失败：{path.name}（{e}）") from e
    if len(data) > 2 * 1024 * 1024:
        raise ValueError(f"插件清单过大：{path.name}")
    return _loads_json(data, path.name)


# --------------------------------------------------------------------------- #
# 输入解析
# --------------------------------------------------------------------------- #
def _parse_npm_spec(spec: str) -> tuple[str, str] | None:
    if spec.startswith("@"):
        rest = spec[1:]
        if "/" not in rest:
            return None
        scope, tail = rest.split("/", 1)
        if "@" in tail:
            name_part, version = tail.rsplit("@", 1)
        else:
            name_part, version = tail, "latest"
        name = "@" + scope + "/" + name_part
    else:
        if "/" in spec:
            return None
        if "@" in spec:
            name, version = spec.rsplit("@", 1)
        else:
            name, version = spec, "latest"
    version = (version or "latest").strip()
    if not _NPM_NAME_RE.fullmatch(name) or not _VER_RE.fullmatch(version) or len(version) > 80:
        return None
    return name, version


def _npm_manifest(name: str, version: str) -> dict:
    quoted_name = urllib.parse.quote(name, safe="")
    quoted_ver = urllib.parse.quote(version, safe="")
    url = f"https://registry.npmjs.org/{quoted_name}/{quoted_ver}"
    data, _ = _download(url)
    try:
        obj = json.loads(data.decode("utf-8"))
    except Exception as e:
        raise ValueError(f"npm 返回的插件信息无法解析：{e}") from e
    if not isinstance(obj, dict) or not obj.get("dist", {}).get("tarball"):
        raise ValueError(f"npm 上找不到插件「{name}」的版本「{version}」")
    return obj


def _github_target(url: str) -> tuple[str, str] | None:
    """把 github.com 仓库或 tree 地址转成 (下载地址, 子目录)。"""
    if url.lower().startswith("github:"):
        rest = url[7:].strip().strip("/")
        parts = rest.split("/")
        if len(parts) < 2:
            return None
        return f"https://api.github.com/repos/{parts[0]}/{parts[1].removesuffix('.git')}/tarball", ""
    p = urllib.parse.urlparse(url)
    if p.netloc.lower() not in ("github.com", "www.github.com"):
        return None
    parts = [x for x in p.path.strip("/").split("/") if x]
    if len(parts) < 2:
        return None
    owner, repo = parts[0], parts[1].removesuffix(".git")
    if len(parts) >= 4 and parts[2] == "tree":
        branch = urllib.parse.quote(parts[3], safe="")
        subdir = "/".join(parts[4:])
        return f"https://codeload.github.com/{owner}/{repo}/tar.gz/refs/heads/{branch}", subdir
    if len(parts) == 2:
        return f"https://api.github.com/repos/{owner}/{repo}/tarball", ""
    # blob/raw 等其它 GitHub 页面不当作插件包
    return None


def _has_manifest(root: Path) -> bool:
    if not root.is_dir():
        return False
    return any(
        (root / rel).exists()
        for rel in (
            ".claude-plugin/plugin.json",
            "kimi.plugin.json",
            ".kimi-plugin/plugin.json",
            "plugin.json",
            "SKILL.md",
            "skills",
            "package.json",
        )
    )


def _find_plugin_root(base: Path, subdir: str = "") -> Path:
    root = (base / subdir).resolve() if subdir else base.resolve()
    try:
        root.relative_to(base.resolve())
    except ValueError as e:
        raise ValueError("插件地址中的子目录不在仓库内") from e
    if not root.exists():
        raise ValueError("插件地址中的子目录不存在")
    if root.is_file():
        root = root.parent
    if any((root / rel).exists() for rel in (".claude-plugin/plugin.json", "kimi.plugin.json", ".kimi-plugin/plugin.json", "plugin.json", "SKILL.md", "skills")):
        return root
    if (root / "package.json").is_file():
        return root
    # 常见的压缩包单顶层目录
    dirs = [d for d in sorted(root.iterdir()) if d.is_dir() and d.name not in ("__MACOSX", ".git")]
    if len(dirs) == 1 and _has_manifest(dirs[0]):
        return dirs[0]
    # 仓库根目录没有清单时，检查一级子目录（Kimi 多插件仓库布局）
    candidates = [d for d in dirs if _has_manifest(d)]
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        raise ValueError("这个地址里包含多个插件，请粘贴具体插件子目录的地址")
    return root


# --------------------------------------------------------------------------- #
# 清单识别与内容读取
# --------------------------------------------------------------------------- #
def _frontmatter_and_body(text: str) -> tuple[dict[str, str], str]:
    text = text.lstrip("\ufeff")
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return {}, text
    meta: dict[str, str] = {}
    for line in lines[1:end]:
        if ":" in line and not line.lstrip().startswith("#"):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"').strip("'")
    body = "\n".join(lines[end + 1 :]).strip()
    return meta, body


def _read_text_file(path: Path, limit: int = 80_000) -> str:
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except Exception:
        return ""
    if len(text) > limit:
        return text[:limit] + "\n…（内容过长，已截断）"
    return text


def _resolve_inside(root: Path, rel: str) -> Path:
    p = Path(rel)
    if p.is_absolute():
        raise ValueError(f"插件清单使用了不安全的绝对路径：{rel}")
    target = (root / p).resolve()
    try:
        target.relative_to(root.resolve())
    except ValueError as e:
        raise ValueError(f"插件清单引用了插件目录之外的路径：{rel}") from e
    return target


def _collect_md(path: Path, root: Path, pattern: str = "*.md") -> list[Path]:
    path = _resolve_inside(root, str(path)) if not path.is_absolute() else path.resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError as e:
        raise ValueError("插件清单引用了插件目录之外的路径") from e
    if not path.exists():
        return []
    if path.is_file():
        return [path] if path.suffix.lower() == ".md" else []
    if path.is_dir():
        return sorted(p for p in path.rglob(pattern) if p.is_file())
    return []


def _path_values(raw: Any) -> list[str]:
    if isinstance(raw, str) and raw.strip():
        return [raw.strip()]
    if isinstance(raw, list):
        return [x.strip() for x in raw if isinstance(x, str) and x.strip()]
    return []


def _append_md_sections(sections: list[str], title_prefix: str, files: list[Path], root: Path) -> None:
    seen: set[Path] = set()
    for file in files:
        try:
            rp = file.resolve()
            rp.relative_to(root.resolve())
        except Exception:
            continue
        if rp in seen:
            continue
        seen.add(rp)
        meta, body = _frontmatter_and_body(_read_text_file(rp))
        if not body and not meta:
            continue
        try:
            rel = rp.relative_to(root.resolve()).as_posix()
        except Exception:
            rel = rp.name
        name = meta.get("name") or (rp.parent.name if rp.name.lower() == "skill.md" else rp.stem)
        desc = meta.get("description") or ""
        title = f"## {title_prefix}：{name}"
        if len(rel) > 1:
            title += f"（{rel}）"
        chunk = title + "\n"
        if desc:
            chunk += f"说明：{desc}\n"
        chunk += body.strip()
        sections.append(chunk.strip())


def _prompt_from_sections(meta_name: str, version: str, description: str, sections: list[str], resource_root: Path | None, extra_notes: list[str]) -> str:
    parts: list[str] = [f"【插件：{meta_name}{(' v' + version) if version else ''}】"]
    if description:
        parts.append(description.strip())
    if resource_root is not None:
        parts.append(f"插件资源目录（可用文件/终端工具读取其中的脚本与参考文件）：{resource_root}")
    parts.extend(extra_notes)
    parts.extend(sections)
    text = "\n\n".join(p for p in parts if p and p.strip())
    if len(text) > MAX_PROMPT:
        text = text[: MAX_PROMPT - 30].rstrip() + "\n\n…（插件内容过长，已截断）"
    return text


def _claude_prompt(root: Path, manifest_path: Path, warnings: list[str]) -> dict:
    manifest = _read_json(manifest_path)
    if not isinstance(manifest, dict):
        raise ValueError("Claude 插件清单必须是 JSON 对象")
    name = str(manifest.get("displayName") or manifest.get("name") or root.name).strip() or root.name
    version = str(manifest.get("version") or "")
    description = str(manifest.get("description") or "")
    sections: list[str] = []

    # Skills
    skill_paths = _path_values(manifest.get("skills"))
    if not skill_paths and (root / "skills").is_dir():
        skill_paths = ["skills"]
    skill_files: list[Path] = []
    for rel in skill_paths:
        base = _resolve_inside(root, rel)
        if base.is_file():
            if base.name.lower() == "skill.md":
                skill_files.append(base)
        elif base.is_dir():
            found = sorted(base.rglob("SKILL.md"))
            skill_files.extend(found or sorted(base.rglob("*.md")))
    if (root / "SKILL.md").is_file():
        skill_files.insert(0, root / "SKILL.md")
    _append_md_sections(sections, "Skill", skill_files, root)

    # Commands
    inline_commands: list[tuple[str, str, str]] = []
    raw_commands = manifest.get("commands")
    command_files: list[Path] = []
    if isinstance(raw_commands, dict):
        for key, entry in raw_commands.items():
            if isinstance(entry, dict):
                content = entry.get("content")
                source = entry.get("source")
                desc = str(entry.get("description") or "")
                if isinstance(content, str) and content.strip():
                    inline_commands.append((str(key), desc, content.strip()))
                if isinstance(source, str) and source.strip():
                    command_files.extend(_collect_md(Path(source), root))
            elif isinstance(entry, str) and entry.strip():
                command_files.extend(_collect_md(Path(entry), root))
    else:
        for rel in _path_values(raw_commands):
            command_files.extend(_collect_md(Path(rel), root))
    if not raw_commands and (root / "commands").is_dir():
        command_files.extend(_collect_md(Path("commands"), root))
    for cmd_name, desc, body in inline_commands:
        sections.append(f"## 命令：{cmd_name}\n" + (f"说明：{desc}\n" if desc else "") + body)
    _append_md_sections(sections, "命令", command_files, root)

    # Agents
    agent_paths = _path_values(manifest.get("agents"))
    if not agent_paths and (root / "agents").is_dir():
        agent_paths = ["agents"]
    agent_files: list[Path] = []
    for rel in agent_paths:
        agent_files.extend(_collect_md(Path(rel), root))
    _append_md_sections(sections, "Agent", agent_files, root)

    for key, label in (
        ("hooks", "hooks"),
        ("mcpServers", "MCP servers"),
        ("lspServers", "LSP servers"),
        ("outputStyles", "outputStyles"),
        ("themes", "themes"),
        ("monitors", "monitors"),
    ):
        if manifest.get(key):
            warnings.append(f"已忽略 Claude 插件的 {label}（AI Assistant 当前不运行 Claude Code 生命周期/MCP/LSP）")
    if not sections:
        raise ValueError("这个 Claude 插件没有可转换的 skills / commands / agents 内容（可能只包含 hooks 或 MCP servers）")
    return {
        "name": name[:60],
        "description": (description or "Claude Code 插件")[:300],
        "version": version,
        "prompt": _prompt_from_sections(name, version, description, sections, root if any(root.iterdir()) else None, []),
    }


def _kimi_prompt(root: Path, manifest_path: Path, warnings: list[str]) -> dict:
    manifest = _read_json(manifest_path)
    if not isinstance(manifest, dict):
        raise ValueError("Kimi 插件清单必须是 JSON 对象")
    interface = manifest.get("interface") if isinstance(manifest.get("interface"), dict) else {}
    name = str(interface.get("displayName") or manifest.get("name") or root.name).strip() or root.name
    version = str(manifest.get("version") or "")
    description = str(interface.get("shortDescription") or manifest.get("description") or "")
    sections: list[str] = []

    system_prompt = manifest.get("systemPrompt")
    if isinstance(system_prompt, str) and system_prompt.strip():
        sections.append("## 系统提示词\n" + system_prompt.strip())
    sp_path = manifest.get("systemPromptPath")
    if isinstance(sp_path, str) and sp_path.strip():
        p = _resolve_inside(root, sp_path)
        if p.is_file():
            text = _read_text_file(p, 32_768).strip()
            if text:
                sections.append("## 系统提示词（SYSTEM.md）\n" + text)
    skill_instructions = manifest.get("skillInstructions")
    if isinstance(skill_instructions, str) and skill_instructions.strip():
        sections.append("## 插件使用说明\n" + skill_instructions.strip())

    # Skills
    skill_paths = _path_values(manifest.get("skills"))
    if not skill_paths and (root / "skills").is_dir():
        skill_paths = ["skills"]
    skill_files: list[Path] = []
    for rel in skill_paths:
        base = _resolve_inside(root, rel)
        if base.is_file():
            if base.name.lower() == "skill.md":
                skill_files.append(base)
        elif base.is_dir():
            found = sorted(base.rglob("SKILL.md"))
            skill_files.extend(found or sorted(base.rglob("*.md")))
    if (root / "SKILL.md").is_file():
        skill_files.insert(0, root / "SKILL.md")
    _append_md_sections(sections, "Skill", skill_files, root)

    # Commands
    command_files: list[Path] = []
    raw_commands = manifest.get("commands")
    if isinstance(raw_commands, dict):
        for key, entry in raw_commands.items():
            if isinstance(entry, str):
                command_files.extend(_collect_md(Path(entry), root))
            elif isinstance(entry, dict) and isinstance(entry.get("source"), str):
                command_files.extend(_collect_md(Path(entry["source"]), root))
            elif isinstance(entry, dict) and isinstance(entry.get("content"), str):
                sections.append(f"## 命令：{key}\n{entry['content'].strip()}")
    else:
        for rel in _path_values(raw_commands):
            command_files.extend(_collect_md(Path(rel), root))
    if not raw_commands and (root / "commands").is_dir():
        command_files.extend(_collect_md(Path("commands"), root))
    _append_md_sections(sections, "命令", command_files, root)

    # Agents
    agent_paths = _path_values(manifest.get("agents"))
    if not agent_paths and (root / "agents").is_dir():
        agent_paths = ["agents"]
    agent_files: list[Path] = []
    for rel in agent_paths:
        agent_files.extend(_collect_md(Path(rel), root))
    _append_md_sections(sections, "Agent", agent_files, root)

    if manifest.get("mcpServers"):
        warnings.append("已忽略 Kimi 插件的 mcpServers（AI Assistant 当前没有 MCP 客户端）")
    if manifest.get("hooks"):
        warnings.append("已忽略 Kimi 插件的 hooks（AI Assistant 不运行 Kimi 生命周期事件）")
    if not sections:
        raise ValueError("这个 Kimi 插件没有可转换的 skills / commands / systemPrompt 内容（可能只包含 MCP servers 或 hooks）")
    return {
        "name": name[:60],
        "description": (description or "Kimi Code / Work 插件")[:300],
        "version": version,
        "prompt": _prompt_from_sections(name, version, description, sections, root if any(root.iterdir()) else None, []),
    }


def _skills_prompt(root: Path, warnings: list[str]) -> dict:
    files: list[Path] = []
    if (root / "SKILL.md").is_file():
        files.append(root / "SKILL.md")
    if (root / "skills").is_dir():
        files.extend(sorted((root / "skills").rglob("SKILL.md")))
    if not files:
        files = sorted(root.glob("**/SKILL.md"))
        files = [f for f in files if ".git" not in f.parts][:20]
    if not files:
        raise ValueError("没有找到 SKILL.md 或可识别的插件清单")
    sections: list[str] = []
    _append_md_sections(sections, "Skill", files, root)
    meta, _ = _frontmatter_and_body(_read_text_file(files[0]))
    name = meta.get("name") or root.name
    desc = meta.get("description") or ""
    if not desc and len(files) > 1:
        pass
    return {
        "name": str(name)[:60],
        "description": str(desc or "技能插件")[:300],
        "version": "",
        "prompt": _prompt_from_sections(str(name), "", str(desc), sections, root, []),
    }


# --------------------------------------------------------------------------- #
# Kimi 旧式工具插件
# --------------------------------------------------------------------------- #
def _quote_arg(value: str) -> str:
    if os.name == "nt":
        return "'" + value.replace("'", "''") + "'"
    return shlex.quote(value)


def _resolve_tool_argv(raw_argv: list[str], root: Path) -> list[str]:
    exe = raw_argv[0].strip()
    if exe in ("python", "python3", "python.exe"):
        found = shutil.which("python") or shutil.which("python3")
        if not found:
            raise ValueError("这个 Kimi 插件需要 Python 运行脚本，但系统里找不到 python")
        exe = found
    elif exe.startswith("./") or exe.startswith(".\\"):
        exe = str(_resolve_inside(root, exe))
    else:
        exe = shutil.which(exe) or exe
    resolved: list[str] = [exe]
    for arg in raw_argv[1:]:
        text = str(arg)
        candidate = root / text.lstrip("./")
        looks_path = text.startswith("./") or text.startswith(".\\") or text.startswith("scripts/") or candidate.exists()
        if looks_path:
            try:
                p = _resolve_inside(root, text.lstrip("./"))
                if p.exists():
                    resolved.append(str(p))
                    continue
            except ValueError:
                raise
        resolved.append(text)
    return resolved


def _safe_id(name: str) -> str:
    raw = str(name or "").strip().lower()
    s = re.sub(r"[^a-z0-9_-]+", "-", raw).strip("-_")
    if not s:
        s = "plugin"
    if not s[0].isalpha():
        s = "p-" + s
    s = s[:32].rstrip("-_")
    if len(s) < 2:
        s = ("plugin-" + s)[:32]
    return s


def _safe_tool_name(name: str) -> str:
    s = re.sub(r"[^a-z0-9_]+", "_", str(name or "").strip().lower()).strip("_")
    if not s or not s[0].isalpha():
        s = "tool_" + s
    s = s[:40].rstrip("_")
    if len(s) < 3:
        s = (s + "_tool")[:40]
    return s


def _unique_plugin_id(base: str, taken: set[str]) -> str:
    if base not in taken:
        return base
    for i in range(2, 100):
        suffix = f"-{i}"
        cand = base[: 32 - len(suffix)].rstrip("-_") + suffix
        if cand not in taken:
            return cand
    cand = base[: 24].rstrip("-_") + "-" + uuid.uuid4().hex[:6]
    return cand


def _copy_source_tree(root: Path, base_id: str) -> Path:
    sources = PLUGINS_DIR / "_sources"
    sources.mkdir(parents=True, exist_ok=True)
    dest = sources / f"{base_id}-{uuid.uuid4().hex[:8]}"
    files = 0
    total = 0
    for cur, dirs, filenames in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules", ".venv")]
        rel_dir = Path(cur).relative_to(root)
        (dest / rel_dir).mkdir(parents=True, exist_ok=True)
        for fn in filenames:
            src = Path(cur) / fn
            files += 1
            total += src.stat().st_size
            if files > MAX_FILES or total > MAX_EXTRACT:
                shutil.rmtree(dest, ignore_errors=True)
                raise ValueError("插件资源文件过多或过大，无法保存")
            shutil.copy2(src, dest / rel_dir / fn)
    return dest


def _persist_root(root: Path, base_id: str, keep_local: bool) -> Path:
    if keep_local:
        return root.resolve()
    return _copy_source_tree(root, base_id)


def _install_kimi_tools(root: Path, manifest_path: Path, keep_local: bool, warnings: list[str]) -> list[dict]:
    from .plugins import delete_plugin, list_plugins, save_plugin

    manifest = _read_json(manifest_path)
    if not isinstance(manifest, dict):
        raise ValueError("Kimi 工具插件清单必须是 JSON 对象")
    tools = manifest.get("tools")
    if not isinstance(tools, list) or not tools:
        raise ValueError("Kimi 插件清单里的 tools 为空")
    base_name = str(manifest.get("name") or root.name).strip() or root.name
    base_id = _safe_id(base_name)
    version = str(manifest.get("version") or "")
    desc = str(manifest.get("description") or "")
    if manifest.get("config_file") or manifest.get("inject"):
        warnings.append("已忽略 Kimi 插件的凭据注入配置（config_file / inject），脚本需要自行读取环境变量")
    resource_root = _persist_root(root, base_id, keep_local)

    existing = list_plugins()
    taken_ids = {p["id"] for p in existing}
    used_tools = {p["tool"]["name"] for p in existing if isinstance(p.get("tool"), dict)}

    created: list[dict] = []
    created_ids: list[str] = []
    try:
        for idx, raw in enumerate(tools):
            if not isinstance(raw, dict):
                raise ValueError(f"Kimi 插件第 {idx + 1} 个工具不是对象")
            raw_cmd = raw.get("command")
            if isinstance(raw_cmd, str):
                try:
                    raw_cmd = shlex.split(raw_cmd)
                except Exception:
                    raw_cmd = [raw_cmd]
            if not isinstance(raw_cmd, list) or not raw_cmd or not all(isinstance(x, str) and x.strip() for x in raw_cmd):
                raise ValueError(f"Kimi 插件工具「{raw.get('name') or idx + 1}」的 command 必须是非空字符串数组")
            raw_name = str(raw.get("name") or f"tool_{idx + 1}")
            tname = _safe_tool_name(raw_name)
            if tname in used_tools:
                for i in range(2, 100):
                    cand = (tname[:36] + f"_{i}")[:40]
                    if cand not in used_tools:
                        tname = cand
                        break
            used_tools.add(tname)
            argv = _resolve_tool_argv(raw_cmd, resource_root)
            command_template = " ".join(_quote_arg(x) for x in argv)
            if os.name == "nt":
                # PowerShell 中以单引号包裹的可执行文件路径必须用 & 调用
                command_template = "& " + command_template
            params = raw.get("parameters")
            if not isinstance(params, dict):
                params = {"type": "object", "properties": {}}
            tool_label = str(raw.get("label") or raw_name).strip()[:60] or raw_name
            tool_desc = str(raw.get("description") or f"Kimi 插件「{base_name}」提供的工具").strip()
            if len(tools) == 1:
                pid = _unique_plugin_id(base_id, taken_ids)
                plugin_name = base_name[:60]
            else:
                pid = _unique_plugin_id(f"{base_id[:20]}-{tname[:11]}", taken_ids)
                plugin_name = f"{base_name[:40]} · {tool_label}"[:60]
            taken_ids.add(pid)
            plugin_desc = (desc or f"Kimi 工具插件：{base_name}")[:300]
            saved = save_plugin({
                "id": pid,
                "name": plugin_name,
                "description": plugin_desc,
                "enabled": True,
                "prompt": "",
                "tool": {
                    "name": tname,
                    "label": tool_label,
                    "description": tool_desc[:2000],
                    "command": command_template,
                    "parameters": params,
                    "timeout": 30,
                    "stdin_json": True,
                },
            })
            created.append(saved)
            created_ids.append(pid)
    except Exception:
        for pid in created_ids:
            try:
                delete_plugin(pid)
            except Exception:
                pass
        raise
    return created


# --------------------------------------------------------------------------- #
# 主入口
# --------------------------------------------------------------------------- #
def _detect_and_install(root: Path, manifest_obj: Any, keep_local: bool, warnings: list[str]) -> tuple[str, list[dict]]:
    from .plugins import list_plugins, save_plugin

    if manifest_obj is not None:
        if not isinstance(manifest_obj, dict):
            raise ValueError("插件清单必须是 JSON 对象")
        if isinstance(manifest_obj.get("tools"), list):
            # 内联 JSON 没有脚本资源，不能安全运行命令型工具，作为提示词插件安装如果它有说明
            text = str(manifest_obj.get("description") or "").strip()
            if not text:
                raise ValueError("这个 JSON 只有工具声明，没有可安装的代码资源；请改用插件目录、zip 或 npm 包地址")
            meta = {
                "name": str(manifest_obj.get("name") or "plugin")[:60],
                "description": text[:300],
                "version": str(manifest_obj.get("version") or ""),
                "prompt": f"【插件：{manifest_obj.get('name') or 'plugin'}】\n{text}",
            }
            return "prompt", [save_plugin({**meta, "id": _unique_plugin_id(_safe_id(meta["name"]), {p["id"] for p in list_plugins()}), "enabled": True, "prompt": meta["prompt"], "tool": None})]
        if any(k in manifest_obj for k in ("systemPrompt", "systemPromptPath", "kimi")):
            # 无法从 inline JSON 定位 skill 文件，仅包含 systemPrompt 时可用
            system = manifest_obj.get("systemPrompt")
            if not isinstance(system, str) or not system.strip():
                raise ValueError("内联 JSON 没有可读取的 systemPrompt 文件或 skills，请改用插件目录或压缩包地址")
            name = str(manifest_obj.get("name") or "plugin")[:60]
            desc = str(manifest_obj.get("description") or "Kimi 插件")[:300]
            pid = _unique_plugin_id(_safe_id(name), {p["id"] for p in list_plugins()})
            p = save_plugin({"id": pid, "name": name, "description": desc, "enabled": True, "prompt": _prompt_from_sections(name, str(manifest_obj.get("version") or ""), desc, [system.strip()], None, []), "tool": None})
            return "kimi-plugin", [p]
        # 原生 AI Assistant 插件
        payload = dict(manifest_obj)
        if not str(payload.get("name") or "").strip():
            raise ValueError("插件清单缺少 name")
        payload["id"] = _unique_plugin_id(_safe_id(str(payload.get("id") or payload["name"])), {p["id"] for p in list_plugins()})
        payload["enabled"] = bool(payload.get("enabled", True))
        payload.setdefault("prompt", "")
        payload.setdefault("tool", None)
        return "native", [save_plugin(payload)]

    # 目录 / 解包后的文件
    if (root / ".claude-plugin" / "plugin.json").is_file():
        info = _claude_prompt(root, root / ".claude-plugin" / "plugin.json", warnings)
        base_id = _safe_id(str(info["name"]))
        final_root = _persist_root(root, base_id, keep_local)
        # 上面已生成完整 prompt；如果资源被持久化到新目录，需要更新资源路径提示
        if not keep_local and root != final_root:
            info["prompt"] = info["prompt"].replace(str(root.resolve()), str(final_root))
        pid = _unique_plugin_id(base_id, {p["id"] for p in list_plugins()})
        saved = save_plugin({"id": pid, "name": info["name"], "description": info["description"], "enabled": True, "prompt": info["prompt"], "tool": None})
        return "claude", [saved]

    kimi_manifest = root / "kimi.plugin.json"
    if not kimi_manifest.is_file():
        kimi_manifest = root / ".kimi-plugin" / "plugin.json"
    if kimi_manifest.is_file():
        info = _kimi_prompt(root, kimi_manifest, warnings)
        base_id = _safe_id(str(info["name"]))
        final_root = _persist_root(root, base_id, keep_local)
        if not keep_local and root != final_root:
            info["prompt"] = info["prompt"].replace(str(root.resolve()), str(final_root))
        pid = _unique_plugin_id(base_id, {p["id"] for p in list_plugins()})
        saved = save_plugin({"id": pid, "name": info["name"], "description": info["description"], "enabled": True, "prompt": info["prompt"], "tool": None})
        return "kimi-plugin", [saved]

    pkg_path = root / "package.json"
    if pkg_path.is_file():
        pkg = _read_json(pkg_path)
        dsh = pkg.get("dsh") if isinstance(pkg, dict) else None
        if isinstance(dsh, dict) and ("bundle" in dsh or "client" in dsh):
            raise ValueError("检测到 DSH 插件：它需要 DSH 的 Cordis 运行时与 React 客户端，AI Assistant 当前无法直接运行；请换用包含 SKILL.md / commands / systemPrompt 或 Kimi tools 的插件")

    plugin_json = root / "plugin.json"
    if plugin_json.is_file():
        obj = _read_json(plugin_json)
        if isinstance(obj, dict) and isinstance(obj.get("tools"), list):
            return "kimi-tools", _install_kimi_tools(root, plugin_json, keep_local, warnings)
        if isinstance(obj, dict) and any(k in obj for k in ("prompt", "tool", "enabled")):
            payload = dict(obj)
            payload["id"] = _unique_plugin_id(_safe_id(str(payload.get("id") or payload.get("name") or "plugin")), {p["id"] for p in list_plugins()})
            payload["name"] = str(payload.get("name") or root.name)[:60] or root.name
            payload.setdefault("enabled", True)
            return "native", [save_plugin(payload)]
        if isinstance(obj, dict) and any(k in obj for k in ("skills", "commands", "systemPrompt", "systemPromptPath")):
            # 没有标准清单的 Kimi 风格目录
            info = _kimi_prompt(root, plugin_json, warnings)
            pid = _unique_plugin_id(_safe_id(str(info["name"])), {p["id"] for p in list_plugins()})
            final_root = _persist_root(root, _safe_id(str(info["name"])), keep_local)
            prompt = info["prompt"] if keep_local else info["prompt"].replace(str(root.resolve()), str(final_root))
            saved = save_plugin({"id": pid, "name": info["name"], "description": info["description"], "enabled": True, "prompt": prompt, "tool": None})
            return "kimi-plugin", [saved]

    if (root / "SKILL.md").is_file() or (root / "skills").is_dir():
        info = _skills_prompt(root, warnings)
        base_id = _safe_id(str(info["name"]))
        final_root = _persist_root(root, base_id, keep_local)
        prompt = info["prompt"]
        if not keep_local and root != final_root:
            prompt = prompt.replace(str(root.resolve()), str(final_root))
        pid = _unique_plugin_id(base_id, {p["id"] for p in list_plugins()})
        saved = save_plugin({"id": pid, "name": info["name"], "description": info["description"], "enabled": True, "prompt": prompt, "tool": None})
        return "skill", [saved]

    raise ValueError("未找到可识别的插件清单（支持 AI Assistant 原生插件、Claude Code、Kimi Code/Work、SKILL.md 与 Kimi 工具插件）")


def install_plugin(spec: Any) -> dict:
    raw_spec = str(spec or "").strip()
    if not raw_spec:
        raise ValueError("请输入插件地址、名称或 @作者/作品@版本号")
    if len(raw_spec) > 1000:
        raise ValueError("插件地址过长")
    warnings: list[str] = []
    with tempfile.TemporaryDirectory(prefix="aa-plugin-") as td:
        work = Path(td)
        try:
            p = Path(os.path.expanduser(raw_spec)).expanduser()
            is_local = p.exists()
        except Exception:
            is_local = False

        if is_local:
            assert p
            if p.is_dir():
                root = _find_plugin_root(p)
                keep_local = True
                fmt, installed = _detect_and_install(root, None, keep_local, warnings)
            elif p.is_file():
                low_name = p.name.lower()
                if low_name.endswith(".json"):
                    name_low = p.name.lower()
                    if name_low == "kimi.plugin.json":
                        fmt, installed = _detect_and_install(_find_plugin_root(p.parent), None, True, warnings)
                    elif name_low == "plugin.json":
                        fmt, installed = _detect_and_install(_find_plugin_root(p.parent), None, True, warnings)
                    elif p.parent.name == ".claude-plugin":
                        fmt, installed = _detect_and_install(_find_plugin_root(p.parent.parent), None, True, warnings)
                    else:
                        obj = _loads_json(p.read_bytes(), p.name)
                        fmt, installed = _detect_and_install(p.parent, obj, True, warnings)
                elif low_name.endswith((".zip", ".tgz", ".tar.gz", ".tar")):
                    extract_dir = work / "local-archive"
                    _extract_archive(p.read_bytes(), extract_dir)
                    root = _find_plugin_root(extract_dir)
                    fmt, installed = _detect_and_install(root, None, False, warnings)
                else:
                    raise ValueError("本地插件只支持目录、.json、.zip、.tgz、.tar.gz、.tar")
            else:
                raise ValueError("插件地址不存在")
        else:
            url = raw_spec
            subdir = ""
            gh = _github_target(url) if (url.lower().startswith(("http://", "https://", "github:")) or "github.com/" in url.lower()) else None
            if gh:
                url, subdir = gh
            if url.lower().startswith(("http://", "https://")):
                data, ctype = _download(url)
                stripped = data.lstrip()
                looks_json = ctype == "application/json" or stripped.startswith(b"{") or stripped.startswith(b"[")
                if looks_json:
                    obj = _loads_json(data, "插件清单")
                    root = work / "inline"
                    root.mkdir(parents=True, exist_ok=True)
                    fmt, installed = _detect_and_install(root, obj, False, warnings)
                else:
                    extract_dir = work / "download-archive"
                    _extract_archive(data, extract_dir)
                    root = _find_plugin_root(extract_dir, subdir)
                    fmt, installed = _detect_and_install(root, None, False, warnings)
            else:
                npm = _parse_npm_spec(raw_spec)
                if not npm:
                    raise ValueError("无法识别插件地址：请输入插件名称、@作者/作品@版本号、https:// 链接或本地路径")
                name, version = npm
                meta = _npm_manifest(name, version)
                tarball = str(meta.get("dist", {}).get("tarball") or "")
                if not tarball:
                    raise ValueError("npm 插件缺少 tarball 下载地址")
                data, _ = _download(tarball)
                extract_dir = work / "npm-archive"
                _extract_archive(data, extract_dir)
                root = _find_plugin_root(extract_dir)
                fmt, installed = _detect_and_install(root, None, False, warnings)

    return {
        "spec": raw_spec,
        "format": fmt,
        "installed": installed,
        "warnings": warnings,
    }
