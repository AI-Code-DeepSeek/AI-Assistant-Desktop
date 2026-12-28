"""系统信息工具。"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import datetime
import getpass
import os
import platform
import shutil
import sys

from .. import safety
from . import ToolContext, ToolResult


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def _gb(n: float) -> str:
    return f"{n / (1024 ** 3):.1f} GB"


def collect_system_info(ctx: ToolContext | None = None) -> str:
    lines: list[str] = []
    now = datetime.datetime.now().astimezone()
    lines.append(f"当前时间：{now.strftime('%Y-%m-%d %H:%M:%S %A')}（UTC{now.strftime('%z')}）")
    lines.append(f"操作系统：{platform.platform()}")
    try:
        ver = sys.getwindowsversion()
        lines.append(f"Windows 版本：{ver.major}.{ver.minor}.{ver.build}")
    except Exception:
        pass
    lines.append(f"当前用户：{getpass.getuser()}（管理员权限：{'是' if safety.is_admin() else '否，标准用户'}）")
    lines.append(f"CPU：{os.cpu_count()} 个逻辑核心 · {platform.processor() or '未知型号'}")

    try:
        ms = _MEMORYSTATUSEX()
        ms.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            lines.append(f"内存：总计 {_gb(ms.ullTotalPhys)}，可用 {_gb(ms.ullAvailPhys)}")
    except Exception:
        pass

    disks: list[str] = []
    for d in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        root = f"{d}:\\"
        if os.path.exists(root):
            try:
                u = shutil.disk_usage(root)
                disks.append(f"{d}: 总 {_gb(u.total)} / 可用 {_gb(u.free)}")
            except Exception:
                pass
    if disks:
        lines.append("磁盘：" + "；".join(disks))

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

    try:
        from .computer_tool import _foreground_title
        lines.append(f"前台窗口：{_foreground_title() or '（无）'}")
    except Exception:
        pass

    lines.append(f"Python：{sys.version.split()[0]}")
    if ctx is not None:
        lines.append(f"工作目录：{ctx.workspace}")
        lines.append(f"AI Assistant 数据目录：{ctx.data_dir}")
    return "\n".join(lines)


def system_info(args: dict, ctx: ToolContext) -> ToolResult:
    return ToolResult(collect_system_info(ctx))