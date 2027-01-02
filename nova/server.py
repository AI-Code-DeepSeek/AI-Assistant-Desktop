"""HTTP 服务：静态前端、REST API、SSE 事件流。默认只监听 127.0.0.1，可用 --lan 开启局域网同源访问。"""
from __future__ import annotations

import getpass
import json
import logging
import mimetypes
import os
import platform
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import __version__, auth, github_star, llm, plugin_install, plugins, safety
from .errors import ProviderError
from .paths import BACKGROUND_DIR, DATA_DIR, SCREENSHOTS_DIR, UPLOADS_DIR, WEB_DIR
from .tools import TOOL_SPECS, summarize_tool_call

log = logging.getLogger("nova.server")

MAX_BODY = 32 * 1024 * 1024
MAX_BACKGROUND_BODY = 4 * 1024 * 1024 * 1024  # 自定义背景最大 4 GB（流式落盘，不进内存）
BACKGROUND_UPLOAD_CHUNK = 1024 * 1024
BACKGROUND_STREAM_CHUNK = 256 * 1024
BACKGROUND_IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".avif"}
BACKGROUND_VIDEO_EXT = {".mp4", ".webm", ".mov", ".m4v", ".ogv"}
BACKGROUND_EXT_MIME = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
    ".gif": "image/gif", ".bmp": "image/bmp", ".avif": "image/avif",
    ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime",
    ".m4v": "video/x-m4v", ".ogv": "video/ogg",
}
BACKGROUND_MIME_EXT = {
    "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif",
    "image/bmp": ".bmp", "image/avif": ".avif", "video/mp4": ".mp4", "video/webm": ".webm",
    "video/quicktime": ".mov", "video/x-m4v": ".m4v", "video/ogg": ".ogv",
}
STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".json": "application/json; charset=utf-8",
    ".webmanifest": "application/manifest+json; charset=utf-8",
    ".woff2": "font/woff2",
}


class NovaHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def __init__(self, addr, handler, store, agent, bus, port: int):
        super().__init__(addr, handler)
        self.store = store
        self.agent = agent
        self.bus = bus
        self.port = port
        self.auth = auth.AuthService()
        self.shutdown_event = threading.Event()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "AIAssistant/" + __version__

    # ------------------------------------------------------------------ #
    # 日志静音（写入 logging）
    # ------------------------------------------------------------------ #
    def log_message(self, fmt: str, *args: Any) -> None:
        log.debug("%s - %s", self.address_string(), fmt % args)

    # ------------------------------------------------------------------ #
    # 基础响应
    # ------------------------------------------------------------------ #
    def _send_bytes(self, data: bytes, status: int = 200, ctype: str = "application/octet-stream", extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass

    def _send_json(self, obj: Any, status: int = 200, extra: dict | None = None) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        headers = {"Cache-Control": "no-store"}
        if extra:
            headers.update(extra)
        self._send_bytes(data, status, "application/json; charset=utf-8", headers)

    def _error(self, status: int, message: str, extra: dict | None = None) -> None:
        self._send_json({"ok": False, "error": message}, status, extra)

    @staticmethod
    def _session_cookie(token: str, max_age: int | None) -> str:
        parts = [f"{auth.COOKIE_NAME}={token}", "Path=/", "HttpOnly", "SameSite=Strict"]
        if max_age is not None:
            parts.append(f"Max-Age={int(max_age)}")
        return "; ".join(parts)

    @staticmethod
    def _clear_cookie() -> str:
        return f"{auth.COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"

    def _request_token(self) -> str:
        raw = self.headers.get("Cookie") or ""
        if raw:
            try:
                jar = SimpleCookie()
                jar.load(raw)
                if auth.COOKIE_NAME in jar:
                    return jar[auth.COOKIE_NAME].value or ""
            except Exception:
                pass
        authz = self.headers.get("Authorization") or ""
        if authz.lower().startswith("bearer "):
            return authz[7:].strip()
        return ""

    def _current_account(self) -> dict | None:
        if getattr(self, "_auth_checked", False):
            return getattr(self, "_auth_account", None)
        self._auth_checked = True
        self._auth_account = None
        if auth.auth_disabled_for_tests():
            return None
        srv: NovaHTTPServer = self.server  # type: ignore[assignment]
        self._auth_account = srv.auth.verify_session(self._request_token())
        return self._auth_account

    def _is_public_path(self, method: str, path: str) -> bool:
        if path in ("/api/ping", "/api/auth/status", "/api/auth/setup", "/api/auth/login",
                    "/api/auth/forgot/send-code", "/api/auth/forgot/reset"):
            return True
        if method == "POST" and path == "/api/shutdown":
            # 本机回环调用（桌面端「彻底退出」/ 烟测脚本）无需登录；
            # 局域网来源必须已登录，避免同一网络内的未授权设备远程停掉服务。
            if auth.auth_disabled_for_tests():
                return True
            try:
                return self.client_address[0] in ("127.0.0.1", "::1")
            except Exception:
                return False
        return False

    # ------------------------------------------------------------------ #
    # 请求解析
    # ------------------------------------------------------------------ #
    def _check_origin(self) -> bool:
        origin = self.headers.get("Origin") or ""
        if not origin:
            return True
        try:
            host = (urllib.parse.urlparse(origin).hostname or "").lower()
        except Exception:
            host = ""
        if host in ("127.0.0.1", "localhost", "::1"):
            return True
        # 局域网 / 移动端适配：仅允许与本次请求 Host 完全同源的页面发起写请求，
        # 防止任意外部网站跨站调用本机或局域网内的 AI Assistant。
        host_header = (self.headers.get("Host") or "").strip().lower()
        request_host = ""
        if host_header:
            try:
                request_host = (urllib.parse.urlsplit("//" + host_header).hostname or "").lower()
            except Exception:
                request_host = ""
        return bool(host and request_host and host == request_host)

    def _read_json(self) -> dict:
        raw = getattr(self, "_raw_body", b"")
        if not raw:
            return {}
        ctype = (self.headers.get("Content-Type") or "").lower()
        if "application/json" not in ctype:
            raise ValueError("Content-Type 必须是 application/json")
        try:
            obj = json.loads(raw.decode("utf-8"))
        except Exception:
            raise ValueError("请求体不是合法的 JSON")
        if not isinstance(obj, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return obj

    # ------------------------------------------------------------------ #
    # HTTP 方法入口
    # ------------------------------------------------------------------ #
    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_PATCH(self) -> None:
        self._dispatch("PATCH")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def _dispatch(self, method: str) -> None:
        self._auth_checked = False
        self._auth_account = None
        try:
            self._raw_body = b""
            parsed = urllib.parse.urlparse(self.path)
            path = urllib.parse.unquote(parsed.path)
            query = urllib.parse.parse_qs(parsed.query)
            # 背景上传走流式落盘，必须在通用请求体读取之前分流，避免大文件进内存或撞 32MB 限制
            if method == "POST" and path == "/api/background":
                if not self._check_origin():
                    self._error(403, "仅允许本机访问")
                    return
                if not auth.auth_disabled_for_tests() and self._current_account() is None:
                    self.close_connection = True
                    self._error(401, "请先登录 AI Assistant")
                    return
                self._handle_background_upload()
                return
            # HTTP/1.1 长连接：无论走哪个分支，都必须先把请求体读完，否则残余字节会污染同一连接上的下一个请求。
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length > MAX_BODY:
                self.close_connection = True
                self._error(413, "请求体过大")
                return
            if length > 0:
                self._raw_body = self.rfile.read(length)
            if not self._check_origin():
                self._error(403, "仅允许本机访问")
                return
            # 除登录/找回密码等公开接口外，所有 /api/* 都要求已登录（同源 Cookie 或 Bearer）
            if path.startswith("/api/") and not self._is_public_path(method, path):
                if not auth.auth_disabled_for_tests() and self._current_account() is None:
                    self._error(401, "请先登录 AI Assistant")
                    return
            if method == "GET":
                self._handle_get(path, query)
            elif method == "POST":
                self._handle_post(path, query)
            elif method == "PUT":
                self._handle_put(path, query)
            elif method == "PATCH":
                self._handle_patch(path, query)
            elif method == "DELETE":
                self._handle_delete(path, query)
            else:
                self._error(405, "不支持的请求方法")
        except auth.AuthError as e:
            extra = {"Retry-After": str(e.retry_after)} if e.retry_after else None
            self._error(e.status, str(e), extra)
        except KeyError as e:
            self._error(404, str(e).strip("'") or "不存在")
        except ValueError as e:
            self._error(400, str(e))
        except RuntimeError as e:
            self._error(409, str(e))
        except ProviderError as e:
            self._error(400, str(e))
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass
        except Exception as e:
            log.exception("request failed: %s %s", method, self.path)
            try:
                self._error(500, f"服务器内部错误：{type(e).__name__}: {e}")
            except Exception:
                pass

    # ------------------------------------------------------------------ #
    # 工具函数
    # ------------------------------------------------------------------ #
    def _state_payload(self) -> dict:
        srv: NovaHTTPServer = self.server  # type: ignore[assignment]
        store, agent = srv.store, srv.agent
        plugin_list = plugins.list_plugins()
        tool_labels = {t.name: {"label": t.label, "icon": t.icon, "category": t.category} for t in TOOL_SPECS}
        for p in plugin_list:
            t = p.get("tool")
            if isinstance(t, dict) and t.get("name"):
                tool_labels[t["name"]] = {
                    "label": t.get("label") or p.get("name") or t["name"],
                    "icon": "plugin",
                    "category": "plugin",
                }
        acct = self._current_account()
        account_pub = srv.auth.public_account(acct) if acct else None
        return {
            "ok": True,
            "version": __version__,
            "account": account_pub,
            "providers": store.list_providers_public(),
            "active": store.get_state(),
            "settings": store.get_settings(),
            "chats": store.list_chats(),
            "running": agent.running_ids(),
            "system": {
                "admin": safety.is_admin(),
                "user": (account_pub or {}).get("windows_user") or getpass.getuser(),
                "platform": platform.platform(),
                "port": srv.port,
                "data_dir": str(DATA_DIR),
                "workspace": str(store.get_workspace()),
                "python": platform.python_version(),
            },
            "tool_labels": tool_labels,
            "plugins": plugin_list,
        }

    def _handle_account_balance(self, query: dict) -> None:
        srv: NovaHTTPServer = self.server  # type: ignore[assignment]
        store = srv.store
        pid = str((query.get("provider_id") or [""])[0] or "").strip()
        if pid:
            prov = store.get_provider_raw(pid)
            if prov is None:
                self._send_json({"ok": False, "error": "提供商不存在"})
                return
        else:
            prov = None
            active_pid = str(store.get_state().get("active_provider_id") or "")
            if active_pid:
                prov = store.get_provider_raw(active_pid)
            if prov is None:
                raw = store.list_providers_raw()
                prov = raw[0] if raw else None
            if prov is None:
                self._send_json({"ok": False, "error": "尚未配置模型提供商"})
                return
        pub = store.public_provider(prov)
        try:
            result = llm.get_balance(prov, store.get_api_key(prov["id"]), store.get_settings())
        except ProviderError as e:
            self._send_json({"ok": False, "error": str(e), "provider": pub})
            return
        self._send_json({"ok": True, **result, "provider": pub, "fetched_at": time.time()})

    def _serve_static(self, rel: str) -> None:
        rel = rel.lstrip("/") or "index.html"
        base = WEB_DIR.resolve()
        p = (base / rel).resolve()
        try:
            p.relative_to(base)
        except ValueError:
            self._error(403, "禁止访问")
            return
        if not p.exists() or p.is_dir():
            self._error(404, "文件不存在")
            return
        ctype = STATIC_TYPES.get(p.suffix.lower()) or mimetypes.guess_type(str(p))[0] or "application/octet-stream"
        self._send_bytes(p.read_bytes(), 200, ctype, {"Cache-Control": "no-store"})

    def _serve_data_file(self, folder: Path, name: str) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_.\-]+", name or "") or ".." in name:
            self._error(400, "非法文件名")
            return
        p = (folder / name).resolve()
        if not p.exists() or p.is_file() is False:
            self._error(404, "文件不存在")
            return
        ctype = STATIC_TYPES.get(p.suffix.lower()) or mimetypes.guess_type(str(p))[0] or "application/octet-stream"
        self._send_bytes(p.read_bytes(), 200, ctype, {"Cache-Control": "private, max-age=86400"})

    # ------------------------------------------------------------------ #
    # 自定义背景（大文件流式上传 / Range 播放）
    # ------------------------------------------------------------------ #
    def _handle_background_upload(self) -> None:
        srv: NovaHTTPServer = self.server  # type: ignore[assignment]
        store = srv.store
        try:
            length = int(self.headers.get("Content-Length") or -1)
        except ValueError:
            length = -1
        if length <= 0:
            self.close_connection = True
            self._error(411, "缺少有效的 Content-Length")
            return
        if length > MAX_BACKGROUND_BODY:
            self.close_connection = True
            self._error(413, "背景文件过大（上限 4 GB）")
            return

        raw_name = urllib.parse.unquote(self.headers.get("X-File-Name") or "background")
        orig_name = Path(raw_name).name[:200] or "background"
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        ext = Path(orig_name).suffix.lower()
        if ext not in BACKGROUND_IMAGE_EXT and ext not in BACKGROUND_VIDEO_EXT:
            ext = BACKGROUND_MIME_EXT.get(ctype, "")
        if ext in BACKGROUND_IMAGE_EXT:
            kind = "image"
        elif ext in BACKGROUND_VIDEO_EXT:
            kind = "video"
        else:
            self.close_connection = True
            self._error(400, "只支持图片（JPG / PNG / WebP / GIF / BMP / AVIF）或视频（MP4 / WebM / MOV / M4V / OGV）")
            return
        if ctype.startswith(kind + "/"):
            mime = ctype
        else:
            mime = BACKGROUND_EXT_MIME.get(ext, f"{kind}/{ext.lstrip('.')}")

        BACKGROUND_DIR.mkdir(parents=True, exist_ok=True)
        tmp_path = BACKGROUND_DIR / f".upload-{int(time.time() * 1000)}-{uuid.uuid4().hex[:8]}{ext}"
        remaining = length
        try:
            with open(tmp_path, "wb") as f:
                while remaining > 0:
                    chunk = self.rfile.read(min(BACKGROUND_UPLOAD_CHUNK, remaining))
                    if not chunk:
                        raise ConnectionError("上传中断：连接提前断开")
                    f.write(chunk)
                    remaining -= len(chunk)
            final_name = f"bg_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}{ext}"
            final_path = BACKGROUND_DIR / final_name
            os.replace(tmp_path, final_path)
        except ConnectionError as e:
            self.close_connection = True
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass
            self._error(400, str(e))
            return
        except Exception:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass
            raise

        old_file = str((store.get_settings().get("background") or {}).get("file") or "")
        meta = {
            "kind": kind,
            "file": final_name,
            "name": orig_name,
            "size": length,
            "mime": mime,
            "version": int(time.time() * 1000),
        }
        store.set_background(meta)
        if old_file and old_file != final_name:
            try:
                old_path = (BACKGROUND_DIR / old_file).resolve()
                if old_path.parent == BACKGROUND_DIR.resolve():
                    old_path.unlink(missing_ok=True)
            except Exception:
                pass
        self._send_json({"ok": True, "background": meta, "settings": store.get_settings()})

    def _serve_background_media(self) -> None:
        srv: NovaHTTPServer = self.server  # type: ignore[assignment]
        meta = srv.store.get_settings().get("background") or {}
        if meta.get("kind") not in ("image", "video"):
            self._error(404, "未设置自定义背景")
            return
        name = str(meta.get("file") or "")
        if not re.fullmatch(r"[A-Za-z0-9_.\-]+", name) or ".." in name:
            self._error(404, "背景文件不存在")
            return
        p = (BACKGROUND_DIR / name).resolve()
        try:
            p.relative_to(BACKGROUND_DIR.resolve())
        except ValueError:
            self._error(403, "禁止访问")
            return
        if not p.is_file():
            self._error(404, "背景文件不存在")
            return
        size = p.stat().st_size
        ctype = str(meta.get("mime") or BACKGROUND_EXT_MIME.get(p.suffix.lower()) or mimetypes.guess_type(name)[0] or "application/octet-stream")
        start, end, status = 0, max(0, size - 1), 200
        rng = (self.headers.get("Range") or "").strip()
        if rng:
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng)
            if not m:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            a, b = m.group(1), m.group(2)
            if a == "":
                if b == "":
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                start = max(0, size - int(b))
                end = size - 1
            else:
                start = int(a)
                end = int(b) if b != "" else size - 1
            if size <= 0 or start >= size or end < start:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            end = min(end, size - 1)
            status = 206
        length = max(0, end - start + 1) if size > 0 else 0
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "private, max-age=86400")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if length <= 0:
            return
        try:
            with open(p, "rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(BACKGROUND_STREAM_CHUNK, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, OSError):
            self.close_connection = True

    def _clear_background(self) -> dict:
        srv: NovaHTTPServer = self.server  # type: ignore[assignment]
        store = srv.store
        old_file = str((store.get_settings().get("background") or {}).get("file") or "")
        store.clear_background()
        if old_file:
            try:
                old_path = (BACKGROUND_DIR / old_file).resolve()
                if old_path.parent == BACKGROUND_DIR.resolve():
                    old_path.unlink(missing_ok=True)
            except Exception:
                pass
        return store.get_settings()

    def _serve_chat_export(self, chat_id: str) -> None:
        srv: NovaHTTPServer = self.server  # type: ignore[assignment]
        chat = srv.store.get_chat(chat_id)
        labels = {t.name: t.label for t in TOOL_SPECS}
        for p in plugins.list_plugins():
            t = p.get("tool")
            if isinstance(t, dict) and t.get("name"):
                labels[t["name"]] = t.get("label") or p.get("name") or t["name"]
        lines = [f"# {chat.get('title', '新任务')}", ""]
        for r in chat.get("messages", []):
            kind = r.get("kind")
            if kind == "user":
                lines.append("## 用户\n")
                lines.append(r.get("text", ""))
                for a in r.get("attachments") or []:
                    if a.get("kind") == "image":
                        lines.append(f"\n![{a.get('name', '图片')}]({DATA_DIR / a.get('path', '')})")
                lines.append("")
            elif kind == "assistant":
                lines.append("## AI Assistant\n")
                if r.get("reasoning"):
                    lines.append("<details><summary>思考过程</summary>\n\n" + r["reasoning"] + "\n\n</details>\n")
                lines.append(r.get("content", ""))
                lines.append("")
            elif kind == "tool":
                label = labels.get(r.get("name", ""), r.get("name", ""))
                summary = summarize_tool_call(r.get("name", ""), r.get("args") or {})
                lines.append(f"> [工具] {label}：{summary}（{r.get('status')}）\n")
                out = (r.get("output") or "").strip()
                if out:
                    lines.append("```\n" + out[:4000] + ("\n…" if len(out) > 4000 else "") + "\n```\n")
            elif kind in ("error", "notice"):
                lines.append(f"> [提示] {r.get('text', '')}\n")
        md = "\n".join(lines).encode("utf-8")
        title = re.sub(r'[\\/:*?"<>|\r\n]+', "_", chat.get("title", "chat"))[:60] or "chat"
        self._send_bytes(md, 200, "text/markdown; charset=utf-8", {
            "Content-Disposition": "attachment; filename=\"chat.md\"; filename*=UTF-8''" + urllib.parse.quote(title + ".md"),
        })

    # ------------------------------------------------------------------ #
    # GET
    # ------------------------------------------------------------------ #
    def _handle_get(self, path: str, query: dict) -> None:
        srv: NovaHTTPServer = self.server  # type: ignore[assignment]
        store, agent, bus = srv.store, srv.agent, srv.bus

        if path == "/" or path == "/index.html":
            self._serve_static("index.html")
            return
        if path.startswith("/assets/"):
            self._serve_static("assets/" + path[len("/assets/"):])
            return
        if path in ("/favicon.svg", "/favicon.ico"):
            self._serve_static("favicon.svg")
            return
        if path in ("/manifest.webmanifest", "/sw.js", "/apple-touch-icon.png", "/icon-192.png", "/icon-512.png"):
            self._serve_static(path.lstrip("/"))
            return
        if path == "/api/ping":
            self._send_json({"ok": True, "app": "nova", "version": __version__, "port": srv.port, "account_id": srv.auth._windows.get("account_id")})
            return
        if path == "/api/auth/status":
            self._send_json(srv.auth.status(self._current_account()))
            return
        if path == "/api/state":
            self._send_json(self._state_payload())
            return
        if path == "/api/account/balance":
            self._handle_account_balance(query)
            return
        if path == "/api/github/star/status":
            self._send_json(github_star.status(store.get_settings()))
            return
        if path == "/api/plugins":
            self._send_json({"ok": True, "plugins": plugins.list_plugins()})
            return
        m = re.fullmatch(r"/api/chats/([A-Za-z0-9_\-]+)/events", path)
        if m:
            self._handle_sse(m.group(1), query)
            return
        m = re.fullmatch(r"/api/chats/([A-Za-z0-9_\-]+)/export", path)
        if m:
            self._serve_chat_export(m.group(1))
            return
        m = re.fullmatch(r"/api/chats/([A-Za-z0-9_\-]+)", path)
        if m:
            cid = m.group(1)
            chat = store.get_chat(cid)
            self._send_json({
                "ok": True, "chat": chat,
                "runtime": agent.runtime_snapshot(cid),
                "running": agent.is_running(cid),
                "seq": bus.current_seq(cid),
            })
            return
        if path == "/api/background/media":
            self._serve_background_media()
            return
        m = re.fullmatch(r"/api/screenshots/([^/]+)", path)
        if m:
            self._serve_data_file(SCREENSHOTS_DIR, m.group(1))
            return
        m = re.fullmatch(r"/api/uploads/([^/]+)", path)
        if m:
            self._serve_data_file(UPLOADS_DIR, m.group(1))
            return
        self._error(404, "接口不存在")

    # ------------------------------------------------------------------ #
    # SSE
    # ------------------------------------------------------------------ #
    def _handle_sse(self, chat_id: str, query: dict) -> None:
        srv: NovaHTTPServer = self.server  # type: ignore[assignment]
        try:
            since = int((query.get("since") or ["0"])[0] or 0)
        except Exception:
            since = 0
        # 会话不存在直接 404
        srv.store.get_chat(chat_id)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        try:
            self.wfile.write(b": connected\n\n")
            self.wfile.flush()
            while not srv.shutdown_event.is_set():
                events, new_since = srv.bus.wait_events(chat_id, since, timeout=15.0)
                if events:
                    chunks = []
                    for seq, payload in events:
                        data = json.dumps(payload, ensure_ascii=False)
                        chunks.append(f"id: {seq}\ndata: {data}\n\n")
                    self.wfile.write("".join(chunks).encode("utf-8"))
                    since = new_since
                else:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, OSError, ValueError):
            pass
        finally:
            self.close_connection = True

    # ------------------------------------------------------------------ #
    # POST
    # ------------------------------------------------------------------ #
    def _handle_post(self, path: str, query: dict) -> None:
        srv: NovaHTTPServer = self.server  # type: ignore[assignment]
        store, agent, bus = srv.store, srv.agent, srv.bus

        if path == "/api/providers":
            body = self._read_json()
            p = store.add_provider(body)
            self._send_json({"ok": True, "provider": p})
            return

        # ---------------------------- 账号认证 ---------------------------- #
        if path == "/api/auth/setup":
            body = self._read_json()
            account, token, _persistent, max_age = srv.auth.setup(body)
            self._send_json({"ok": True, "account": account}, 200, {"Set-Cookie": self._session_cookie(token, max_age)})
            return

        if path == "/api/auth/login":
            body = self._read_json()
            account, token, _persistent, max_age = srv.auth.authenticate(body.get("password"))
            self._send_json({"ok": True, "account": account}, 200, {"Set-Cookie": self._session_cookie(token, max_age)})
            return

        if path == "/api/auth/logout":
            acct = self._current_account()
            if acct:
                srv.auth.logout(acct)
            self._send_json({"ok": True}, 200, {"Set-Cookie": self._clear_cookie()})
            return

        if path == "/api/auth/update-profile":
            body = self._read_json()
            account = srv.auth.update_profile(self._current_account() or {}, body)
            self._send_json({"ok": True, "account": account})
            return

        if path == "/api/auth/change-password/send-code":
            body = self._read_json()
            result = srv.auth.send_code(str(body.get("channel") or "email"), "change_password", self._current_account())
            self._send_json(result)
            return

        if path == "/api/auth/change-password":
            body = self._read_json()
            account, token, _persistent, max_age = srv.auth.change_password(self._current_account() or {}, body)
            self._send_json({"ok": True, "account": account}, 200, {"Set-Cookie": self._session_cookie(token, max_age)})
            return

        if path == "/api/auth/forgot/send-code":
            body = self._read_json()
            result = srv.auth.send_code(str(body.get("channel") or "email"), "reset_password", None)
            self._send_json(result)
            return

        if path == "/api/auth/forgot/reset":
            body = self._read_json()
            account = srv.auth.reset_password(body)
            self._send_json({"ok": True, "account": account, "message": "密码已重置，请用新密码登录"}, 200, {"Set-Cookie": self._clear_cookie()})
            return

        if path == "/api/providers/test":
            body = self._read_json()
            ptype = body.get("type") or "openai"
            base_url = str(body.get("base_url") or "").strip()
            api_key = str(body.get("api_key") or "").strip()
            if not api_key and body.get("provider_id"):
                api_key = store.get_api_key(str(body["provider_id"]))
            if not base_url:
                self._send_json({"ok": False, "error": "请先填写 Base URL"})
                return
            settings = store.get_settings()
            t0 = time.time()
            try:
                models = llm.list_models({"type": ptype, "base_url": base_url}, api_key, settings)
                self._send_json({"ok": True, "models": models, "elapsed": round(time.time() - t0, 2)})
            except ProviderError as e:
                self._send_json({"ok": False, "error": str(e), "elapsed": round(time.time() - t0, 2)})
            return

        if path == "/api/active":
            body = self._read_json()
            pid = str(body.get("provider_id") or "")
            model = str(body.get("model") or "").strip()
            if pid and not store.get_provider_raw(pid):
                raise ValueError("提供商不存在")
            self._send_json({"ok": True, "active": store.set_active(pid, model)})
            return

        if path == "/api/chats":
            body = self._read_json()
            chat = store.create_chat(str(body.get("title") or "新任务")[:60])
            self._send_json({"ok": True, "chat": chat}, 201)
            return

        m = re.fullmatch(r"/api/chats/([A-Za-z0-9_\-]+)/send", path)
        if m:
            cid = m.group(1)
            body = self._read_json()
            text = str(body.get("text") or "")
            atts = body.get("attachments") or []
            if not isinstance(atts, list):
                atts = []
            agent.send_message(cid, text, atts)
            self._send_json({"ok": True, "started": True})
            return

        m = re.fullmatch(r"/api/chats/([A-Za-z0-9_\-]+)/stop", path)
        if m:
            stopped = agent.stop(m.group(1))
            self._send_json({"ok": True, "stopped": stopped})
            return

        m = re.fullmatch(r"/api/approvals/([A-Za-z0-9_\-]+)", path)
        if m:
            body = self._read_json()
            ok = agent.resolve_approval(m.group(1), bool(body.get("approve")))
            if not ok:
                self._error(404, "审批请求不存在或已过期")
                return
            self._send_json({"ok": True})
            return

        if path == "/api/settings":
            body = self._read_json()
            settings = store.update_settings(body)
            self._send_json({"ok": True, "settings": settings})
            return

        if path == "/api/github/auth/start":
            self._read_json()
            self._send_json(github_star.start_device_flow(store.get_settings()))
            return

        if path == "/api/github/auth/poll":
            body = self._read_json()
            self._send_json(github_star.poll_device_flow(str(body.get("flow_id") or ""), store.get_settings()))
            return

        if path == "/api/github/auth/cancel":
            body = self._read_json()
            github_star.cancel_device_flow(str(body.get("flow_id") or ""))
            self._send_json({"ok": True})
            return

        if path == "/api/github/star":
            self._read_json()
            self._send_json(github_star.star_repo(store.get_settings()))
            return

        if path == "/api/plugins/install":
            body = self._read_json()
            spec = body.get("spec") or body.get("address") or body.get("url") or ""
            self._send_json({"ok": True, **plugin_install.install_plugin(spec)})
            return

        if path == "/api/plugins":
            body = self._read_json()
            p = plugins.save_plugin(body)
            self._send_json({"ok": True, "plugin": p})
            return

        if path == "/api/open_data_dir":
            try:
                if os.name == "nt":
                    os.startfile(str(DATA_DIR))  # type: ignore[attr-defined]
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", str(DATA_DIR)])
                else:
                    subprocess.Popen(["xdg-open", str(DATA_DIR)])
            except Exception as e:
                raise RuntimeError(f"无法打开目录：{e}")
            self._send_json({"ok": True})
            return

        if path == "/api/shutdown":
            self._send_json({"ok": True})
            srv.shutdown_event.set()
            threading.Thread(target=self._delayed_shutdown, args=(srv,), daemon=True).start()
            return

        self._error(404, "接口不存在")

    @staticmethod
    def _delayed_shutdown(srv: NovaHTTPServer) -> None:
        time.sleep(0.3)
        try:
            srv.shutdown()
        except Exception:
            pass
        try:
            srv.server_close()
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    # PUT / PATCH / DELETE
    # ------------------------------------------------------------------ #
    def _handle_put(self, path: str, query: dict) -> None:
        srv: NovaHTTPServer = self.server  # type: ignore[assignment]
        m = re.fullmatch(r"/api/providers/([A-Za-z0-9_\-]+)", path)
        if m:
            body = self._read_json()
            p = srv.store.update_provider(m.group(1), body)
            self._send_json({"ok": True, "provider": p})
            return
        self._error(404, "接口不存在")

    def _handle_patch(self, path: str, query: dict) -> None:
        srv: NovaHTTPServer = self.server  # type: ignore[assignment]
        store, bus = srv.store, srv.bus
        m = re.fullmatch(r"/api/plugins/([A-Za-z0-9_\-]+)", path)
        if m:
            body = self._read_json()
            p = plugins.patch_plugin(m.group(1), body)
            self._send_json({"ok": True, "plugin": p})
            return
        m = re.fullmatch(r"/api/chats/([A-Za-z0-9_\-]+)", path)
        if m:
            cid = m.group(1)
            body = self._read_json()
            chat = store.get_chat(cid)
            if "title" in body:
                title = str(body["title"]).strip()
                if title:
                    chat["title"] = title[:60]
            if "provider_id" in body or "model" in body:
                pid = str(body.get("provider_id", chat.get("provider_id") or ""))
                model = str(body.get("model", chat.get("model") or "")).strip()
                if pid and not store.get_provider_raw(pid):
                    raise ValueError("提供商不存在")
                chat["provider_id"] = pid
                chat["model"] = model
                if pid and model:
                    store.set_active(pid, model)
            store.save_chat(chat)
            bus.publish(cid, {"type": "chat_updated"})
            self._send_json({"ok": True, "chat": chat})
            return
        self._error(404, "接口不存在")

    def _handle_delete(self, path: str, query: dict) -> None:
        srv: NovaHTTPServer = self.server  # type: ignore[assignment]
        store, agent, bus = srv.store, srv.agent, srv.bus
        m = re.fullmatch(r"/api/chats/([A-Za-z0-9_\-]+)", path)
        if m:
            cid = m.group(1)
            agent.stop(cid)
            store.delete_chat(cid)
            bus.drop_chat(cid)
            self._send_json({"ok": True})
            return
        if path == "/api/background":
            settings = self._clear_background()
            self._send_json({"ok": True, "settings": settings})
            return
        m = re.fullmatch(r"/api/plugins/([A-Za-z0-9_\-]+)", path)
        if m:
            plugins.delete_plugin(m.group(1))
            self._send_json({"ok": True})
            return
        m = re.fullmatch(r"/api/providers/([A-Za-z0-9_\-]+)", path)
        if m:
            store.delete_provider(m.group(1))
            self._send_json({"ok": True})
            return
        self._error(404, "接口不存在")