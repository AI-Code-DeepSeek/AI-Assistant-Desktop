"""GitHub Star 支持：OAuth Device Flow（设备流）授权与一键 Star。

安全说明：
- 只使用 OAuth App 的公开 Client ID；设备流不需要也不包含 Client Secret。
- 用户访问令牌与刷新令牌使用 DPAPI（Windows）或本机 AES-GCM（其他平台）加密后保存，
  永远不返回给前端；前端只拿到授权状态与 GitHub 登录名。
- 首次点 Star 时发起设备流授权；授权完成后自动继续 Star，此后点 Star 直接调用 API。
- 如果 OAuth App 启用了会过期的用户令牌，自动用加密保存的 refresh_token 续期。
"""
from __future__ import annotations

import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from . import paths
from .netutil import build_opener
from .store import _atomic_write_json, dpapi_decrypt, dpapi_encrypt

# 公开的 OAuth App Client ID（不是密钥）。应用名：AI Assistant Desktop。
GITHUB_CLIENT_ID = "Ov23ligJAAsCMwj5nQI9"
GITHUB_SCOPE = "public_repo"
REPO_OWNER = "AI-Code-DeepSeek"
REPO_NAME = "AI-Assistant-Desktop"
REPO_FULL = f"{REPO_OWNER}/{REPO_NAME}"

DEVICE_CODE_URL = "https://github.com/login/device/code"
ACCESS_TOKEN_URL = "https://github.com/login/oauth/access_token"
API_BASE = "https://api.github.com"
USER_AGENT = "AI-Assistant-Desktop"

_LOCK = threading.Lock()
_TOKEN_LOCK = threading.Lock()
_PENDING: dict[str, dict[str, Any]] = {}


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return default


def _auth_path() -> Path:
    return paths.DATA_DIR / "github_auth.json"


def _decrypt_opt(value: Any) -> str:
    enc = str(value or "")
    if not enc:
        return ""
    try:
        return dpapi_decrypt(enc) or ""
    except Exception:
        return ""


def _load_auth() -> dict[str, Any]:
    p = _auth_path()
    if not p.exists():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(raw, dict):
        return {}
    token = _decrypt_opt(raw.get("token_enc"))
    if not token:
        return {}
    return {
        "token": token,
        "refresh_token": _decrypt_opt(raw.get("refresh_enc")),
        "login": str(raw.get("login") or ""),
        "scope": str(raw.get("scope") or ""),
        "authorized_at": raw.get("authorized_at") or 0,
        "starred_at": raw.get("starred_at") or 0,
        "access_expires_at": float(raw.get("access_expires_at") or 0),
        "refresh_expires_at": float(raw.get("refresh_expires_at") or 0),
    }


def _write_auth(
    token: str,
    refresh_token: str,
    login: str,
    scope: str,
    *,
    expires_in: int = 0,
    refresh_expires_in: int = 0,
    authorized_at: float | None = None,
    starred_at: float = 0,
) -> None:
    now = time.time()
    payload = {
        "token_enc": dpapi_encrypt(token),
        # 只有启用过期令牌的 OAuth App 才会返回 refresh_token；没有时留空。
        "refresh_enc": dpapi_encrypt(refresh_token) if refresh_token else "",
        "login": login,
        "scope": scope,
        "authorized_at": authorized_at or now,
        "starred_at": starred_at,
        "access_expires_at": (now + expires_in) if expires_in > 0 else 0,
        "refresh_expires_at": (now + refresh_expires_in) if refresh_expires_in > 0 else 0,
    }
    paths.DATA_DIR.mkdir(parents=True, exist_ok=True)
    _atomic_write_json(_auth_path(), payload)


def _save_auth(
    token: str,
    refresh_token: str,
    login: str,
    scope: str,
    expires_in: int = 0,
    refresh_expires_in: int = 0,
) -> None:
    _write_auth(
        token,
        refresh_token,
        login,
        scope,
        expires_in=expires_in,
        refresh_expires_in=refresh_expires_in,
    )


def _mark_starred() -> None:
    p = _auth_path()
    try:
        raw = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except Exception:
        raw = {}
    if not isinstance(raw, dict) or not raw.get("token_enc"):
        return
    raw["starred_at"] = time.time()
    try:
        _atomic_write_json(p, raw)
    except Exception:
        pass


def _clear_auth() -> None:
    try:
        _auth_path().unlink(missing_ok=True)
    except Exception:
        pass


