"""macOS 电脑操控工具（系统自带 screencapture / pbcopy / pbpaste / osascript / open）。

首版 macOS 支持：屏幕截图、键盘输入、快捷键、打开应用/文件/URL、剪贴板读写、等待。
受 macOS 辅助功能（Accessibility）与屏幕录制权限限制，键盘输入首次使用需在
「系统设置 → 隐私与安全性 → 辅助功能 / 屏幕录制」中授权。鼠标与窗口级操作暂未开放。
"""
from __future__ import annotations

import os
import shlex
import subprocess
import time
from pathlib import Path

from ..paths import SCREENSHOTS_DIR
from . import ToolContext, ToolResult

SUPPORTED_ACTIONS = ("screenshot", "type", "key", "wait", "launch", "clipboard_get", "clipboard_set")

ACTION_LABELS = {
    "screenshot": "截屏", "type": "键入文字", "key": "按下快捷键", "wait": "等待",
    "launch": "启动程序/打开文件", "clipboard_get": "读取剪贴板", "clipboard_set": "写入剪贴板",
}

_KEY_CODES = {
    "enter": 36, "return": 36, "tab": 48, "space": 49, "delete": 51, "backspace": 51,
    "esc": 53, "escape": 53, "forwarddelete": 117, "forward_delete": 117,
    "home": 115, "end": 119, "pageup": 116, "pagedown": 121,
    "left": 123, "right": 124, "down": 125, "up": 126,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97,
    "f7": 98, "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111,
}

_MODIFIERS = {
    "ctrl": "control down", "control": "control down",
    "alt": "option down", "option": "option down", "opt": "option down",
    "shift": "shift down",
    "cmd": "command down", "command": "command down", "meta": "command down", "win": "command down",
}

_ASSIST_HINT = (
    "请到「系统设置 → 隐私与安全性 → 辅助功能」里允许 AI Assistant（或启动它的终端）控制电脑，"
    "然后重试。"
)


def ensure_dpi_aware() -> None:
    return None


def _osascript(script: str, timeout: float = 10.0) -> str:
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, timeout=timeout)
    except FileNotFoundError as e:
        raise RuntimeError("找不到 osascript（这不是 macOS 环境）") from e
    if r.returncode != 0:
        msg = (r.stderr or b"").decode("utf-8", "replace").strip()
        low = msg.lower()
        if "assistive" in low or "not allowed" in low or "1002" in msg or "osascript is not allowed" in low:
            raise RuntimeError("macOS 未授予辅助功能权限：" + _ASSIST_HINT)
        raise RuntimeError(msg or "osascript 执行失败")
    return (r.stdout or b"").decode("utf-8", "replace")


def clipboard_get() -> str:
    r = subprocess.run(["pbpaste"], capture_output=True, timeout=5)
    if r.returncode != 0:
        return ""
    return (r.stdout or b"").decode("utf-8", "replace")


def clipboard_set(text: str) -> None:
    r = subprocess.run(["pbcopy"], input=str(text).encode("utf-8"), capture_output=True, timeout=5)
    if r.returncode != 0:
        raise RuntimeError("写入 macOS 剪贴板失败")


def foreground_title() -> str:
    try:
        return _osascript(
            'tell application "System Events" to get name of first application process whose frontmost is true',
            timeout=3,
        ).strip()
    except Exception:
        return ""


def _applescript_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _send_key_token(token: str, mods: list[str]) -> None:
    tok = token.strip().lower()
    using = f" using {{{', '.join(mods)}}}" if mods else ""
    if tok in _KEY_CODES:
        _osascript(f'tell application "System Events" to key code {_KEY_CODES[tok]}{using}')
        return
    if len(token) == 1:
        _osascript(f'tell application "System Events" to keystroke "{_applescript_escape(token)}"{using}')
        return
    raise ValueError(f"不支持的按键：{token}")


def press_combo(combo: str) -> None:
    parts = [p.strip() for p in combo.split("+") if p.strip()]
    if not parts:
        raise ValueError("快捷键为空")
    mods: list[str] = []
    key_token = ""
    for p in parts:
        low = p.lower()
        if low in _MODIFIERS:
            mods.append(_MODIFIERS[low])
        elif key_token:
            raise ValueError(f"快捷键格式不正确：{combo}")
        else:
            key_token = p
    if not key_token:
        raise ValueError(f"快捷键缺少主键：{combo}")
    _send_key_token(key_token, mods)


def type_text(text: str) -> None:
    """通过剪贴板粘贴输入 Unicode 文本，完成后恢复原剪贴板内容。"""
    old = ""
    try:
        old = clipboard_get()
    except Exception:
        old = ""
    clipboard_set(text)
    try:
        _osascript('tell application "System Events" to keystroke "v" using {command down}')
        time.sleep(0.15)
    finally:
        try:
            clipboard_set(old)
        except Exception:
            pass


