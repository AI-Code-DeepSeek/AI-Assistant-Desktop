"""Linux 电脑操控工具（X11 用 xdotool/xclip，Wayland 用 wtype/wl-clipboard/grim）。

Linux 版支持：屏幕截图、键盘输入、快捷键、打开应用/文件/URL、剪贴板读写、等待。
鼠标与窗口级动作暂未开放；缺少桌面命令行工具时会返回明确的安装提示。
"""
from __future__ import annotations

import os
import shlex
import shutil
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

_INSTALL_HINT = (
    "请安装对应工具后重试：X11 可安装 xdotool xclip scrot（Debian/Ubuntu："
    "`sudo apt install xdotool xclip scrot`）；Wayland 可安装 wtype wl-clipboard grim。"
)

_MODIFIERS = {
    "ctrl": "ctrl", "control": "ctrl", "alt": "alt", "option": "alt",
    "shift": "shift", "cmd": "super", "command": "super", "meta": "super",
    "super": "super", "win": "super", "windows": "super",
}

_KEYS = {
    "enter": "Return", "return": "Return", "tab": "Tab", "space": "space",
    "delete": "Delete", "backspace": "BackSpace", "esc": "Escape", "escape": "Escape",
    "home": "Home", "end": "End", "pageup": "Prior", "pagedown": "Next",
    "left": "Left", "right": "Right", "up": "Up", "down": "Down",
    "f1": "F1", "f2": "F2", "f3": "F3", "f4": "F4", "f5": "F5", "f6": "F6",
    "f7": "F7", "f8": "F8", "f9": "F9", "f10": "F10", "f11": "F11", "f12": "F12",
}


def ensure_dpi_aware() -> None:
    return None


def _which(*names: str) -> str | None:
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


def _wayland() -> bool:
    return bool(os.environ.get("WAYLAND_DISPLAY"))


