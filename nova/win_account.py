"""读取当前系统登录账号，生成稳定的 AI Assistant 本地账号标识。

- Windows：以用户 SID 为唯一绑定依据（不依赖可改名的用户名）。
- macOS：以本机 uid + 用户 GeneratedUID 为绑定依据；无法非交互确认系统账号是否设密，
  因此保守地按“无系统密码”策略处理：每次启动都要求输入 AI Assistant 密码。
- Linux：以 uid + /etc/machine-id（回退主机名）为绑定依据；用 `passwd -S` 判断当前账号
  是否设置了可用密码（状态 P 才视为有密码），无法确认时保守按“无系统密码”处理。
- 测试或其它平台：可通过环境变量 NOVA_WIN_USER / NOVA_WIN_SID / NOVA_WIN_HAS_PASSWORD 模拟。
"""
from __future__ import annotations

import ctypes
import getpass
import hashlib
import os
import re
import socket
import subprocess
import sys
from functools import lru_cache

if os.name == "nt":
    import ctypes.wintypes as wt
else:  # pragma: no cover - 非 Windows 不加载 Win32 类型
    wt = None  # type: ignore[assignment]

_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _clean_env_flag(name: str) -> bool | None:
    v = os.environ.get(name)
    if v is None or v == "":
        return None
    return v.strip().lower() in ("1", "true", "yes", "on")


def _run_quiet(args: list[str]) -> str:
    try:
        r = subprocess.run(
            args,
            capture_output=True,
            timeout=5,
            creationflags=_CREATE_NO_WINDOW,
        )
        if r.returncode != 0:
            return ""
        raw = r.stdout or b""
        if os.name == "nt":
            for enc in ("mbcs", "utf-8", "gbk"):
                try:
                    return raw.decode(enc)
                except Exception:
                    continue
            return raw.decode("utf-8", "ignore")
        return raw.decode("utf-8", "ignore")
    except Exception:
        return ""


def _windows_names() -> tuple[str, str]:
    user = ""
    domain = ""
    out = _run_quiet(["whoami"]).strip() if os.name == "nt" else ""
    if "\\" in out:
        d, u = out.split("\\", 1)
        domain = d.strip()
        user = u.strip()
    if not user:
        user = getpass.getuser()
    if not domain:
        domain = os.environ.get("USERDOMAIN") or os.environ.get("COMPUTERNAME") or "LOCAL"
    return user, domain


def _windows_sid() -> str:
    out = _run_quiet(["whoami", "/user", "/fo", "csv", "/nh"]) if os.name == "nt" else ""
    m = re.search(r"S-\d-\d+(?:-\d+)+", out)
    return m.group(0) if m else ""


def _macos_names() -> tuple[str, str]:
    user = getpass.getuser()
    domain = socket.gethostname() or "Mac"
    return user, domain


def _macos_sid(user: str) -> str:
    """macOS 本地账号的稳定标识：mac:<uid>:<GeneratedUID 或 IOPlatformUUID>。"""
    uid = os.getuid() if hasattr(os, "getuid") else 0
    guid = ""
    if sys.platform == "darwin":
        try:
            out = _run_quiet(["dscl", ".", "-read", f"/Users/{user}", "GeneratedUID"])
            m = re.search(r"GeneratedUID:\s*([0-9A-Fa-f-]{8,})", out)
            if m:
                guid = m.group(1).upper()
        except Exception:
            guid = ""
        if not guid:
            try:
                out = _run_quiet(["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"])
                m = re.search(r'"IOPlatformUUID"\s*=\s*"([^"]+)"', out)
                if m:
                    guid = m.group(1).upper()
            except Exception:
                guid = ""
    return f"mac:{uid}:{guid or user}"


def _linux_names() -> tuple[str, str]:
    user = getpass.getuser()
    host = socket.gethostname() or "Linux"
    return user, host


def _linux_machine_id() -> str:
    for cand in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            with open(cand, encoding="utf-8") as f:
                value = f.read().strip().lower()
            if value:
                return value
        except Exception:
            continue
    return ""


def _linux_sid(user: str) -> str:
    """Linux 本地账号稳定标识：linux:<uid>:<machine-id 或 主机名:用户名>。"""
    uid = os.getuid() if hasattr(os, "getuid") else 0
    machine_id = _linux_machine_id()
    if machine_id:
        return f"linux:{uid}:{machine_id}"
    host = socket.gethostname() or "linux"
    return f"linux:{uid}:{host}:{user}"


def _linux_passwordless() -> bool:
    """用 `passwd -S` 探测当前账号是否有可用密码；状态 P 视为有密码，其余或失败按无密码保守处理。"""
    try:
        r = subprocess.run(
            ["passwd", "-S"],
            capture_output=True,
            timeout=5,
            creationflags=_CREATE_NO_WINDOW,
        )
        if r.returncode == 0:
            out = (r.stdout or b"").decode("utf-8", "ignore").strip()
            parts = out.split()
            if len(parts) >= 2:
                return parts[1].strip().upper() != "P"
    except Exception:
        pass
    return True