def take_screenshot(ctx: ToolContext) -> ToolResult:
    from PIL import Image

    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    name = f"shot_{int(time.time() * 1000)}.jpg"
    out = SCREENSHOTS_DIR / name
    cap = "/usr/sbin/screencapture"
    if not Path(cap).exists():
        cap = "screencapture"
    error = ""
    try:
        r = subprocess.run([cap, "-x", "-t", "jpg", str(out)], capture_output=True, timeout=15)
        if r.returncode != 0:
            error = (r.stderr or b"").decode("utf-8", "replace").strip() or "screencapture 返回非零退出码"
    except Exception as e:
        error = str(e)
    im = None
    if out.exists() and out.stat().st_size > 0:
        try:
            im = Image.open(out)
            im.load()
        except Exception as e:
            im = None
            error = str(e)
    if im is None:
        try:
            from PIL import ImageGrab
            im = ImageGrab.grab()
        except Exception as e:
            im = None
            error = error or str(e)
    if im is None or getattr(im, "width", 0) == 0:
        return ToolResult(
            "错误：截屏失败：" + (error or "没有拿到屏幕图像")
            + "。请到「系统设置 → 隐私与安全性 → 屏幕录制」中允许 AI Assistant，然后重试。",
            is_error=True,
        )
    orig_w, orig_h = im.size
    max_side = 1600
    try:
        max_side = int(ctx.settings.get("screenshot_max_side") or 1600)
    except Exception:
        pass
    scale = min(1.0, max_side / max(orig_w, orig_h))
    if scale < 1.0:
        im = im.resize((max(1, round(orig_w * scale)), max(1, round(orig_h * scale))), Image.Resampling.LANCZOS)
    if im.mode != "RGB":
        im = im.convert("RGB")
    im.save(out, "JPEG", quality=72, subsampling=1)
    fg = foreground_title()
    text = (
        f"截图成功：图片 {im.width}×{im.height} 像素（macOS 屏幕）。\n"
        f"当前前台应用：{fg or '（无）'}"
    )
    return ToolResult(text, image=f"screenshots/{name}")


def _launch(path: str, raw_args: str = "") -> str:
    path = path.strip().strip('"')
    if not path:
        raise ValueError("path 不能为空")
    if raw_args:
        args_list = shlex.split(raw_args)
        subprocess.Popen([path] + args_list, start_new_session=True)
        return f"已启动进程：{path} {' '.join(args_list)}"
    low = path.lower()
    if low.startswith(("http://", "https://")):
        subprocess.run(["open", path], check=True, timeout=10)
        return f"已用默认浏览器打开：{path}"
    if os.path.exists(path):
        subprocess.run(["open", path], check=True, timeout=10)
        return f"已用默认程序打开：{path}"
    subprocess.run(["open", "-a", path], check=True, timeout=10)
    return f"已启动：{path}"


def _num(value, name: str) -> float:
    if value is None:
        raise ValueError(f"缺少 {name} 参数")
    try:
        return float(value)
    except Exception:
        raise ValueError(f"{name} 必须是数字")


def computer_action(args: dict, ctx: ToolContext) -> ToolResult:
    action = str(args.get("action") or "").strip().lower()
    if not action:
        return ToolResult("错误：缺少 action 参数", is_error=True)
    if action not in SUPPORTED_ACTIONS:
        return ToolResult(
            f"错误：macOS 首版暂不支持电脑操控动作「{action}」。"
            f"当前可用：{', '.join(SUPPORTED_ACTIONS)}。"
            "鼠标与窗口级操作可在 Windows 版使用；macOS 版可改用 shell、文件与网页工具完成任务。",
            is_error=True,
        )

    if action == "screenshot":
        return take_screenshot(ctx)

    if action == "type":
        text = args.get("text")
        if text is None:
            return ToolResult("错误：type 需要 text 参数", is_error=True)
        text = str(text)
        if len(text) > 4000:
            return ToolResult("错误：单次键入文本过长（上限 4000 字符），请分段输入", is_error=True)
        try:
            type_text(text)
        except Exception as e:
            return ToolResult(f"错误：{e}", is_error=True)
        preview = text.replace("\n", "\\n")[:60]
        return ToolResult(f"已键入 {len(text)} 个字符：{preview}{'…' if len(text) > 60 else ''}。")

    if action == "key":
        keys = args.get("keys") or args.get("text")
        if not keys:
            return ToolResult("错误：key 需要 keys 参数，例如 \"cmd+c\" / \"cmd+tab\" / \"enter\"", is_error=True)
        combos = [c.strip() for c in str(keys).split(",") if c.strip()]
        try:
            for c in combos:
                press_combo(c)
                time.sleep(0.08)
        except Exception as e:
            return ToolResult(f"错误：{e}", is_error=True)
        return ToolResult(f"已按下：{', '.join(combos)}。")

    if action == "wait":
        secs = _num(args.get("seconds", 1), "seconds")
        secs = max(0.1, min(30.0, secs))
        time.sleep(secs)
        return ToolResult(f"已等待 {secs:g} 秒")

    if action == "launch":
        path = str(args.get("path") or args.get("text") or "")
        if not path:
            return ToolResult("错误：launch 需要 path（程序名、文件路径或 URL）", is_error=True)
        try:
            msg = _launch(path, str(args.get("args") or ""))
        except Exception as e:
            return ToolResult(f"错误：启动失败：{e}", is_error=True)
        time.sleep(0.4)
        return ToolResult(msg)

    if action == "clipboard_get":
        try:
            txt = clipboard_get()
        except Exception as e:
            return ToolResult(f"错误：{e}", is_error=True)
        return ToolResult("剪贴板内容：\n" + (txt if txt else "（空或不是文本）"))

    if action == "clipboard_set":
        text = str(args.get("text") if args.get("text") is not None else "")
        try:
            clipboard_set(text)
        except Exception as e:
            return ToolResult(f"错误：{e}", is_error=True)
        return ToolResult(f"已写入剪贴板（{len(text)} 字符）")

    return ToolResult(f"错误：未知的 action「{action}」。可用动作：{', '.join(SUPPORTED_ACTIONS)}", is_error=True)