def _run(args: list[str], timeout: float = 5.0, input_bytes: bytes | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(args, input=input_bytes, capture_output=True, timeout=timeout)


def clipboard_get() -> str:
    cmds: list[list[str]] = []
    if _wayland():
        cmds.append(["wl-paste", "--no-newline"])
    cmds.extend([["xclip", "-o", "-selection", "clipboard"], ["xsel", "--clipboard", "--output"], ["wl-paste", "--no-newline"]])
    for cmd in cmds:
        if not shutil.which(cmd[0]):
            continue
        try:
            r = _run(cmd, timeout=5)
            if r.returncode == 0:
                return (r.stdout or b"").decode("utf-8", "replace")
        except Exception:
            continue
    return ""


def clipboard_set(text: str) -> None:
    data = str(text).encode("utf-8")
    cmds: list[list[str]] = []
    if _wayland():
        cmds.append(["wl-copy"])
    cmds.extend([["xclip", "-i", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"], ["wl-copy"]])
    for cmd in cmds:
        if not shutil.which(cmd[0]):
            continue
        try:
            r = _run(cmd, timeout=5, input_bytes=data)
            if r.returncode == 0:
                return
        except Exception:
            continue
    raise RuntimeError("写入 Linux 剪贴板失败：未找到可用的 xclip / xsel / wl-copy。" + _INSTALL_HINT)


def foreground_title() -> str:
    try:
        if _wayland():
            wlr = _which("swaymsg", "hyprctl")
            if wlr and Path(wlr).name == "hyprctl":
                r = _run([wlr, "activewindow"], timeout=3)
                if r.returncode == 0:
                    for line in (r.stdout or b"").decode("utf-8", "ignore").splitlines():
                        if line.strip().startswith("title:"):
                            return line.split(":", 1)[1].strip()
        if shutil.which("xdotool"):
            r = _run(["xdotool", "getactivewindow", "getwindowname"], timeout=3)
            if r.returncode == 0:
                return (r.stdout or b"").decode("utf-8", "replace").strip()
        if shutil.which("xprop"):
            r = _run(["xprop", "-root", "_NET_ACTIVE_WINDOW"], timeout=3)
            if r.returncode == 0:
                wid = (r.stdout or b"").decode("utf-8", "ignore").strip().split()[-1]
                if wid and wid != "0x0":
                    r2 = _run(["xprop", "-id", wid, "_NET_WM_NAME"], timeout=3)
                    text = (r2.stdout or b"").decode("utf-8", "ignore")
                    if "=" in text:
                        return text.split("=", 1)[1].strip().strip('"')
    except Exception:
        pass
    return ""


def _xdotool_key(combo: str) -> str:
    parts = [p.strip() for p in combo.split("+") if p.strip()]
    if not parts:
        raise ValueError("快捷键为空")
    mapped: list[str] = []
    for p in parts:
        low = p.lower()
        if low in _MODIFIERS:
            mapped.append(_MODIFIERS[low])
        elif low in _KEYS:
            mapped.append(_KEYS[low])
        elif len(p) == 1:
            mapped.append(p)
        else:
            raise ValueError(f"不支持的按键：{p}")
    return "+".join(mapped)


def press_combo(combo: str) -> None:
    xdotool = shutil.which("xdotool")
    if not xdotool:
        raise RuntimeError("Linux 快捷键输入需要 xdotool。" + _INSTALL_HINT)
    r = _run([xdotool, "key", "--clearmodifiers", _xdotool_key(combo)], timeout=5)
    if r.returncode != 0:
        msg = (r.stderr or b"").decode("utf-8", "replace").strip()
        raise RuntimeError(msg or "xdotool 按键失败")


def type_text(text: str) -> None:
    if _wayland() and shutil.which("wtype"):
        r = _run(["wtype", "-"], timeout=20, input_bytes=text.encode("utf-8"))
        if r.returncode == 0:
            return
        msg = (r.stderr or b"").decode("utf-8", "replace").strip()
        raise RuntimeError(msg or "wtype 输入失败")
    xdotool = shutil.which("xdotool")
    if not xdotool:
        raise RuntimeError("Linux 键盘输入需要 xdotool（X11）或 wtype（Wayland）。" + _INSTALL_HINT)
    r = _run([xdotool, "type", "--clearmodifiers", "--delay", "12", "--", text], timeout=30)
    if r.returncode != 0:
        msg = (r.stderr or b"").decode("utf-8", "replace").strip()
        raise RuntimeError(msg or "xdotool 输入失败")


def take_screenshot(ctx: ToolContext) -> ToolResult:
    from PIL import Image

    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    name = f"shot_{int(time.time() * 1000)}.jpg"
    out = SCREENSHOTS_DIR / name
    errors: list[str] = []

    candidates: list[list[str]] = []
    if _wayland() and shutil.which("grim"):
        candidates.append(["grim", str(out)])
    if shutil.which("gnome-screenshot"):
        candidates.append(["gnome-screenshot", "-f", str(out)])
    if shutil.which("spectacle"):
        candidates.append(["spectacle", "-b", "-n", "-o", str(out)])
    if shutil.which("scrot"):
        candidates.append(["scrot", "-o", str(out)])
    if shutil.which("import"):
        candidates.append(["import", "-window", "root", str(out)])
    if _wayland() and shutil.which("grim"):
        candidates.append(["grim", str(out)])

    for cmd in candidates:
        try:
            r = _run(cmd, timeout=15)
            if r.returncode == 0 and out.exists() and out.stat().st_size > 0:
                break
            errors.append((r.stderr or b"").decode("utf-8", "replace").strip() or f"{Path(cmd[0]).name} 返回 {r.returncode}")
        except Exception as e:
            errors.append(str(e))

    im = None
    if out.exists() and out.stat().st_size > 0:
        try:
            im = Image.open(out)
            im.load()
        except Exception as e:
            im = None
            errors.append(str(e))
    if im is None:
        try:
            from PIL import ImageGrab
            im = ImageGrab.grab()
        except Exception as e:
            im = None
            errors.append(str(e))
    if im is None or getattr(im, "width", 0) == 0:
        detail = "；".join([e for e in errors if e][:3])
        return ToolResult(
            "错误：Linux 截屏失败：" + (detail or "没有拿到屏幕图像") + "。" + _INSTALL_HINT,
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
        f"截图成功：图片 {im.width}×{im.height} 像素（Linux 屏幕）。\n"
        f"当前前台窗口：{fg or '（无）'}"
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
    if low.startswith(("http://", "https://")) or os.path.exists(path):
        xdg = shutil.which("xdg-open")
        if not xdg:
            raise RuntimeError("找不到 xdg-open，无法调用默认程序打开")
        subprocess.run([xdg, path], check=True, timeout=10, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"已用默认程序打开：{path}"
    try:
        subprocess.Popen([path], start_new_session=True)
        return f"已启动：{path}"
    except FileNotFoundError:
        gtk = shutil.which("gtk-launch")
        if gtk:
            subprocess.run([gtk, path], check=True, timeout=10, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return f"已启动：{path}"
        raise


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
            f"错误：Linux 版暂不支持电脑操控动作「{action}」。"
            f"当前可用：{', '.join(SUPPORTED_ACTIONS)}。"
            "鼠标与窗口级操作可在 Windows 版使用；Linux 版可改用 shell、文件与网页工具完成任务。",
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
            return ToolResult("错误：key 需要 keys 参数，例如 \"ctrl+c\" / \"alt+tab\" / \"enter\"", is_error=True)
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
