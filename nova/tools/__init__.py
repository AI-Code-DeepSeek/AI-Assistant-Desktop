"""工具注册表：ToolContext / ToolResult / 全部工具的模型调用定义。"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ..paths import DATA_DIR


@dataclass
class ToolResult:
    text: str
    image: str | None = None      # 相对 DATA_DIR 的图片路径（如 screenshots/shot_x.jpg）
    is_error: bool = False


@dataclass
class ToolContext:
    settings: dict
    workspace: Path
    chat_id: str
    data_dir: Path = DATA_DIR
    extra: dict = field(default_factory=dict)


@dataclass
class ToolSpec:
    name: str
    label: str
    icon: str
    category: str            # files | shell | computer | network | system
    description: str
    parameters: dict
    handler: Callable[[dict, ToolContext], ToolResult]
    plugin_id: str = ""      # 非空表示由 data/plugins 里的自定义插件注册


# --------------------------------------------------------------------------- #
# 工具定义（发给模型的 JSON Schema）
# --------------------------------------------------------------------------- #
COMPUTER_DESC = """直接操控这台 Windows 电脑的屏幕、鼠标、键盘、窗口、应用和剪贴板（Win32 级控制，当前标准用户权限）。
推荐流程：先 action="screenshot" 看屏幕 → 用截图中的像素坐标 click/type/key → 再 screenshot 确认结果变化。
坐标约定：x,y 是“最近一次 screenshot 图片”的像素坐标（图片左上角为 0,0），不是物理分辨率；尚未截图时按屏幕坐标处理。
各 action：
- screenshot：截取全部屏幕，返回截图图片、尺寸、前台窗口标题。
- move / click / double_click / right_click / middle_click：需要 x, y；click 可用 button=left|right|middle。
- drag：从 x,y 拖到 x2,y2（可带 button）。
- scroll：amount 滚动格数（正数向下、负数向上），可带 x,y 先把鼠标移过去。
- type：向当前焦点逐字输入 text（支持中文/Unicode/换行）。
- key：按下按键组合 keys，例如 "ctrl+c"、"ctrl+shift+s"、"alt+tab"、"win+r"、"enter"、"ctrl+a"；多个组合用英文逗号分隔。
- wait：等待 seconds 秒（界面响应）。
- list_windows：列出可见窗口（标题、进程、句柄）。
- focus_window / close_window / minimize_window / maximize_window：title 填窗口标题的子串。
- launch：path 为程序名（如 notepad.exe）、文件路径或 URL；可选 args 为命令行参数。
- clipboard_get / clipboard_set：读取 / 写入剪贴板文本（text）。"""

MAC_COMPUTER_DESC = """操控这台 macOS 电脑的屏幕截图、键盘输入、启动应用/文件和剪贴板（当前标准用户权限）。
首版 macOS 支持 action：screenshot / type / key / wait / launch / clipboard_get / clipboard_set。
键名用 cmd 作为 Command 键（如 "cmd+c"、"cmd+space"、"cmd+tab"、"cmd+w"），也可用 ctrl / alt / shift；多组快捷键用英文逗号分隔。
首次使用键盘输入或截图时，需要在「系统设置 → 隐私与安全性 → 辅助功能 / 屏幕录制」中授权。
鼠标移动、点击、拖拽、滚动与窗口级动作暂不支持；需要图形界面操作时先 screenshot 查看，再用 launch 打开应用并通过 key / type 操作。"""

LINUX_COMPUTER_DESC = """操控这台 Linux 电脑的屏幕截图、键盘输入、启动应用/文件和剪贴板（当前标准用户权限）。
支持 action：screenshot / type / key / wait / launch / clipboard_get / clipboard_set。
键名用 ctrl / alt / shift / super，例如 "ctrl+c"、"ctrl+shift+t"、"alt+tab"；多组快捷键用英文逗号分隔。
需要系统已安装常用桌面命令行工具：X11 下的 xdotool / xclip（或 xsel）/ scrot 或 ImageMagick，Wayland 下的 wl-copy / wl-paste / grim；缺少时工具会返回明确的安装提示。
鼠标移动、点击、拖拽、滚动与窗口级动作在 Linux 版暂不支持；需要图形界面操作时先 screenshot 查看，再用 launch 打开应用并通过 key / type 操作。"""

if sys.platform == "darwin":
    COMPUTER_DESC = MAC_COMPUTER_DESC
    _COMPUTER_ACTIONS = ["screenshot", "type", "key", "wait", "launch", "clipboard_get", "clipboard_set"]
    _SHELL_DESC = (
        "在 macOS 上用 zsh 执行命令（当前为标准用户，禁止 sudo 提权或修改系统级配置）。"
        "每次调用都是独立会话，默认工作目录为工作区；返回退出码、标准输出、标准错误。"
        "适合运行脚本、安装依赖、构建项目、调用命令行工具。"
    )
    _SHELL_CMD_DESC = "要执行的 zsh 命令"
elif os.name != "nt":
    COMPUTER_DESC = LINUX_COMPUTER_DESC
    _COMPUTER_ACTIONS = ["screenshot", "type", "key", "wait", "launch", "clipboard_get", "clipboard_set"]
    _SHELL_DESC = (
        "在 Linux 上用 bash 执行命令（当前为标准用户，禁止 sudo 提权或修改系统级配置）。"
        "每次调用都是独立会话，默认工作目录为工作区；返回退出码、标准输出、标准错误。"
        "适合运行脚本、安装依赖、构建项目、调用命令行工具。"
    )
    _SHELL_CMD_DESC = "要执行的 bash 命令"
else:
    _COMPUTER_ACTIONS = [
        "screenshot", "move", "click", "double_click", "right_click", "middle_click",
        "drag", "scroll", "type", "key", "wait", "list_windows", "focus_window",
        "close_window", "minimize_window", "maximize_window", "launch",
        "clipboard_get", "clipboard_set",
    ]
    _SHELL_DESC = (
        "在 Windows 上用 PowerShell 执行命令（当前为标准用户，无管理员权限，禁止提权或修改系统级配置）。"
        "每次调用都是独立会话，默认工作目录为工作区；返回退出码、标准输出、标准错误。"
        "适合运行脚本、安装依赖、构建项目、调用命令行工具。"
    )
    _SHELL_CMD_DESC = "要执行的 PowerShell 命令"

TOOL_SPECS: list[ToolSpec] = []


def _register(*specs: ToolSpec) -> None:
    TOOL_SPECS.extend(specs)


# 延迟导入具体实现（它们会 from . import ToolContext, ToolResult）
from . import fs_tools, shell_tool, web_tools, system_tools  # noqa: E402
if os.name == "nt":
    from . import computer_tool as computer_impl  # noqa: E402
elif sys.platform == "darwin":
    from . import computer_tool_mac as computer_impl  # noqa: E402
else:
    from . import computer_tool_linux as computer_impl  # noqa: E402

_register(
    ToolSpec(
        name="shell", label="终端命令", icon="terminal", category="shell",
        description=_SHELL_DESC,
        parameters={
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": _SHELL_CMD_DESC},
                "cwd": {"type": "string", "description": "可选：工作目录（绝对路径，或相对工作区的路径）"},
                "timeout": {"type": "integer", "description": "超时秒数，默认 60，最大 600"},
            },
            "required": ["command"],
        },
        handler=shell_tool.run_shell,
    ),
    ToolSpec(
        name="read_file", label="读取文件", icon="file", category="files",
        description="读取文本文件内容，返回带行号的文本。大文件用 start_line / end_line 分段读取（每次最多 500 行）。相对路径基于工作区。",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "文件路径（绝对路径或相对工作区）"},
                "start_line": {"type": "integer", "description": "起始行号（从 1 开始），可选"},
                "end_line": {"type": "integer", "description": "结束行号（含），可选"},
            },
            "required": ["path"],
        },
        handler=fs_tools.read_file,
    ),
    ToolSpec(
        name="write_file", label="写入文件", icon="file-plus", category="files",
        description="把完整内容写入文件（UTF-8，覆盖已有文件，不存在则创建，自动建父目录）。修改已有文件请优先用 edit_file。",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "文件路径（绝对路径或相对工作区）"},
                "content": {"type": "string", "description": "要写入的完整文本内容"},
            },
            "required": ["path", "content"],
        },
        handler=fs_tools.write_file,
    ),
    ToolSpec(
        name="edit_file", label="编辑文件", icon="edit", category="files",
        description="精确替换文件中的一段文本：old_string 必须与文件中内容完全一致且默认只能出现一次（否则用更多上下文使其唯一，或 replace_all=true）。",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "文件路径"},
                "old_string": {"type": "string", "description": "要被替换的原文本（必须精确匹配）"},
                "new_string": {"type": "string", "description": "替换后的新文本"},
                "replace_all": {"type": "boolean", "description": "是否替换所有出现位置，默认 false"},
            },
            "required": ["path", "old_string", "new_string"],
        },
        handler=fs_tools.edit_file,
    ),
    ToolSpec(
        name="list_dir", label="浏览目录", icon="folder", category="files",
        description="列出目录内容（名称、类型、大小），可递归 1-4 层。相对路径基于工作区。",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "目录路径，默认工作区"},
                "depth": {"type": "integer", "description": "递归深度 1-4，默认 2"},
            },
        },
        handler=fs_tools.list_dir,
    ),
    ToolSpec(
        name="find_files", label="搜索文件", icon="search-files", category="files",
        description="在目录树中按文件名（pattern，支持通配符 * ?）和/或内容（content，正则）搜索文件，返回匹配路径及行号摘要。",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "搜索根目录，默认工作区"},
                "pattern": {"type": "string", "description": "文件名匹配，如 *.txt 或 report"},
                "content": {"type": "string", "description": "文件内容匹配（正则表达式或普通文本）"},
                "max_results": {"type": "integer", "description": "最多返回条数，默认 50"},
            },
        },
        handler=fs_tools.find_files,
    ),
    ToolSpec(
        name="file_op", label="文件操作", icon="file", category="files",
        description="文件/目录操作：action=move（移动）、copy（复制）、delete（删除，目录会连内容一起删）、mkdir（创建目录）、info（查看信息）。src 为源路径，move/copy 需要 dst。",
        parameters={
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["move", "copy", "delete", "mkdir", "info"], "description": "操作类型"},
                "src": {"type": "string", "description": "源路径（或要创建的目录 / 要查询的路径）"},
                "dst": {"type": "string", "description": "目标路径（move/copy 时必填）"},
            },
            "required": ["action", "src"],
        },
        handler=fs_tools.file_op,
    ),
    ToolSpec(
        name="computer", label="电脑操控", icon="monitor", category="computer",
        description=COMPUTER_DESC,
        parameters={
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": _COMPUTER_ACTIONS,
                    "description": "要执行的动作",
                },
                "x": {"type": "number", "description": "截图坐标 x"},
                "y": {"type": "number", "description": "截图坐标 y"},
                "x2": {"type": "number", "description": "拖动终点 x"},
                "y2": {"type": "number", "description": "拖动终点 y"},
                "text": {"type": "string", "description": "要键入的文本 / 剪贴板文本"},
                "keys": {"type": "string", "description": "按键组合，如 ctrl+c 或 alt+tab, enter"},
                "button": {"type": "string", "enum": ["left", "right", "middle"], "description": "鼠标按键"},
                "amount": {"type": "integer", "description": "滚动格数（正=向下，负=向上）"},
                "seconds": {"type": "number", "description": "等待秒数"},
                "title": {"type": "string", "description": "窗口标题的子串"},
                "path": {"type": "string", "description": "launch 的程序/文件/URL"},
                "args": {"type": "string", "description": "launch 的命令行参数（可选）"},
            },
            "required": ["action"],
        },
        handler=computer_impl.computer_action,
    ),
    ToolSpec(
        name="web_fetch", label="网页抓取", icon="globe", category="network",
        description="抓取一个 http(s) 网页并提取正文文本（HTML 自动去标签，返回标题、最终 URL 与正文）。",
        parameters={
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "要抓取的网址"},
                "max_chars": {"type": "integer", "description": "正文最大字符数，默认 8000，最大 30000"},
            },
            "required": ["url"],
        },
        handler=web_tools.web_fetch,
    ),
    ToolSpec(
        name="web_search", label="联网搜索", icon="search", category="network",
        description="用搜索引擎（Bing，失败自动回退 DuckDuckGo）搜索网页，返回标题、链接和摘要。",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "max_results": {"type": "integer", "description": "结果条数，默认 6，最大 15"},
            },
            "required": ["query"],
        },
        handler=web_tools.web_search,
    ),
    ToolSpec(
        name="system_info", label="系统信息", icon="cpu", category="system",
        description=("查看当前系统信息：时间、" + ("Windows" if os.name == "nt" else ("macOS" if sys.platform == "darwin" else "Linux")) + " 版本、用户与权限、CPU/内存/磁盘、屏幕分辨率、前台窗口、工作目录。"),
        parameters={"type": "object", "properties": {}},
        handler=system_tools.system_info,
    ),
)

TOOL_BY_NAME: dict[str, ToolSpec] = {t.name: t for t in TOOL_SPECS}
BUILTIN_TOOL_NAMES: set[str] = set(TOOL_BY_NAME)


def list_tool_specs(settings: dict | None = None) -> list[ToolSpec]:
    """当前实际可用的工具：内置工具（排除用户在「自由度」中停用的）+ 启用插件的工具。"""
    settings = settings or {}
    disabled_raw = settings.get("disabled_tools") or []
    disabled = {str(x) for x in disabled_raw} if isinstance(disabled_raw, list) else set()
    specs = [t for t in TOOL_SPECS if t.name not in disabled]
    try:
        from .. import plugins as plugins_mod
        plugin_specs = plugins_mod.plugin_tool_specs()
    except Exception:
        plugin_specs = []
    seen = {t.name for t in specs}
    for sp in plugin_specs:
        if sp.name in disabled or sp.name in BUILTIN_TOOL_NAMES or sp.name in seen:
            continue
        specs.append(sp)
        seen.add(sp.name)
    return specs


def get_tool_spec(name: str) -> ToolSpec | None:
    spec = TOOL_BY_NAME.get(name)
    if spec is not None:
        return spec
    try:
        from .. import plugins as plugins_mod
        for sp in plugins_mod.plugin_tool_specs():
            if sp.name == name:
                return sp
    except Exception:
        pass
    return None


def openai_tool_schemas(specs: list[ToolSpec] | None = None) -> list[dict]:
    specs = TOOL_SPECS if specs is None else specs
    return [
        {"name": t.name, "description": t.description, "parameters": t.parameters}
        for t in specs
    ]


def validate_tool_args(spec: ToolSpec, args: dict) -> list[str]:
    """按工具 JSON Schema 做严格校验，返回可操作的错误列表（空列表=通过）。

    拒绝未声明字段、类型错误、枚举错误与缺失必填项；错误信息直接告诉模型哪个字段错、
    允许值是什么，避免模型原样重试或把工具调用解析到不同对象上。
    """
    errors: list[str] = []
    if not isinstance(args, dict):
        return ["参数必须是 JSON 对象"]
    schema = spec.parameters if isinstance(spec.parameters, dict) else {}
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    required = schema.get("required") if isinstance(schema.get("required"), list) else []
    for key in required:
        if key not in args:
            p = props.get(key) or {}
            typ = p.get("type", "any")
            desc = p.get("description", "")
            errors.append(f"缺少必填字段 {key}（{typ}）" + (f"：{desc}" if desc else ""))
    allow_extra = schema.get("additionalProperties") is True
    for key, val in args.items():
        if key not in props:
            if not allow_extra:
                allowed = "、".join(props.keys()) if props else "（无参数）"
                errors.append(f"不允许的字段 {key}；允许的字段：{allowed}")
            continue
        p = props.get(key) or {}
        expected = p.get("type")
        if expected:
            types = expected if isinstance(expected, list) else [expected]
            ok = False
            for t in types:
                if t == "string":
                    ok = ok or isinstance(val, str)
                elif t == "integer":
                    ok = ok or (isinstance(val, int) and not isinstance(val, bool))
                elif t == "number":
                    ok = ok or (isinstance(val, (int, float)) and not isinstance(val, bool))
                elif t == "boolean":
                    ok = ok or isinstance(val, bool)
                elif t == "object":
                    ok = ok or isinstance(val, dict)
                elif t == "array":
                    ok = ok or isinstance(val, list)
                elif t == "null":
                    ok = ok or val is None
                else:
                    ok = True
            if not ok:
                errors.append(f"字段 {key} 类型错误：应为 {'/'.join(str(x) for x in types)}，实际是 {type(val).__name__}")
        enum = p.get("enum")
        if isinstance(enum, list) and enum and val not in enum:
            errors.append(f"字段 {key} 的值 {val!r} 不在允许值内；允许值：{'、'.join(str(x) for x in enum)}")
    return errors


def tool_argument_error(spec: ToolSpec, errors: list[str]) -> str:
    try:
        schema_text = json.dumps(spec.parameters or {}, ensure_ascii=False, separators=(",", ":"))
    except Exception:
        schema_text = "{}"
    if len(schema_text) > 900:
        schema_text = schema_text[:900] + "…"
    return (
        f"错误：工具「{spec.name}」（{spec.label}）参数校验失败："
        + "；".join(errors)
        + f"。请严格按以下 JSON Schema 重新调用：{schema_text}"
    )


def execute_tool(name: str, args: dict, ctx: ToolContext) -> ToolResult:
    spec = get_tool_spec(name)
    if spec is None:
        available = ", ".join(t.name for t in list_tool_specs(ctx.settings)) or "（无）"
        return ToolResult(f"错误：不存在名为 {name} 的工具。可用工具：{available}", is_error=True)
    if not isinstance(args, dict):
        return ToolResult("错误：工具参数必须是 JSON 对象", is_error=True)
    errors = validate_tool_args(spec, args)
    if errors:
        return ToolResult(tool_argument_error(spec, errors), is_error=True)
    try:
        res = spec.handler(args, ctx)
        if not isinstance(res, ToolResult):
            res = ToolResult(str(res))
        return res
    except Exception as e:
        return ToolResult(f"错误：{spec.label} 执行异常：{type(e).__name__}: {e}", is_error=True)


def permission_granted(spec: ToolSpec, settings: dict) -> bool:
    perms = settings.get("permissions") or {}
    if spec.category == "system":
        return True
    return bool(perms.get(spec.category, True))


def summarize_tool_call(name: str, args: dict) -> str:
    """给 UI / 审批卡片用的单行摘要。"""
    args = args or {}
    try:
        if name == "shell":
            cmd = str(args.get("command", "")).strip().replace("\n", " ")
            return cmd[:160]
        if name == "computer":
            a = args.get("action", "")
            if a == "screenshot":
                return "截屏"
            if a in ("type",):
                return f"键入「{str(args.get('text', ''))[:40]}」"
            if a == "key":
                return f"按键 {args.get('keys', '')}"
            if a in ("click", "double_click", "right_click", "middle_click", "move"):
                return f"{a} ({args.get('x', '?')}, {args.get('y', '?')})"
            if a in ("focus_window", "close_window", "minimize_window", "maximize_window"):
                return f"{a}「{args.get('title', '')}」"
            if a == "launch":
                return f"启动 {args.get('path', '')}"
            return str(a)
        for k in ("path", "url", "query", "src", "action"):
            if args.get(k):
                return str(args[k])[:160]
        if args:
            parts = []
            for k, v in args.items():
                try:
                    sv = json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
                except Exception:
                    sv = str(v)
                parts.append(f"{k}={sv.replace(chr(10), ' ')[:60]}")
            return ", ".join(parts)[:160]
    except Exception:
        pass
    return ""