if os.name == "nt":
    class _USER_INFO_1(ctypes.Structure):
        _fields_ = [
            ("usri1_name", wt.LPWSTR),
            ("usri1_password", wt.LPWSTR),
            ("usri1_password_age", wt.DWORD),
            ("usri1_priv", wt.DWORD),
            ("usri1_home_dir", wt.LPWSTR),
            ("usri1_comment", wt.LPWSTR),
            ("usri1_flags", wt.DWORD),
            ("usri1_script_path", wt.LPWSTR),
        ]

    _UF_PASSWD_NOTREQD = 0x0020


def _blank_password_logon_succeeds(user: str, domain: str) -> bool:
    """判断当前 Windows 账号是否真的没有密码。

    先读本地账号 flags：UF_PASSWD_NOTREQD 未置位（或不是本地账号）直接认为有密码，
    不做任何登录尝试，避免每次启动都产生一次失败的登录审计；只有确实可能为空密码时
    才用空密码做一次本机交互式 LogonUser 校验。
    """
    if os.name != "nt":
        return False
    try:
        netapi32 = ctypes.WinDLL("netapi32", use_last_error=True)
        netapi32.NetUserGetInfo.argtypes = [wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.POINTER(ctypes.c_void_p)]
        netapi32.NetUserGetInfo.restype = wt.DWORD
        netapi32.NetApiBufferFree.argtypes = [ctypes.c_void_p]
        netapi32.NetApiBufferFree.restype = wt.DWORD
        buf = ctypes.c_void_p()
        rc = netapi32.NetUserGetInfo(None, user, 1, ctypes.byref(buf))
        if rc != 0 or not buf.value:
            return False
        try:
            info = ctypes.cast(buf, ctypes.POINTER(_USER_INFO_1)).contents
            flags = int(info.usri1_flags)
        finally:
            netapi32.NetApiBufferFree(buf)
        if not (flags & _UF_PASSWD_NOTREQD):
            return False
        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        advapi32.LogonUserW.argtypes = [
            wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.POINTER(wt.HANDLE),
        ]
        advapi32.LogonUserW.restype = wt.BOOL
        kernel32.CloseHandle.argtypes = [wt.HANDLE]
        kernel32.CloseHandle.restype = wt.BOOL
        h = wt.HANDLE()
        ok = advapi32.LogonUserW(user, domain or None, "", 2, 0, ctypes.byref(h))
        if ok:
            try:
                kernel32.CloseHandle(h)
            except Exception:
                pass
            return True
        return False
    except Exception:
        return False


@lru_cache(maxsize=8)
def windows_identity() -> dict:
    """返回 {user, domain, sid, account_id, passwordless, platform}。

    account_id 是 sid 的单向摘要（沿用旧前缀 win-<16 hex>，跨平台保持数据目录兼容），
    系统用户名改名后账号目录不变。passwordless=True 表示当前系统账号没有可用密码保护，
    此时 AI Assistant 不记住登录状态，每次启动都要输入 AI Assistant 密码。
    """
    user = (os.environ.get("NOVA_WIN_USER") or "").strip()
    domain = (os.environ.get("NOVA_WIN_DOMAIN") or "").strip()
    sid = (os.environ.get("NOVA_WIN_SID") or "").strip()
    if not user or not sid:
        if os.name == "nt":
            u, d = _windows_names()
            s = _windows_sid()
        elif sys.platform == "darwin":
            u, d = _macos_names()
            s = _macos_sid(u)
        else:
            u, d = _linux_names()
            s = _linux_sid(u)
        user = user or u
        domain = domain or d
        sid = sid or s
    if not sid:
        sid = f"local:{user}"
    flag = _clean_env_flag("NOVA_WIN_HAS_PASSWORD")
    if flag is not None:
        passwordless = not flag
    elif os.name == "nt":
        passwordless = _blank_password_logon_succeeds(user, domain)
    elif sys.platform == "darwin":
        # 无法无交互确认 macOS 账号是否设有登录密码，保守按无密码策略处理。
        passwordless = True
    else:
        # Linux 优先用 passwd -S 判断；探测失败时保守按无密码处理。
        passwordless = _linux_passwordless()
    account_id = "win-" + hashlib.sha256(sid.encode("utf-8")).hexdigest()[:16]
    platform_name = "windows" if os.name == "nt" else ("macos" if sys.platform == "darwin" else "linux")
    return {
        "user": user,
        "domain": domain,
        "sid": sid,
        "account_id": account_id,
        "passwordless": bool(passwordless),
        "platform": platform_name,
    }