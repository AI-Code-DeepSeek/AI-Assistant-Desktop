"""文件系统工具：读取 / 写入 / 精确编辑 / 浏览 / 搜索 / 复制移动删除。"""
from __future__ import annotations

import fnmatch
import os
import re
import shutil
import time
from pathlib import Path

from . import ToolContext, ToolResult

MAX_READ_LINES = 500
MAX_FILE_BYTES = 3 * 1024 * 1024


def resolve_path(raw: str, ctx: ToolContext) -> Path:
    s = str(raw or "").strip().strip('"').strip("'")
    if not s:
        s = "."
    p = Path(os.path.expandvars(os.path.expanduser(s)))
    if not p.is_absolute():
        p = ctx.workspace / p
    return p.resolve()


def decode_bytes(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gbk", "latin-1"):
        try:
            return data.decode(enc)
        except Exception:
            continue
    return data.decode("utf-8", "replace")


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.1f}{unit}" if unit != "B" else f"{int(n)}B"
        n /= 1024.0
    return f"{n:.1f}TB"


# --------------------------------------------------------------------------- #
def read_file(args: dict, ctx: ToolContext) -> ToolResult:
    p = resolve_path(args.get("path", ""), ctx)
    if not p.exists():
        return ToolResult(f"错误：文件不存在：{p}", is_error=True)
    if p.is_dir():
        return ToolResult(f"错误：{p} 是目录，请用 list_dir 浏览", is_error=True)
    size = p.stat().st_size
    if size > MAX_FILE_BYTES:
        return ToolResult(f"错误：文件过大（{human_size(size)}），上限 {human_size(MAX_FILE_BYTES)}", is_error=True)
    raw = p.read_bytes()
    if b"\x00" in raw[:4096]:
        return ToolResult(f"错误：{p} 看起来是二进制文件（{human_size(size)}），无法按文本读取", is_error=True)
    text = decode_bytes(raw)
    lines = text.splitlines()
    total = len(lines)
    try:
        start = max(1, int(args.get("start_line") or 1))
    except Exception:
        start = 1
    try:
        end = int(args.get("end_line") or 0)
    except Exception:
        end = 0
    if end <= 0:
        end = min(total, start + MAX_READ_LINES - 1)
    end = min(end, total)
    if start > total:
        return ToolResult(f"文件共 {total} 行，start_line={start} 超出范围。", is_error=True)
    out = [f"文件：{p}（共 {total} 行，显示第 {start}-{end} 行）"]
    for i in range(start - 1, end):
        out.append(f"{i + 1:>5}→{lines[i]}")
    if end < total:
        out.append(f"…（还有 {total - end} 行，可用 start_line/end_line 继续读取）")
    return ToolResult("\n".join(out))


def write_file(args: dict, ctx: ToolContext) -> ToolResult:
    p = resolve_path(args.get("path", ""), ctx)
    content = args.get("content", "")
    if not isinstance(content, str):
        content = str(content)
    if p.exists() and p.is_dir():
        return ToolResult(f"错误：{p} 是目录，不能当文件写入", is_error=True)
    p.parent.mkdir(parents=True, exist_ok=True)
    existed = p.exists()
    try:
        p.write_text(content, encoding="utf-8", newline="")
    except Exception as e:
        return ToolResult(f"错误：写入失败：{e}", is_error=True)
    n_lines = content.count("\n") + (1 if content and not content.endswith("\n") else 0)
    return ToolResult(f"已{'覆盖' if existed else '创建'}文件：{p}（{len(content)} 字符，{n_lines} 行，{p.stat().st_size} 字节）")


def edit_file(args: dict, ctx: ToolContext) -> ToolResult:
    p = resolve_path(args.get("path", ""), ctx)
    if not p.exists() or p.is_dir():
        return ToolResult(f"错误：文件不存在：{p}", is_error=True)
    old = args.get("old_string", "")
    new = args.get("new_string", "")
    if not isinstance(old, str) or old == "":
        return ToolResult("错误：old_string 不能为空", is_error=True)
    if not isinstance(new, str):
        new = str(new)
    text = decode_bytes(p.read_bytes())
    count = text.count(old)
    if count == 0:
        return ToolResult("错误：没有找到 old_string。请先用 read_file 查看当前内容（注意缩进/换行/全半角必须完全一致）。", is_error=True)
    replace_all = bool(args.get("replace_all", False))
    if count > 1 and not replace_all:
        return ToolResult(f"错误：old_string 出现了 {count} 次，不唯一。请提供更多上下文使其唯一，或设置 replace_all=true。", is_error=True)
    if replace_all:
        text = text.replace(old, new)
        n = count
    else:
        text = text.replace(old, new, 1)
        n = 1
    try:
        p.write_text(text, encoding="utf-8", newline="")
    except Exception as e:
        return ToolResult(f"错误：写入失败：{e}", is_error=True)
    return ToolResult(f"已编辑 {p}：替换 {n} 处。")


