"""网络工具：统一的 SSL 上下文与系统代理读取（Windows 注册表 / macOS scutil）。"""
from __future__ import annotations

import os
import re
import ssl
import subprocess
import sys
import urllib.request

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 AIAssistant/1.0"
)


def make_ssl_context(insecure: bool = False) -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if insecure:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    else:
        # Python 3.13+ 默认启用 VERIFY_X509_STRICT；部分常见根证书 / 本地代理证书
        # 缺少 Authority Key Identifier 扩展会被误杀。这里只关掉严格模式，
        # 证书链签名、有效期、域名匹配仍然照常校验。
        ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return ctx


def _macos_system_proxy() -> dict[str, str] | None:
    try:
        r = subprocess.run(["scutil", "--proxy"], capture_output=True, timeout=3, text=True)
        if r.returncode != 0:
            return None
        cfg: dict[str, str] = {}
        for line in (r.stdout or "").splitlines():
            m = re.match(r"\s*([A-Za-z0-9]+)\s*:\s*(\S+)\s*$", line)
            if m:
                cfg[m.group(1)] = m.group(2).strip('"')
        proxies: dict[str, str] = {}
        for proto in ("HTTP", "HTTPS"):
            if cfg.get(f"{proto}Enable") == "1" and cfg.get(f"{proto}Proxy"):
                host = cfg[f"{proto}Proxy"]
                port = cfg.get(f"{proto}Port") or "80"
                proxies[proto.lower()] = f"http://{host}:{port}"
        return proxies or None
    except Exception:
        return None


def read_system_proxy() -> dict[str, str] | None:
    """读取当前用户系统代理设置（Windows 注册表 / macOS scutil；环境变量代理由 urllib 自动处理）。"""
    if sys.platform == "darwin":
        return _macos_system_proxy()
    if os.name != "nt":
        return None
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
        )
        try:
            enabled = winreg.QueryValueEx(key, "ProxyEnable")[0]
            if not enabled:
                return None
            server = str(winreg.QueryValueEx(key, "ProxyServer")[0] or "").strip()
        finally:
            winreg.CloseKey(key)
        if not server:
            return None
        proxies: dict[str, str] = {}
        if "=" in server:
            for part in server.split(";"):
                if "=" not in part:
                    continue
                proto, addr = part.split("=", 1)
                proto, addr = proto.strip().lower(), addr.strip()
                if proto in ("http", "https") and addr and not addr.startswith("socks"):
                    proxies[proto] = "http://" + addr if "://" not in addr else addr
        else:
            if server.startswith("socks"):
                return None  # urllib 不支持 SOCKS，交给系统 TUN 模式
            addr = "http://" + server if "://" not in server else server
            proxies = {"http": addr, "https": addr}
        return proxies or None
    except Exception:
        return None


def build_opener(url: str, settings: dict | None = None) -> urllib.request.OpenerDirector:
    settings = settings or {}
    ctx = make_ssl_context(bool(settings.get("insecure_tls", False)))
    host = ""
    try:
        from urllib.parse import urlparse
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        pass
    proxies: dict[str, str] = {}
    if host not in ("127.0.0.1", "localhost", "::1") and settings.get("use_system_proxy", True):
        p = read_system_proxy()
        if p:
            proxies = p
    if proxies:
        ph = urllib.request.ProxyHandler(proxies)
    elif settings.get("use_system_proxy", True):
        ph = urllib.request.ProxyHandler()  # 环境变量里的代理
    else:
        ph = urllib.request.ProxyHandler({})
    return urllib.request.build_opener(ph, urllib.request.HTTPSHandler(context=ctx))