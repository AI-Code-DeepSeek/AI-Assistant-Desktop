"""电脑操控工具：截屏、鼠标、键盘（Unicode 输入）、窗口管理、启动应用、剪贴板。

全部通过 Win32 API（ctypes）直接实现，无第三方自动化依赖；进程以当前标准用户运行，
无法向管理员窗口发送输入（Windows UIPI 限制）、也无法提权。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import threading
import time
from pathlib import Path

from ..paths import DATA_DIR, SCREENSHOTS_DIR
from . import ToolContext, ToolResult

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# --------------------------------------------------------------------------- #
# DPI 感知：必须在任何 GDI/窗口 API 之前调用，否则高缩放屏坐标与截图不一致
# --------------------------------------------------------------------------- #
_dpi_done = False


def ensure_dpi_aware() -> None:
    global _dpi_done
    if _dpi_done:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_AWARE
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass
    _dpi_done = True


# --------------------------------------------------------------------------- #
# Win32 结构体与原型
# --------------------------------------------------------------------------- #
ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
        ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
        ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wt.UINT
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.SetCursorPos.restype = wt.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.GetCursorPos.restype = wt.BOOL
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.GetForegroundWindow.restype = wt.HWND
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL
user32.IsIconic.argtypes = [wt.HWND]
user32.IsIconic.restype = wt.BOOL
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.ShowWindow.restype = wt.BOOL
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.restype = wt.BOOL
user32.BringWindowToTop.argtypes = [wt.HWND]
user32.BringWindowToTop.restype = wt.BOOL
user32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
user32.AttachThreadInput.restype = wt.BOOL
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.SetWindowPos.restype = wt.BOOL
user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindow.restype = wt.BOOL
try:
    user32.SwitchToThisWindow.argtypes = [wt.HWND, wt.BOOL]
    user32.SwitchToThisWindow.restype = None
except Exception:
    pass
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostMessageW.restype = wt.BOOL
user32.OpenClipboard.argtypes = [wt.HWND]
user32.OpenClipboard.restype = wt.BOOL
user32.CloseClipboard.restype = wt.BOOL
user32.EmptyClipboard.restype = wt.BOOL
user32.GetClipboardData.argtypes = [wt.UINT]
user32.GetClipboardData.restype = wt.HANDLE
user32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
user32.SetClipboardData.restype = wt.HANDLE
user32.keybd_event.argtypes = [wt.BYTE, wt.BYTE, wt.DWORD, ULONG_PTR]
user32.keybd_event.restype = None

kernel32.GetCurrentThreadId.restype = wt.DWORD
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CloseHandle.restype = wt.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.QueryFullProcessImageNameW.restype = wt.BOOL
kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wt.HANDLE
kernel32.GlobalLock.argtypes = [wt.HANDLE]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wt.HANDLE]
kernel32.GlobalUnlock.restype = wt.BOOL
kernel32.GlobalFree.argtypes = [wt.HANDLE]
kernel32.GlobalFree.restype = wt.HANDLE

# 常量
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_UNICODE = 0x0004
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
WM_CLOSE = 0x0010
SW_MINIMIZE = 6
SW_RESTORE = 9
SW_MAXIMIZE = 3
SW_SHOW = 5
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_SHOWWINDOW = 0x0040

# 截图坐标 → 屏幕坐标 的映射状态（最近一次截图）
_shot_lock = threading.Lock()
_last_shot: dict | None = None
_last_shot_sig: bytes | None = None
_shot_sig_size: tuple[int, int] | None = None


# --------------------------------------------------------------------------- #
# 通用辅助
# --------------------------------------------------------------------------- #
def _num(v, name: str) -> float:
    try:
        return float(v)
    except Exception:
        raise ValueError(f"参数 {name} 必须是数字，收到：{v!r}")


def _bool(v) -> bool:
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "on")
    return bool(v)


def _foreground_title() -> str:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 2)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def _process_name(pid: int) -> str:
    h = kernel32.OpenProcess(0x1000, False, int(pid))
    if not h:
        return "?"
    try:
        buf = ctypes.create_unicode_buffer(520)
        size = wt.DWORD(520)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value)
        return "?"
    finally:
        kernel32.CloseHandle(h)


def _send_mouse(flags: int, data: int = 0, dx: int = 0, dy: int = 0) -> None:
    inp = INPUT()
    inp.type = 0
    inp.mi = MOUSEINPUT(dx, dy, data & 0xFFFFFFFF, flags, 0, 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def _send_key(vk: int, up: bool = False, extended: bool = False) -> None:
    flags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_EXTENDEDKEY if extended else 0)
    inp = INPUT()
    inp.type = 1
    inp.ki = KEYBDINPUT(vk, 0, flags, 0, 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def _send_unicode_unit(unit: int, up: bool) -> None:
    flags = KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0)
    inp = INPUT()
    inp.type = 1
    inp.ki = KEYBDINPUT(0, unit, flags, 0, 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def _virtual_screen() -> tuple[int, int, int, int]:
    return (
        user32.GetSystemMetrics(76),
        user32.GetSystemMetrics(77),
        user32.GetSystemMetrics(78),
        user32.GetSystemMetrics(79),
    )


def _map_xy(x: float, y: float) -> tuple[int, int]:
    """把截图像素坐标映射为屏幕物理坐标（没有截图时按原值处理）。"""
    with _shot_lock:
        s = _last_shot
    if s:
        sx = s["vx"] + x * s["vw"] / s["img_w"]
        sy = s["vy"] + y * s["vh"] / s["img_h"]
        return int(round(sx)), int(round(sy))
    return int(round(x)), int(round(y))


# --------------------------------------------------------------------------- #
# 截屏
# --------------------------------------------------------------------------- #
def take_screenshot(ctx: ToolContext) -> ToolResult:
    global _last_shot, _last_shot_sig, _shot_sig_size
    ensure_dpi_aware()
    from PIL import Image, ImageGrab  # 延迟导入，确保 DPI 感知已设置

    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        im = ImageGrab.grab(all_screens=True)
    except Exception as e:
        return ToolResult(f"错误：截屏失败：{e}", is_error=True)
    if im is None or im.width == 0:
        return ToolResult("错误：截屏失败（没有拿到屏幕图像，可能当前会话没有可捕获的桌面）", is_error=True)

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
    name = f"shot_{int(time.time() * 1000)}.jpg"
    out = SCREENSHOTS_DIR / name
    im.save(out, "JPEG", quality=72, subsampling=1)

    # 画面指纹：和上一张截图对比，若几乎没变化就明确提示模型不要反复截图自检
    similar = False
    try:
        small = im.convert("L").resize((32, 18), Image.Resampling.BILINEAR)
        sig = small.tobytes()
        with _shot_lock:
            prev = _last_shot_sig
            prev_size = _shot_sig_size
            if prev is not None and prev_size == small.size and len(prev) == len(sig):
                mad = sum(abs(a - b) for a, b in zip(sig, prev)) / max(1, len(sig))
                similar = mad < 1.2
            _last_shot_sig = sig
            _shot_sig_size = small.size
    except Exception:
        similar = False

    vx, vy, vw, vh = _virtual_screen()
    with _shot_lock:
        _last_shot = {
            "img_w": im.width, "img_h": im.height,
            "vx": vx, "vy": vy, "vw": vw, "vh": vh, "ts": time.time(),
        }
    fg = _foreground_title()
    text = (
        f"截图成功：图片 {im.width}×{im.height} 像素（虚拟屏 {vw}×{vh}，原点 ({vx},{vy})）。\n"
        f"后续点击/拖动/滚动请直接使用这张图片的像素坐标（左上角为 0,0）。\n"
        f"当前前台窗口：{fg or '（无）'}"
    )
    if similar:
        text += "\n注意：画面与上一张截图几乎完全相同（可能画面未变化或操作未生效）。不要连续重复截图自检；请依据工具文字结果判断，或如实告诉用户。"
    return ToolResult(text, image=f"screenshots/{name}")


# --------------------------------------------------------------------------- #
# 鼠标 / 键盘
# --------------------------------------------------------------------------- #
_BUTTON_FLAGS = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}


def _click(x, y, button: str = "left", clicks: int = 1) -> tuple[int, int]:
    button = button if button in _BUTTON_FLAGS else "left"
    down, up = _BUTTON_FLAGS[button]
    sx, sy = _map_xy(_num(x, "x"), _num(y, "y"))
    user32.SetCursorPos(sx, sy)
    time.sleep(0.05)
    clicks = max(1, min(3, int(clicks)))
    for i in range(clicks):
        _send_mouse(down)
        time.sleep(0.025)
        _send_mouse(up)
        if i + 1 < clicks:
            time.sleep(0.08)
    time.sleep(0.05)
    return sx, sy


_VK: dict[str, int] = {
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "windows": 0x5B, "cmd": 0x5B,
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20,
    "backspace": 0x08, "bksp": 0x08, "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "ins": 0x2D,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "pgup": 0x21, "pgdn": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "capslock": 0x14, "printscreen": 0x2C,
    "minus": 0xBD, "plus": 0xBB, "comma": 0xBC, "period": 0xBE, "slash": 0xBF, "backslash": 0xDC,
    "semicolon": 0xBA, "quote": 0xDE, "bracketleft": 0xDB, "bracketright": 0xDD, "backtick": 0xC0,
    "volumeup": 0xAF, "volumedown": 0xAE, "volumemute": 0xAD, "playpause": 0xB3, "nexttrack": 0xB0, "prevtrack": 0xB1,
}
for _i in range(1, 13):
    _VK[f"f{_i}"] = 0x6F + _i
_VK_EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2C, 0x2D, 0x2E, 0x5B, 0x5C, 0x5D, 0x90, 0xAF, 0xAE, 0xAD, 0xB3, 0xB0, 0xB1}


def _resolve_key_token(tok: str) -> tuple[int, bool, int]:
    """返回 (vk, extended, 额外需要的修饰键位: 1 shift 2 ctrl 4 alt)。"""
    t = tok.strip().lower()
    if t in _VK:
        vk = _VK[t]
        return vk, (vk in _VK_EXTENDED), 0
    if len(t) == 1:
        ch = t
        if "a" <= ch <= "z" or "0" <= ch <= "9":
            return ord(ch.upper()), False, 0
        res = user32.VkKeyScanW(ctypes.c_wchar(ch))
        if res == -1 or res == 0xFFFF:
            raise ValueError(f"无法识别的按键：{tok}")
        vk = res & 0xFF
        state = (res >> 8) & 0xFF
        need = 0
        if state & 1:
            need |= 1  # shift
        if state & 2:
            need |= 2  # ctrl
        if state & 4:
            need |= 4  # alt
        return vk, (vk in _VK_EXTENDED), need
    raise ValueError(f"无法识别的按键：{tok}")


def press_combo(combo: str) -> None:
    parts = [p for p in (x.strip() for x in combo.split("+")) if p]
    if not parts:
        raise ValueError("keys 不能为空")
    main_tok = parts[-1]
    mods = [p.lower() for p in parts[:-1]]
    mod_map = {"ctrl": "ctrl", "control": "ctrl", "alt": "alt", "shift": "shift", "win": "win", "windows": "win", "cmd": "win"}
    mods_norm: list[str] = []
    for m in mods:
        if m not in mod_map:
            raise ValueError(f"无法识别的修饰键：{m}")
        if mod_map[m] not in mods_norm:
            mods_norm.append(mod_map[m])
    vk, ext, need = _resolve_key_token(main_tok)
    if need & 1 and "shift" not in mods_norm:
        mods_norm.append("shift")
    if need & 2 and "ctrl" not in mods_norm:
        mods_norm.append("ctrl")
    if need & 4 and "alt" not in mods_norm:
        mods_norm.append("alt")

    order = [m for m in ("ctrl", "alt", "shift", "win") if m in mods_norm]
    for m in order:
        mvk = _VK[m]
        _send_key(mvk, up=False, extended=(mvk in _VK_EXTENDED))
        time.sleep(0.015)
    _send_key(vk, up=False, extended=ext)
    time.sleep(0.03)
    _send_key(vk, up=True, extended=ext)
    for m in reversed(order):
        mvk = _VK[m]
        _send_key(mvk, up=True, extended=(mvk in _VK_EXTENDED))
        time.sleep(0.015)
    time.sleep(0.03)


def type_text(text: str) -> None:
    data = text.encode("utf-16-le", "surrogatepass")
    for i in range(0, len(data), 2):
        unit = data[i] | (data[i + 1] << 8)
        if unit == 0x0D:  # \r 跳过，\r\n 由 \n 处理
            continue
        if unit == 0x0A:
            _send_key(0x0D)
            time.sleep(0.03)
            continue
        if unit == 0x09:
            _send_key(0x09)
            time.sleep(0.03)
            continue
        _send_unicode_unit(unit, False)
        time.sleep(0.004)
        _send_unicode_unit(unit, True)
        time.sleep(0.004)


# --------------------------------------------------------------------------- #
# 窗口
# --------------------------------------------------------------------------- #
def list_windows() -> list[dict]:
    result: list[dict] = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def _cb(hwnd, _lp):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if n <= 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 2)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            title = buf.value.strip()
            if not title:
                return True
            pid = wt.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            result.append({
                "hwnd": int(hwnd or 0),
                "title": title,
                "pid": pid.value,
                "proc": _process_name(pid.value),
                "minimized": bool(user32.IsIconic(hwnd)),
            })
        except Exception:
            pass
        return True

    user32.EnumWindows(_cb, 0)
    return result


def _find_window(title: str) -> dict | None:
    t = (title or "").strip().lower()
    if not t:
        return None
    wins = list_windows()
    for w in wins:
        if w["title"].lower() == t:
            return w
    for w in wins:
        if t in w["title"].lower():
            return w
    return None


def _focus_hwnd(hwnd: int) -> bool:
    """可靠地把窗口置于前台，并以 GetForegroundWindow() 实测验证是否成功。"""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        else:
            user32.ShowWindow(hwnd, SW_SHOW)
        time.sleep(0.06)

        # 用 SendInput 轻敲 ALT，解除 Windows 的前台锁定
        _send_key(0x12)
        time.sleep(0.02)
        _send_key(0x12, up=True)
        time.sleep(0.04)

        # 先置顶再取消置顶，强制把窗口抬到 Z 序最上（不会留下 always-on-top）
        user32.SetWindowPos(hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
        user32.SetWindowPos(hwnd, ctypes.c_void_p(-2), 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
        time.sleep(0.04)
        user32.SetForegroundWindow(hwnd)

        if user32.GetForegroundWindow() != hwnd:
            fg = user32.GetForegroundWindow()
            tid_cur = kernel32.GetCurrentThreadId()
            attached: list[int] = []
            for target in (fg, hwnd):
                tid = user32.GetWindowThreadProcessId(target, None) if target else 0
                if tid and tid != tid_cur and tid not in attached:
                    if user32.AttachThreadInput(tid_cur, tid, True):
                        attached.append(tid)
            try:
                user32.BringWindowToTop(hwnd)
                user32.SetForegroundWindow(hwnd)
                if user32.GetForegroundWindow() != hwnd and hasattr(user32, "SwitchToThisWindow"):
                    user32.SwitchToThisWindow(hwnd, True)
            finally:
                for tid in attached:
                    user32.AttachThreadInput(tid_cur, tid, False)

        time.sleep(0.3)
        return bool(user32.GetForegroundWindow() == hwnd)
    except Exception:
        return False


def _launch(path: str, raw_args: str = "") -> str:
    path = path.strip().strip('"')
    if not path:
        raise ValueError("path 不能为空")
    args_list = []
    if raw_args:
        import shlex
        args_list = shlex.split(raw_args, posix=False)
        args_list = [a.strip('"') for a in args_list]
    if args_list:
        subprocess.Popen([path] + args_list, creationflags=0x00000008 | 0x00000200)
        return f"已启动进程：{path} {' '.join(args_list)}"
    low = path.lower()
    if low.startswith(("http://", "https://")) or os.path.exists(path):
        os.startfile(path)  # type: ignore[attr-defined]
        return f"已用默认程序打开：{path}"
    try:
        os.startfile(path)  # type: ignore[attr-defined]
        return f"已启动：{path}"
    except OSError:
        subprocess.Popen(["cmd", "/c", "start", "", path], creationflags=0x08000000)
        return f"已启动：{path}"


# --------------------------------------------------------------------------- #
# 剪贴板
# --------------------------------------------------------------------------- #
def clipboard_get() -> str:
    for _ in range(20):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("剪贴板被其他程序占用，无法读取")
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return ""
        ptr = kernel32.GlobalLock(h)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def clipboard_set(text: str) -> None:
    for _ in range(20):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("剪贴板被其他程序占用，无法写入")
    try:
        user32.EmptyClipboard()
        data = (text + "\x00").encode("utf-16-le")
        h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not h:
            raise RuntimeError("GlobalAlloc 失败")
        ptr = kernel32.GlobalLock(h)
        if not ptr:
            kernel32.GlobalFree(h)
            raise RuntimeError("GlobalLock 失败")
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(h)
        if not user32.SetClipboardData(CF_UNICODETEXT, h):
            kernel32.GlobalFree(h)
            raise RuntimeError("SetClipboardData 失败")
    finally:
        user32.CloseClipboard()


# --------------------------------------------------------------------------- #
# 统一入口
# --------------------------------------------------------------------------- #
ACTION_LABELS = {
    "screenshot": "截屏", "move": "移动鼠标", "click": "左键单击", "double_click": "双击", "right_click": "右键单击",
    "middle_click": "中键单击", "drag": "拖动", "scroll": "滚轮滚动", "type": "键入文字", "key": "按下快捷键",
    "wait": "等待", "list_windows": "列出窗口", "focus_window": "聚焦窗口", "close_window": "关闭窗口",
    "minimize_window": "最小化窗口", "maximize_window": "最大化窗口", "launch": "启动程序/打开文件",
    "clipboard_get": "读取剪贴板", "clipboard_set": "写入剪贴板",
}


def computer_action(args: dict, ctx: ToolContext) -> ToolResult:
    ensure_dpi_aware()
    action = str(args.get("action") or "").strip().lower()
    if not action:
        return ToolResult("错误：缺少 action 参数", is_error=True)

    if action == "screenshot":
        return take_screenshot(ctx)

    if action == "move":
        sx, sy = _map_xy(_num(args.get("x"), "x"), _num(args.get("y"), "y"))
        user32.SetCursorPos(sx, sy)
        return ToolResult(f"鼠标已移动到截图坐标 ({args.get('x')}, {args.get('y')}) → 屏幕 ({sx}, {sy})")

    if action in ("click", "double_click", "right_click", "middle_click"):
        x, y = args.get("x"), args.get("y")
        if x is None or y is None:
            return ToolResult("错误：需要 x 和 y（截图像素坐标）；建议先 screenshot 看看屏幕", is_error=True)
        if action == "click":
            sx, sy = _click(x, y, str(args.get("button") or "left"), 1)
            label = "左键单击" if (args.get("button") or "left") == "left" else f"{args.get('button')} 键单击"
        elif action == "double_click":
            sx, sy = _click(x, y, "left", 2)
            label = "左键双击"
        elif action == "right_click":
            sx, sy = _click(x, y, "right", 1)
            label = "右键单击"
        else:
            sx, sy = _click(x, y, "middle", 1)
            label = "中键单击"
        return ToolResult(f"已{label} @ 截图坐标 ({x}, {y}) → 屏幕 ({sx}, {sy})。前台窗口：{_foreground_title() or '（无）'}")

    if action == "drag":
        for k in ("x", "y", "x2", "y2"):
            if args.get(k) is None:
                return ToolResult(f"错误：drag 需要 {k} 参数", is_error=True)
        x1, y1 = _map_xy(_num(args["x"], "x"), _num(args["y"], "y"))
        x2, y2 = _map_xy(_num(args["x2"], "x2"), _num(args["y2"], "y2"))
        button = str(args.get("button") or "left")
        down, up = _BUTTON_FLAGS.get(button, _BUTTON_FLAGS["left"])
        user32.SetCursorPos(x1, y1)
        time.sleep(0.06)
        _send_mouse(down)
        time.sleep(0.06)
        steps = 24
        for i in range(1, steps + 1):
            t = i / steps
            user32.SetCursorPos(int(round(x1 + (x2 - x1) * t)), int(round(y1 + (y2 - y1) * t)))
            time.sleep(0.012)
        time.sleep(0.06)
        _send_mouse(up)
        return ToolResult(f"已拖动：截图坐标 ({args['x']},{args['y']}) → ({args['x2']},{args['y2']})")

    if action == "scroll":
        amount = int(_num(args.get("amount", 3), "amount"))
        if amount == 0:
            return ToolResult("错误：amount 不能为 0（正数向下滚，负数向上滚）", is_error=True)
        amount = max(-30, min(30, amount))
        if args.get("x") is not None and args.get("y") is not None:
            sx, sy = _map_xy(_num(args["x"], "x"), _num(args["y"], "y"))
            user32.SetCursorPos(sx, sy)
            time.sleep(0.04)
        wheel = -120 * amount
        steps = min(abs(amount), 10)
        part = int(wheel / steps)
        for _ in range(steps):
            _send_mouse(MOUSEEVENTF_WHEEL, data=part)
            time.sleep(0.03)
        return ToolResult(f"已滚动 {amount} 格（{'向下' if amount > 0 else '向上'}）")

    if action == "type":
        text = args.get("text")
        if text is None:
            return ToolResult("错误：type 需要 text 参数", is_error=True)
        text = str(text)
        if len(text) > 4000:
            return ToolResult("错误：单次键入文本过长（上限 4000 字符），请分段输入", is_error=True)
        type_text(text)
        preview = text.replace("\n", "\\n")[:60]
        return ToolResult(f"已键入 {len(text)} 个字符：{preview}{'…' if len(text) > 60 else ''}。前台窗口：{_foreground_title() or '（无）'}")

    if action == "key":
        keys = args.get("keys") or args.get("text")
        if not keys:
            return ToolResult("错误：key 需要 keys 参数，例如 \"ctrl+c\" / \"alt+tab\" / \"win+r\" / \"enter\"", is_error=True)
        combos = [c.strip() for c in str(keys).split(",") if c.strip()]
        for c in combos:
            press_combo(c)
            time.sleep(0.08)
        return ToolResult(f"已按下：{', '.join(combos)}。前台窗口：{_foreground_title() or '（无）'}")

    if action == "wait":
        secs = _num(args.get("seconds", 1), "seconds")
        secs = max(0.1, min(30.0, secs))
        time.sleep(secs)
        return ToolResult(f"已等待 {secs:g} 秒")

    if action == "list_windows":
        wins = list_windows()
        if not wins:
            return ToolResult("没有找到可见窗口")
        lines = [f"当前可见窗口 {len(wins)} 个（最多显示前 40 个）："]
        for w in wins[:40]:
            flag = " [最小化]" if w["minimized"] else ""
            lines.append(f"[{w['hwnd']}] {w['title'][:90]} — {w['proc']} (PID {w['pid']}){flag}")
        return ToolResult("\n".join(lines))

    if action == "focus_window":
        title = str(args.get("title") or "")
        w = _find_window(title)
        if not w:
            wins = list_windows()
            hint = "；".join(x["title"][:30] for x in wins[:12])
            return ToolResult(f"错误：没有找到标题包含「{title}」的窗口。现有窗口：{hint}。不要重复调用 focus_window。", is_error=True)
        verified = _focus_hwnd(w["hwnd"])
        cur_title = _foreground_title()
        cur_hwnd = user32.GetForegroundWindow()
        if verified:
            return ToolResult(f"已聚焦窗口：{w['title']}（{w['proc']}），并已验证当前前台即该窗口。")
        return ToolResult(
            f"错误：未能将「{w['title']}」切到前台（当前前台仍是「{cur_title or '（无）'}」，句柄 {cur_hwnd}）。"
            "这是最终结果：不要重复调用 focus_window 反复尝试。"
            "可以改用 minimize_window 移开遮挡窗口、launch 重新打开，或把实际情况告诉用户。",
            is_error=True,
        )

    if action == "close_window":
        title = str(args.get("title") or "")
        w = _find_window(title)
        if not w:
            return ToolResult(f"错误：没有找到标题包含「{title}」的窗口", is_error=True)
        user32.PostMessageW(w["hwnd"], WM_CLOSE, 0, 0)
        time.sleep(0.3)
        return ToolResult(f"已向窗口发送关闭请求：{w['title']}（{w['proc']}）")

    if action in ("minimize_window", "maximize_window"):
        title = str(args.get("title") or "")
        w = _find_window(title)
        if not w:
            return ToolResult(f"错误：没有找到标题包含「{title}」的窗口", is_error=True)
        user32.ShowWindow(w["hwnd"], SW_MINIMIZE if action == "minimize_window" else SW_MAXIMIZE)
        return ToolResult(f"已{'最小化' if action == 'minimize_window' else '最大化'}窗口：{w['title']}")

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

    return ToolResult(f"错误：未知的 action「{action}」。可用动作：{', '.join(ACTION_LABELS)}", is_error=True)