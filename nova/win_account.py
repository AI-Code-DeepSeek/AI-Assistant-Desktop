"""读取当前 Windows 登录账号，生成稳定的 AI Assistant 本地账号标识。

AI Assistant 的账号以 Windows 用户 SID 为唯一绑定依据（不依赖可改名的用户名）；
macOS/Linux 或测试环境通过环境变量 NOVA_WIN_USER / NOVA_WIN_SID 模拟。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import getpass
import hashlib
import os
import re
import subprocess
from functools import lru_cache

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
    """返回 {user, domain, sid, account_id, passwordless, detected}。

    account_id 是 SID 的单向摘要（win-<16 hex>），Windows 用户名改名后账号目录不变。
    passwordless=True 表示检测到当前 Windows 账号没有登录密码。
    """
    user = (os.environ.get("NOVA_WIN_USER") or "").strip()
    domain = (os.environ.get("NOVA_WIN_DOMAIN") or "").strip()
    sid = (os.environ.get("NOVA_WIN_SID") or "").strip()
    if not user or not sid:
        u, d = _windows_names()
        user = user or u
        domain = domain or d
        sid = sid or _windows_sid()
    if not sid:
        sid = f"local:{user}"
    flag = _clean_env_flag("NOVA_WIN_HAS_PASSWORD")
    if flag is not None:
        passwordless = not flag
    else:
        passwordless = _blank_password_logon_succeeds(user, domain) if os.name == "nt" else False
    account_id = "win-" + hashlib.sha256(sid.encode("utf-8")).hexdigest()[:16]
    return {
        "user": user,
        "domain": domain,
        "sid": sid,
        "account_id": account_id,
        "passwordless": bool(passwordless),
    }