"""本地插件系统：提示词插件，以及用终端命令模板实现的自定义工具。

每个插件是 data/plugins/<id>.json，由用户在「模型与设置 → 自由度」中创建，
也可以直接往 data/plugins 文件夹里放 JSON 文件。AI Assistant 每次构造请求时都会重新读取，
因此无需重启服务；插件工具复用 shell 的权限与提权硬拦截，在确认模式下每次调用都需要用户授权。
命令模板在 Windows 上使用 PowerShell 语法，在 macOS 上使用 zsh 语法，在 Linux 上使用 bash 语法。
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import shlex
import threading
import time
from pathlib import Path
from typing import Any

from .paths import PLUGINS_DIR

log = logging.getLogger("nova.plugins")

_LOCK = threading.RLock()
_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")
_TOOL_RE = re.compile(r"^[a-z][a-z0-9_]{2,39}$")
_PARAM_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
_ANY_BRACES_RE = re.compile(r"\{\{(.*?)\}\}", re.S)

MAX_PLUGINS = 100
MAX_PROMPT = 100_000
MAX_COMMAND = 20_000
MAX_PARAMS = 20_000


def _now() -> float:
    return time.time()


def _atomic_write_json(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + f".tmp-{os.getpid()}-{threading.get_ident()}")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _plugin_path(pid: str) -> Path:
    if not _ID_RE.fullmatch(pid or ""):
        raise ValueError("插件 ID 不合法")
    return PLUGINS_DIR / f"{pid}.json"


def _normalize_loaded(data: dict, pid: str) -> dict:
    """把磁盘上的插件文件整理成前端/模型可用的结构；坏文件由调用方跳过。"""
    name = str(data.get("name") or pid).strip()[:60] or pid
    description = str(data.get("description") or "").strip()[:300]
    enabled = bool(data.get("enabled", True))
    prompt = str(data.get("prompt") or "")
    created = float(data.get("created") or 0) or _now()
    updated = float(data.get("updated") or created)
    tool = None
    raw_tool = data.get("tool")
    if isinstance(raw_tool, dict):
        tname = str(raw_tool.get("name") or "").strip().lower()
        if _TOOL_RE.fullmatch(tname):
            raw_params = raw_tool.get("parameters")
            if not isinstance(raw_params, dict):
                raw_params = {"type": "object", "properties": {}}
            params = dict(raw_params)
            params["type"] = "object"
            if not isinstance(params.get("properties"), dict):
                params["properties"] = {}
            command = str(raw_tool.get("command") or "")
            try:
                timeout = max(1, min(600, int(float(raw_tool.get("timeout") or 30))))
            except Exception:
                timeout = 30
            tool = {
                "name": tname,
                "label": str(raw_tool.get("label") or name).strip()[:60] or name,
                "description": str(raw_tool.get("description") or "").strip()[:1000],
                "command": command,
                "parameters": params,
                "timeout": timeout,
                "stdin_json": bool(raw_tool.get("stdin_json", False)),
            }
    return {
        "id": pid,
        "name": name,
        "description": description,
        "enabled": enabled,
        "prompt": prompt,
        "tool": tool,
        "created": created,
        "updated": updated,
    }


def _read_plugins_unlocked() -> list[dict]:
    PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
    out: list[dict] = []
    try:
        files = sorted(PLUGINS_DIR.glob("*.json"))
    except Exception:
        return out
    for path in files:
        pid = path.stem
        if not _ID_RE.fullmatch(pid):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                continue
            out.append(_normalize_loaded(data, pid))
        except Exception as e:
            log.warning("skip invalid plugin file %s: %s", path.name, e)
    out.sort(key=lambda p: (-float(p.get("updated") or 0), p.get("name") or p["id"]))
    return out


def list_plugins() -> list[dict]:
    with _LOCK:
        return _read_plugins_unlocked()


def get_plugin(pid: str) -> dict | None:
    if not _ID_RE.fullmatch(pid or ""):
        return None
    with _LOCK:
        for p in _read_plugins_unlocked():
            if p["id"] == pid:
                return p
    return None


def _validate_tool(raw: Any, pid: str) -> dict | None:
    if raw is None or raw == {} or raw is False:
        return None
    if not isinstance(raw, dict):
        raise ValueError("tool 必须是对象")
    from .tools import BUILTIN_TOOL_NAMES  # 延迟导入，避免 tools 与 plugins 循环依赖

    name = str(raw.get("name") or "").strip().lower()
    if not _TOOL_RE.fullmatch(name):
        raise ValueError("工具名必须为 3–40 位小写字母、数字或下划线，并以字母开头")
    if name in BUILTIN_TOOL_NAMES:
        raise ValueError(f"工具名「{name}」与内置工具冲突，请换一个名字")
    for other in list_plugins():
        if other["id"] == pid:
            continue
        ot = other.get("tool")
        if ot and ot.get("name") == name:
            raise ValueError(f"工具名「{name}」已被插件「{other['name']}」占用")

    label = str(raw.get("label") or name).strip()[:60] or name
    description = str(raw.get("description") or "").strip()
    if not description:
        description = f"自定义插件「{label}」提供的本地工具。"
    if len(description) > 2000:
        raise ValueError("工具说明过长（上限 2000 字符）")

    command = raw.get("command")
    if not isinstance(command, str) or not command.strip():
        raise ValueError("自定义工具需要填写终端命令模板（Windows 用 PowerShell，macOS 用 zsh，Linux 用 bash）")
    if len(command) > MAX_COMMAND:
        raise ValueError(f"命令模板过长（上限 {MAX_COMMAND} 字符）")

    raw_params = raw.get("parameters")
    if raw_params is None or raw_params == "":
        raw_params = {"type": "object", "properties": {}}
    if not isinstance(raw_params, dict):
        raise ValueError("参数 Schema 必须是 JSON 对象")
    if "type" in raw_params and raw_params.get("type") != "object":
        raise ValueError("参数 Schema 的 type 必须是 object")
    params = dict(raw_params)
    params["type"] = "object"
    props_raw = params.get("properties")
    if props_raw is None:
        props_raw = {}
    if not isinstance(props_raw, dict):
        raise ValueError("参数 Schema 的 properties 必须是对象")
    props: dict[str, dict] = {}
    for key, schema in props_raw.items():
        key = str(key)
        if not _PARAM_RE.fullmatch(key):
            raise ValueError(f"参数名不合法：{key}（只允许字母、数字、下划线，且不能以数字开头）")
        if not isinstance(schema, dict):
            raise ValueError(f"参数「{key}」的 Schema 必须是对象")
        props[key] = schema
    params["properties"] = props
    if "required" in params:
        req_raw = params.get("required")
        if req_raw is None:
            params.pop("required", None)
        elif not isinstance(req_raw, list):
            raise ValueError("参数 Schema 的 required 必须是数组")
        else:
            req: list[str] = []
            for r in req_raw:
                if not isinstance(r, str) or r not in props:
                    raise ValueError(f"required 中的参数「{r}」未在 properties 中定义")
                if r not in req:
                    req.append(r)
            if req:
                params["required"] = req
            else:
                params.pop("required", None)
    try:
        params_text = json.dumps(params, ensure_ascii=False)
    except Exception as e:
        raise ValueError(f"参数 Schema 无法序列化：{e}")
    if len(params_text) > MAX_PARAMS:
        raise ValueError(f"参数 Schema 过大（上限 {MAX_PARAMS} 字符）")

    # 校验命令模板中的 {{参数名}} 都已声明，避免拼写错误变成字面量
    if command.count("{{") != command.count("}}"):
        raise ValueError("命令模板里的 {{ 与 }} 数量不匹配")
    for token in _ANY_BRACES_RE.findall(command):
        pname = token.strip()
        if not _PARAM_RE.fullmatch(pname) or pname not in props:
            raise ValueError(f"命令模板使用了未定义的参数占位符：{{{{{token}}}}}")

    try:
        timeout = int(float(raw.get("timeout") or 30))
    except Exception:
        timeout = 30
    timeout = max(1, min(600, timeout))

    return {
        "name": name,
        "label": label,
        "description": description,
        "command": command,
        "parameters": params,
        "timeout": timeout,
        "stdin_json": bool(raw.get("stdin_json", False)),
    }


def save_plugin(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("插件数据格式错误")
    pid = str(payload.get("id") or "").strip().lower()
    if not _ID_RE.fullmatch(pid):
        raise ValueError("插件 ID 必须为 2–32 位小写字母、数字、- 或 _，且以字母开头")
    with _LOCK:
        existing = next((p for p in _read_plugins_unlocked() if p["id"] == pid), None)
        if existing is None and len(_read_plugins_unlocked()) >= MAX_PLUGINS:
            raise ValueError(f"插件数量已达上限（{MAX_PLUGINS} 个）")
        name = str(payload.get("name") or "").strip()
        if not name:
            raise ValueError("插件名称不能为空")
        if len(name) > 60:
            raise ValueError("插件名称过长（上限 60 字符）")
        description = str(payload.get("description") or "").strip()
        if len(description) > 300:
            raise ValueError("插件描述过长（上限 300 字符）")
        prompt = payload.get("prompt")
        if prompt is None:
            prompt = ""
        if not isinstance(prompt, str):
            raise ValueError("插件提示词必须是文本")
        if len(prompt) > MAX_PROMPT:
            raise ValueError(f"插件提示词过长（上限 {MAX_PROMPT} 字符）")
        enabled = bool(payload.get("enabled", True))
        tool = _validate_tool(payload.get("tool"), pid)
        now = _now()
        plugin = {
            "id": pid,
            "name": name,
            "description": description,
            "enabled": enabled,
            "prompt": prompt,
            "tool": tool,
            "created": existing["created"] if existing else now,
            "updated": now,
        }
        _atomic_write_json(_plugin_path(pid), plugin)
        return plugin


def patch_plugin(pid: str, patch: dict) -> dict:
    if not isinstance(patch, dict):
        raise ValueError("插件更新数据格式错误")
    with _LOCK:
        current = next((p for p in _read_plugins_unlocked() if p["id"] == pid), None)
        if current is None:
            raise KeyError("插件不存在")
        merged = dict(current)
        for k in ("name", "description", "prompt", "enabled", "tool"):
            if k in patch:
                merged[k] = patch[k]
        return save_plugin(merged)


def delete_plugin(pid: str) -> bool:
    with _LOCK:
        path = _plugin_path(pid)
        if not path.exists():
            raise KeyError("插件不存在")
        path.unlink()
        return True


def active_plugins() -> list[dict]:
    return [p for p in list_plugins() if p.get("enabled")]


def plugin_prompts() -> list[dict]:
    out = []
    for p in active_plugins():
        prompt = (p.get("prompt") or "").strip()
        if prompt:
            out.append({
                "id": p["id"], "name": p["name"],
                "description": p.get("description") or "", "prompt": prompt,
            })
    return out


def _shell_quote(value: Any, schema: dict) -> str:
    """把模型传入的参数变成安全的 shell 字面量（Windows PowerShell / POSIX sh）。"""
    if value is None:
        return "''"
    if isinstance(value, bool):
        if os.name == "nt":
            return "$true" if value else "$false"
        return "true" if value else "false"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            if math.isfinite(float(value)) and schema.get("type") in ("number", "integer"):
                return str(value)
        except Exception:
            pass
        value = str(value)
    if isinstance(value, (dict, list)):
        try:
            value = json.dumps(value, ensure_ascii=False)
        except Exception:
            value = str(value)
    text = str(value)
    if text.endswith("\r\n"):
        text = text[:-2]
    if os.name == "nt":
        return "'" + text.replace("'", "''") + "'"
    return shlex.quote(text)


def render_command(template: str, parameters: dict, args: dict) -> str:
    props = parameters.get("properties") if isinstance(parameters, dict) else {}
    if not isinstance(props, dict):
        props = {}

    def repl(m: re.Match[str]) -> str:
        name = m.group(1).strip()
        schema = props.get(name) if isinstance(props.get(name), dict) else {}
        return _shell_quote(args.get(name), schema)

    return _PLACEHOLDER_RE.sub(repl, template)


def _make_handler(pid: str):
    def handler(args: dict, ctx: Any):
        from .tools import ToolResult
        from .tools.shell_tool import run_shell

        plugin = get_plugin(pid)
        if not plugin or not plugin.get("enabled"):
            return ToolResult("错误：该插件已停用或已被删除。", is_error=True)
        tool = plugin.get("tool")
        if not isinstance(tool, dict):
            return ToolResult("错误：该插件没有注册工具。", is_error=True)
        if not isinstance(args, dict):
            return ToolResult("错误：工具参数必须是 JSON 对象", is_error=True)
        params = tool.get("parameters") or {}
        props = params.get("properties") if isinstance(params, dict) else {}
        if not isinstance(props, dict):
            props = {}
        required = params.get("required") if isinstance(params, dict) else []
        if not isinstance(required, list):
            required = []
        missing = [r for r in required if r not in args or args.get(r) is None]
        if missing:
            return ToolResult("错误：缺少必填参数：" + "、".join(str(x) for x in missing), is_error=True)
        command = render_command(str(tool.get("command") or ""), params, args)
        shell_args: dict[str, Any] = {"command": command, "timeout": tool.get("timeout") or 30}
        if tool.get("stdin_json"):
            try:
                shell_args["stdin"] = json.dumps(args, ensure_ascii=False)
            except Exception as e:
                return ToolResult(f"错误：工具参数无法序列化为 JSON：{e}", is_error=True)
        res = run_shell(shell_args, ctx)
        prefix = f"[插件「{plugin['name']}」· 工具 {tool['name']}]\n"
        return ToolResult(prefix + (res.text or "（无输出）"), image=res.image, is_error=res.is_error)

    return handler


def plugin_tool_specs() -> list:
    """把已启用插件里定义的工具转成 ToolSpec 列表。"""
    from .tools import ToolSpec

    specs: list = []
    for p in active_plugins():
        tool = p.get("tool")
        if not isinstance(tool, dict) or not _TOOL_RE.fullmatch(str(tool.get("name") or "")):
            continue
        params = tool.get("parameters")
        if not isinstance(params, dict):
            params = {"type": "object", "properties": {}}
        specs.append(ToolSpec(
            name=tool["name"],
            label=str(tool.get("label") or p["name"]),
            icon="plugin",
            category="shell",
            description=str(tool.get("description") or f"自定义插件「{p['name']}」提供的本地工具。"),
            parameters=params,
            handler=_make_handler(p["id"]),
            plugin_id=p["id"],
        ))
    return specs