def list_dir(args: dict, ctx: ToolContext) -> ToolResult:
    p = resolve_path(args.get("path", ""), ctx)
    if not p.exists():
        return ToolResult(f"错误：路径不存在：{p}", is_error=True)
    if not p.is_dir():
        return ToolResult(f"错误：{p} 不是目录", is_error=True)
    try:
        depth = max(1, min(4, int(args.get("depth") or 2)))
    except Exception:
        depth = 2
    limit = 300
    lines = [f"目录：{p}"]
    count = 0
    truncated = False

    def walk(d: Path, level: int, prefix: str) -> None:
        nonlocal count, truncated
        if truncated:
            return
        try:
            entries = sorted(d.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
        except PermissionError:
            lines.append(prefix + "（无权限访问）")
            return
        for e in entries:
            count += 1
            if count > limit:
                truncated = True
                return
            try:
                is_dir = e.is_dir()
                if is_dir:
                    lines.append(f"{prefix}{e.name}/")
                    if level < depth:
                        walk(e, level + 1, prefix + "  ")
                else:
                    size = e.stat().st_size
                    lines.append(f"{prefix}{e.name}  ({human_size(size)})")
            except OSError:
                lines.append(f"{prefix}{e.name}  (无法访问)")

    walk(p, 1, "")
    if truncated:
        lines.append(f"…（条目超过 {limit} 个，已截断）")
    else:
        lines.append(f"共 {count} 项")
    return ToolResult("\n".join(lines))


def find_files(args: dict, ctx: ToolContext) -> ToolResult:
    root = resolve_path(args.get("path", ""), ctx)
    if not root.exists():
        return ToolResult(f"错误：路径不存在：{root}", is_error=True)
    pattern = str(args.get("pattern") or "").strip()
    content = str(args.get("content") or "").strip()
    if not pattern and not content:
        return ToolResult("错误：pattern 和 content 至少提供一个", is_error=True)
    try:
        limit = max(1, min(200, int(args.get("max_results") or 50)))
    except Exception:
        limit = 50
    regex = None
    if content:
        try:
            regex = re.compile(content)
        except re.error:
            regex = re.compile(re.escape(content))
    results: list[str] = []
    scanned = 0
    files_seen = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ("node_modules", ".git", "__pycache__", "edge_profile")]
        for fn in filenames:
            files_seen += 1
            if files_seen > 12000:
                break
            full = Path(dirpath) / fn
            if pattern:
                if any(ch in pattern for ch in "*?["):
                    if not fnmatch.fnmatch(fn.lower(), pattern.lower()):
                        continue
                elif pattern.lower() not in fn.lower():
                    continue
            if regex is not None:
                try:
                    if full.stat().st_size > 2 * 1024 * 1024:
                        continue
                    data = full.read_bytes()
                    if b"\x00" in data[:2048]:
                        continue
                    text = decode_bytes(data)
                    scanned += 1
                except OSError:
                    continue
                rel = str(full)
                for i, line in enumerate(text.splitlines(), 1):
                    if regex.search(line):
                        snippet = line.strip()
                        if len(snippet) > 160:
                            snippet = snippet[:160] + "…"
                        results.append(f"{rel}:{i}: {snippet}")
                        if len(results) >= limit:
                            break
                if len(results) >= limit:
                    break
            else:
                results.append(str(full))
                if len(results) >= limit:
                    break
        if len(results) >= limit or files_seen > 12000:
            break
    if not results:
        return ToolResult("未找到匹配项。")
    head = f"找到 {len(results)} 条" + ("（结果已截断）" if len(results) >= limit else "") + "：\n"
    return ToolResult(head + "\n".join(results))


def file_op(args: dict, ctx: ToolContext) -> ToolResult:
    action = str(args.get("action") or "").strip().lower()
    src = resolve_path(args.get("src", ""), ctx)
    if action == "mkdir":
        src.mkdir(parents=True, exist_ok=True)
        return ToolResult(f"已创建目录：{src}")
    if action == "info":
        if not src.exists():
            return ToolResult(f"{src} 不存在")
        st = src.stat()
        kind = "目录" if src.is_dir() else "文件"
        return ToolResult(f"路径：{src}\n类型：{kind}\n大小：{human_size(st.st_size)}（{st.st_size} 字节）\n修改时间：{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(st.st_mtime))}")
    if not src.exists() and action in ("move", "copy", "delete"):
        return ToolResult(f"错误：源路径不存在：{src}", is_error=True)
    if action == "delete":
        if src.is_dir():
            shutil.rmtree(src)
            return ToolResult(f"已删除目录（含全部内容）：{src}")
        src.unlink()
        return ToolResult(f"已删除文件：{src}")
    if action in ("move", "copy"):
        dst = resolve_path(args.get("dst", ""), ctx)
        if not str(args.get("dst") or "").strip():
            return ToolResult("错误：缺少 dst 参数", is_error=True)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            if action == "copy":
                shutil.copytree(src, dst, dirs_exist_ok=True)
            else:
                shutil.move(str(src), str(dst))
        else:
            if action == "copy":
                shutil.copy2(str(src), str(dst))
            else:
                shutil.move(str(src), str(dst))
        return ToolResult(f"已{'移动' if action == 'move' else '复制'}：{src} → {dst}")
    return ToolResult("错误：action 必须是 move / copy / delete / mkdir / info 之一", is_error=True)