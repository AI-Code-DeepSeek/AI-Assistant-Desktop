"""网络工具：统一的 SSL 上下文（兼容本机 TLS 代理证书）与 Windows 系统代理读取。"""
from __future__ import annotations

import ssl
import urllib.request

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 NovaAgent/1.0"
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


def read_system_proxy() -> dict[str, str] | None:
    """读取当前用户 IE/系统代理设置（Clash、V2Ray 等“系统代理”模式）。"""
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