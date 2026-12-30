"""系统信息工具（Windows / macOS / Linux）。"""
from __future__ import annotations

import ctypes
import datetime
import getpass
import os
import platform
import shutil
import subprocess
import sys

from .. import safety
from . import ToolContext, ToolResult

if os.name == "nt":
    import ctypes.wintypes as wt

    class _MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD),
            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]
else:
    _MEMORYSTATUSEX = None  # type: ignore[assignment]


def _gb(n: float) -> str:
    return f"{n / (1024 ** 3):.1f} GB"


def _mac_screen_size() -> str:
    try:
        r = subprocess.run(
            ["osascript", "-e", 'tell application "Finder" to get bounds of window of desktop'],
            capture_output=True, timeout=3, text=True,
        )
        parts = [int(x.strip()) for x in (r.stdout or "").split(",")]
        if r.returncode == 0 and len(parts) == 4:
            w, h = parts[2] - parts[0], parts[3] - parts[1]
            if w > 0 and h > 0:
                return f"{w}×{h}（逻辑分辨率）"
    except Exception:
        pass
    return ""


def _mac_memory() -> str:
    try:
        r = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, timeout=3, text=True)
        total = int((r.stdout or "").strip())
        if r.returncode == 0 and total > 0:
            return f"内存：总计 {_gb(total)}"
    except Exception:
        pass
    return ""


def _linux_screen_size() -> str:
    import re as _re
    try:
        r = subprocess.run(["xrandr", "--current"], capture_output=True, timeout=3, text=True)
        if r.returncode == 0:
            m = _re.search(r"\b(\d{3,5})x(\d{3,5})\+\d+\+\d+\b", r.stdout or "")
            if m:
                return f"{m.group(1)}×{m.group(2)}（X11 当前分辨率）"
    except Exception:
        pass
    return ""


def _linux_memory() -> str:
    try:
        for line in open("/proc/meminfo", encoding="utf-8").read().splitlines():
            if line.startswith("MemTotal:"):
                kb = int(line.split()[1])
                return f"内存：总计 {_gb(kb * 1024)}"
    except Exception:
        pass
    return ""


def collect_system_info(ctx: ToolContext | None = None) -> str:
    lines: list[str] = []
    now = datetime.datetime.now().astimezone()
    lines.append(f"当前时间：{now.strftime('%Y-%m-%d %H:%M:%S %A')}（UTC{now.strftime('%z')}）")
    lines.append(f"操作系统：{platform.platform()}")
    if os.name == "nt":
        try:
            ver = sys.getwindowsversion()
            lines.append(f"Windows 版本：{ver.major}.{ver.minor}.{ver.build}")
        except Exception:
            pass
    elif sys.platform == "darwin":
        try:
            mac_ver = platform.mac_ver()[0]
            if mac_ver:
                lines.append(f"macOS 版本：{mac_ver}")
        except Exception:
            pass
    lines.append(f"当前用户：{getpass.getuser()}（管理员权限：{'是' if safety.is_admin() else '否，标准用户'}）")
    lines.append(f"CPU：{os.cpu_count()} 个逻辑核心 · {platform.processor() or platform.machine() or '未知型号'}")

    if os.name == "nt" and _MEMORYSTATUSEX is not None:
        try:
            ms = _MEMORYSTATUSEX()
            ms.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                lines.append(f"内存：总计 {_gb(ms.ullTotalPhys)}，可用 {_gb(ms.ullAvailPhys)}")
        except Exception:
            pass
    elif sys.platform == "darwin":
        mem = _mac_memory()
        if mem:
            lines.append(mem)
    else:
        mem = _linux_memory()
        if mem:
            lines.append(mem)

    disks: list[str] = []
    if os.name == "nt":
        for d in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            root = f"{d}:\\"
            if os.path.exists(root):
                try:
                    u = shutil.disk_usage(root)
                    disks.append(f"{d}: 总 {_gb(u.total)} / 可用 {_gb(u.free)}")
                except Exception:
                    pass
    else:
        try:
            u = shutil.disk_usage("/")
            disks.append(f"/ 总 {_gb(u.total)} / 可用 {_gb(u.free)}")
        except Exception:
            pass
    if disks:
        lines.append("磁盘：" + "；".join(disks))

    if os.name == "nt":
        try:
            u = ctypes.windll.user32
            if ctx is not None:
                from .computer_tool import ensure_dpi_aware
                ensure_dpi_aware()
            lines.append(
                f"屏幕：{u.GetSystemMetrics(0)}×{u.GetSystemMetrics(1)}（物理像素），"
                f"虚拟屏 {u.GetSystemMetrics(78)}×{u.GetSystemMetrics(79)}，缩放 {round(u.GetDpiForSystem() / 96 * 100)}%"
            )
        except Exception:
            pass
    elif sys.platform == "darwin":
        scr = _mac_screen_size()
        if scr:
            lines.append(f"屏幕：{scr}")
    else:
        scr = _linux_screen_size()
        if scr:
            lines.append(f"屏幕：{scr}")

    try:
        if os.name == "nt":
            from .computer_tool import _foreground_title
            fg = _foreground_title()
        else:
            from . import computer_impl
            fg = computer_impl.foreground_title()
        if fg:
            lines.append(f"前台窗口：{fg}")
    except Exception:
        pass

    lines.append(f"Python：{sys.version.split()[0]}")
    if ctx is not None:
        lines.append(f"工作目录：{ctx.workspace}")
        lines.append(f"AI Assistant 数据目录：{ctx.data_dir}")
    return "\n".join(lines)


def system_info(args: dict, ctx: ToolContext) -> ToolResult:
    return ToolResult(collect_system_info(ctx))