def _request_json(
    url: str,
    *,
    method: str = "GET",
    form: dict[str, str] | None = None,
    token: str = "",
    settings: dict | None = None,
    timeout: float = 20.0,
) -> tuple[int, dict[str, Any]]:
    headers = {
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    data: bytes | None = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif method in ("PUT", "POST", "PATCH"):
        data = b""
    if token:
        headers["Authorization"] = f"Bearer {token}"
        headers["X-GitHub-Api-Version"] = "2022-11-28"
    if method == "PUT" and data is not None:
        headers["Content-Length"] = "0"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    opener = build_opener(url, settings or {})
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            status = getattr(resp, "status", 200)
    except urllib.error.HTTPError as e:
        try:
            raw = e.read().decode("utf-8", "replace")
        except Exception:
            raw = ""
        status = e.code
    try:
        obj = json.loads(raw) if raw.strip() else {}
    except Exception:
        obj = {"raw": raw[:400]}
    if not isinstance(obj, dict):
        obj = {"raw": str(obj)[:400]}
    return status, obj


def _friendly_flow_error(code: str) -> str:
    return {
        "access_denied": "你取消了 GitHub 授权。",
        "expired_token": "GitHub 授权码已过期，请重新获取。",
        "device_flow_disabled": "GitHub 应用未开启设备流，请联系开发者检查 OAuth App 设置。",
        "unsupported_grant_type": "GitHub 设备流请求格式不受支持。",
        "incorrect_client_credentials": "GitHub OAuth App 的 Client ID 无效。",
        "incorrect_device_code": "GitHub 授权码无效，请重新获取。",
        "error": "GitHub 授权失败，请稍后重试。",
    }.get(code, "GitHub 授权失败，请稍后重试。")


def _fetch_login(token: str, settings: dict | None) -> str:
    try:
        status, data = _request_json(
            f"{API_BASE}/user", token=token, settings=settings, timeout=8.0
        )
        if status == 200 and isinstance(data.get("login"), str):
            return data["login"]
    except Exception:
        pass
    return ""


def _refresh_auth(settings: dict | None = None) -> tuple[str, str]:
    """使用 refresh_token 续期访问令牌。

    返回 (state, message)：
    - refreshed: 已更新本地令牌；
    - needs_auth: 刷新令牌失效/被撤销，需要重新授权；
    - error: 网络或 GitHub 临时错误，本地授权仍保留。
    """
    with _TOKEN_LOCK:
        auth = _load_auth()
        refresh_token = auth.get("refresh_token") or ""
        if not auth.get("token") or not refresh_token:
            return "needs_auth", "GitHub 授权已失效，请重新授权。"
        refresh_exp = float(auth.get("refresh_expires_at") or 0)
        if refresh_exp and time.time() >= refresh_exp:
            _clear_auth()
            return "needs_auth", "GitHub 授权已过期，请重新授权。"
        try:
            status, data = _request_json(
                ACCESS_TOKEN_URL,
                method="POST",
                form={
                    "client_id": GITHUB_CLIENT_ID,
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                },
                settings=settings,
                timeout=20.0,
            )
        except Exception as e:
            return "error", f"无法连接 GitHub 刷新授权：{e}"
        token = str(data.get("access_token") or "")
        if token:
            new_refresh = str(data.get("refresh_token") or refresh_token)
            login = auth.get("login") or _fetch_login(token, settings)
            _write_auth(
                token,
                new_refresh,
                login,
                str(data.get("scope") or auth.get("scope") or GITHUB_SCOPE),
                expires_in=_as_int(data.get("expires_in")),
                refresh_expires_in=_as_int(data.get("refresh_token_expires_in")),
                authorized_at=float(auth.get("authorized_at") or 0) or None,
                starred_at=float(auth.get("starred_at") or 0),
            )
            return "refreshed", ""
        err = str(data.get("error") or "")
        if err in ("bad_refresh_token", "invalid_grant", "invalid_token"):
            _clear_auth()
            return "needs_auth", "GitHub 授权已失效，请重新授权。"
        if status == 400 and not err:
            _clear_auth()
            return "needs_auth", "GitHub 授权已失效，请重新授权。"
        return "error", "刷新 GitHub 授权失败，请检查网络后重试。"


def _authed_request(
    method: str,
    url: str,
    settings: dict | None = None,
    timeout: float = 12.0,
) -> tuple[int, dict[str, Any], dict[str, Any], str]:
    """带令牌调用 GitHub API；遇到过期时自动刷新并重试一次。

    返回 (status, data, auth, error)。其中 error 仅用于令牌刷新类错误。
    """
    auth = _load_auth()
    if not auth.get("token"):
        return 401, {}, {}, "尚未授权 GitHub"
    now = time.time()
    access_exp = float(auth.get("access_expires_at") or 0)
    if auth.get("refresh_token") and access_exp and now >= access_exp - 60:
        state, msg = _refresh_auth(settings)
        if state == "refreshed":
            auth = _load_auth()
        elif state == "needs_auth":
            return 401, {}, {}, msg
        elif access_exp and now >= access_exp:
            return 503, {"message": msg}, auth, msg

    try:
        code, data = _request_json(url, method=method, token=auth["token"], settings=settings, timeout=timeout)
    except Exception:
        raise
    if code == 401 and auth.get("refresh_token"):
        state, msg = _refresh_auth(settings)
        if state == "refreshed":
            auth = _load_auth()
            code, data = _request_json(url, method=method, token=auth["token"], settings=settings, timeout=timeout)
        elif state == "needs_auth":
            return 401, {}, {}, msg
        else:
            return 503, {"message": msg}, auth, msg
    return code, data, auth, ""


def _cleanup_pending(now: float | None = None) -> None:
    now = time.time() if now is None else now
    for fid in [k for k, v in _PENDING.items() if now > float(v.get("expires_at") or 0)]:
        _PENDING.pop(fid, None)


def start_device_flow(settings: dict | None = None) -> dict[str, Any]:
    """请求 GitHub 设备码，返回给前端的授权码与有效期（不暴露 device_code）。"""
    status, data = _request_json(
        DEVICE_CODE_URL,
        method="POST",
        form={"client_id": GITHUB_CLIENT_ID, "scope": GITHUB_SCOPE},
        settings=settings,
        timeout=20.0,
    )
    if status >= 400 or not data.get("device_code"):
        err = str(data.get("error") or f"HTTP {status}")
        return {"ok": False, "error": _friendly_flow_error(err)}
    now = time.time()
    interval = max(5, _as_int(data.get("interval"), 5))
    expires_in = max(60, _as_int(data.get("expires_in"), 900))
    flow_id = secrets.token_urlsafe(22)
    verification_uri = str(data.get("verification_uri") or "https://github.com/login/device")
    with _LOCK:
        _cleanup_pending(now)
        _PENDING[flow_id] = {
            "device_code": str(data["device_code"]),
            "user_code": str(data.get("user_code") or ""),
            "verification_uri": verification_uri,
            "expires_at": now + expires_in,
            "expires_in": expires_in,
            "interval": interval,
            "next_poll": now + interval,
            "created_at": now,
        }
    return {
        "ok": True,
        "flow_id": flow_id,
        "user_code": str(data.get("user_code") or ""),
        "verification_uri": verification_uri,
        "expires_in": expires_in,
        "interval": interval,
    }


def poll_device_flow(flow_id: str, settings: dict | None = None) -> dict[str, Any]:
    """轮询一次设备流状态；遵守 GitHub 要求的最小轮询间隔。"""
    if not flow_id:
        return {"ok": False, "status": "error", "error": "缺少授权会话"}
    now = time.time()
    with _LOCK:
        _cleanup_pending(now)
        flow = _PENDING.get(flow_id)
        if flow is None:
            return {"ok": False, "status": "expired", "error": "授权已取消或过期，请重新获取授权码。"}
        if now > float(flow.get("expires_at") or 0):
            _PENDING.pop(flow_id, None)
            return {"ok": False, "status": "expired", "error": "GitHub 授权码已过期，请重新获取。"}
        if now < float(flow.get("next_poll") or 0):
            return {
                "ok": True,
                "status": "pending",
                "retry_after": max(1, int(round(float(flow["next_poll"]) - now))),
            }
        device_code = flow["device_code"]
        interval = int(flow.get("interval") or 5)
        flow["next_poll"] = now + interval

    status, data = _request_json(
        ACCESS_TOKEN_URL,
        method="POST",
        form={
            "client_id": GITHUB_CLIENT_ID,
            "device_code": device_code,
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        },
        settings=settings,
        timeout=20.0,
    )
    err = str(data.get("error") or "")
    if err == "authorization_pending":
        return {"ok": True, "status": "pending", "retry_after": interval}
    if err == "slow_down":
        with _LOCK:
            flow = _PENDING.get(flow_id)
            if flow:
                flow["interval"] = int(flow.get("interval") or 5) + 5
                flow["next_poll"] = time.time() + int(flow["interval"])
                interval = int(flow["interval"])
        return {"ok": True, "status": "pending", "retry_after": interval}

    token = str(data.get("access_token") or "")
    if token:
        login = _fetch_login(token, settings)
        _save_auth(
            token,
            str(data.get("refresh_token") or ""),
            login,
            str(data.get("scope") or GITHUB_SCOPE),
            expires_in=_as_int(data.get("expires_in")),
            refresh_expires_in=_as_int(data.get("refresh_token_expires_in")),
        )
        with _LOCK:
            _PENDING.pop(flow_id, None)
        return {"ok": True, "status": "authorized", "login": login}

    code = err or ("http_error" if status >= 400 else "error")
    with _LOCK:
        _PENDING.pop(flow_id, None)
    if code == "access_denied":
        return {"ok": False, "status": "denied", "error": _friendly_flow_error(code)}
    if code == "expired_token":
        return {"ok": False, "status": "expired", "error": _friendly_flow_error(code)}
    return {"ok": False, "status": "error", "error": _friendly_flow_error(code)}


def cancel_device_flow(flow_id: str) -> None:
    if not flow_id:
        return
    with _LOCK:
        _PENDING.pop(flow_id, None)


def _status_payload(auth: dict[str, Any], *, authorized: bool, starred: bool = False, error: str = "") -> dict[str, Any]:
    return {
        "ok": True,
        "configured": bool(GITHUB_CLIENT_ID),
        "repo": REPO_FULL,
        "authorized": authorized,
        "login": auth.get("login") or "",
        "starred": bool(starred),
        "error": error,
    }


def status(settings: dict | None = None) -> dict[str, Any]:
    """返回本地授权与仓库 Star 状态；令牌失效时清除本地授权。"""
    auth = _load_auth()
    if not auth.get("token"):
        return _status_payload(auth, authorized=False)
    cached_starred = bool(auth.get("starred_at"))
    try:
        code, _data, auth, auth_err = _authed_request(
            "GET",
            f"{API_BASE}/user/starred/{REPO_OWNER}/{REPO_NAME}",
            settings=settings,
            timeout=8.0,
        )
        if code == 204:
            _mark_starred()
            return _status_payload(auth, authorized=True, starred=True)
        if code == 404:
            return _status_payload(auth, authorized=True, starred=False)
        if code == 401 or not auth:
            _clear_auth()
            return _status_payload({}, authorized=False, error=auth_err or "GitHub 授权已失效，请重新授权。")
        # 403/5xx 等：保留授权状态与缓存，不因为一次网络失败强制重登。
        return _status_payload(auth, authorized=True, starred=cached_starred, error=auth_err)
    except Exception:
        return _status_payload(auth, authorized=True, starred=cached_starred)


def star_repo(settings: dict | None = None) -> dict[str, Any]:
    """用本地保存的 GitHub 令牌为仓库点 Star。幂等：已 Star 时 GitHub 返回 304。"""
    auth = _load_auth()
    if not auth.get("token"):
        return {"ok": False, "needs_auth": True, "error": "尚未授权 GitHub"}
    try:
        code, data, auth, auth_err = _authed_request(
            "PUT",
            f"{API_BASE}/user/starred/{REPO_OWNER}/{REPO_NAME}",
            settings=settings,
            timeout=20.0,
        )
    except Exception as e:
        return {"ok": False, "error": f"无法连接 GitHub：{e}"}
    if code in (204, 304):
        _mark_starred()
        login = auth.get("login") or _fetch_login(auth["token"], settings)
        return {"ok": True, "starred": True, "already": code == 304, "login": login}
    if code in (401, 503) and auth_err:
        if code == 401:
            _clear_auth()
            return {"ok": False, "needs_auth": True, "error": auth_err}
        return {"ok": False, "error": auth_err}
    if code == 401:
        _clear_auth()
        return {"ok": False, "needs_auth": True, "error": "GitHub 授权已失效，请重新授权。"}
    if code == 403:
        return {"ok": False, "error": "GitHub 拒绝了这个操作（403），授权可能缺少 public_repo 权限。"}
    if code == 404:
        return {"ok": False, "error": "GitHub 仓库不存在或当前账号无权访问（404）。"}
    msg = data.get("message") if isinstance(data, dict) else ""
    return {"ok": False, "error": msg or f"GitHub Star 失败（HTTP {code}）"}
