"""本地数据存储：设置、提供商（API Key 加密保存）、会话。

所有数据保存在账号独立目录下：Windows 使用 DPAPI 加密；macOS / Linux 使用
本机随机密钥 + AES-256-GCM 加密（密钥文件仅当前用户可读）。明文永远不会写入磁盘，
也不会发送给前端（前端只拿到掩码提示）。
"""
from __future__ import annotations

import base64
import copy
import ctypes
import json
import os
import re
import secrets
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from . import paths

# --------------------------------------------------------------------------- #
# Windows DPAPI（CryptProtectData / CryptUnprotectData）；非 Windows 使用 AES-GCM
# --------------------------------------------------------------------------- #
if os.name == "nt":
    import ctypes.wintypes as wt

    class _DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

    _crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB), wt.LPCWSTR, ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(_DATA_BLOB),
    ]
    _crypt32.CryptProtectData.restype = wt.BOOL
    _crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB), ctypes.POINTER(wt.LPWSTR), ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(_DATA_BLOB),
    ]
    _crypt32.CryptUnprotectData.restype = wt.BOOL
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p

    def _blob_in(data: bytes) -> tuple[_DATA_BLOB, Any]:
        buf = ctypes.create_string_buffer(data, len(data))
        blob = _DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
        return blob, buf

    def _blob_out(blob: _DATA_BLOB) -> bytes:
        try:
            return ctypes.string_at(blob.pbData, blob.cbData)
        finally:
            _kernel32.LocalFree(ctypes.cast(blob.pbData, ctypes.c_void_p))


_LOCAL_ENC_PREFIX = "enc:"
_LOCAL_ENC_AAD = b"AI Assistant provider secret v1"
_LOCAL_KEY_FILE = paths.DATA_DIR / ".secret.key"
_LOCAL_KEY_LOCK = threading.Lock()


def _local_key() -> bytes:
    """非 Windows 平台的本地 AES-256 密钥（位于 700 账号目录内，文件权限 600）。"""
    with _LOCAL_KEY_LOCK:
        try:
            if _LOCAL_KEY_FILE.exists():
                raw = _LOCAL_KEY_FILE.read_bytes()
                if len(raw) == 32:
                    return raw
                raise OSError("本地加密密钥文件损坏")
            _LOCAL_KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
            raw = secrets.token_bytes(32)
            fd = os.open(str(_LOCAL_KEY_FILE), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                os.write(fd, raw)
            finally:
                os.close(fd)
            try:
                os.chmod(_LOCAL_KEY_FILE, 0o600)
            except Exception:
                pass
            return raw
        except Exception:
            raise


def _aes_encrypt(plain: str) -> str:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except Exception as e:  # pragma: no cover - 仅非 Windows 且缺少依赖时
        raise OSError("缺少加密组件 cryptography，请先运行 pip install cryptography") from e
    nonce = os.urandom(12)
    ct = AESGCM(_local_key()).encrypt(nonce, plain.encode("utf-8"), _LOCAL_ENC_AAD)
    return _LOCAL_ENC_PREFIX + base64.b64encode(nonce + ct).decode("ascii")


def _aes_decrypt(token: str) -> str:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        raw = base64.b64decode(token[len(_LOCAL_ENC_PREFIX):])
        nonce, ct = raw[:12], raw[12:]
        if len(nonce) != 12 or not ct:
            return ""
        return AESGCM(_local_key()).decrypt(nonce, ct, _LOCAL_ENC_AAD).decode("utf-8", "replace")
    except Exception:
        return ""


def dpapi_encrypt(plain: str) -> str:
    """兼容入口：Windows 用 DPAPI，其它平台用本机密钥 AES-GCM。"""
    if not plain:
        return ""
    if os.name != "nt":
        return _aes_encrypt(plain)
    blob, _buf = _blob_in(plain.encode("utf-8"))
    out = _DATA_BLOB()
    if not _crypt32.CryptProtectData(ctypes.byref(blob), "AI Assistant", None, None, None, 0x01, ctypes.byref(out)):
        raise OSError(f"DPAPI 加密失败: {ctypes.get_last_error()}")
    return "dpapi:" + base64.b64encode(_blob_out(out)).decode("ascii")


def dpapi_decrypt(token: str) -> str:
    if not token:
        return ""
    if token.startswith(_LOCAL_ENC_PREFIX):
        return _aes_decrypt(token)
    if not token.startswith("dpapi:"):
        # 兼容手工写入的明文（不推荐）
        return token
    if os.name != "nt":
        return ""
    try:
        raw = base64.b64decode(token[6:])
        blob, _buf = _blob_in(raw)
        out = _DATA_BLOB()
        if not _crypt32.CryptUnprotectData(ctypes.byref(blob), None, None, None, None, 0x01, ctypes.byref(out)):
            return ""
        return _blob_out(out).decode("utf-8", "replace")
    except Exception:
        return ""


# --------------------------------------------------------------------------- #
# 默认配置
# --------------------------------------------------------------------------- #
DEFAULT_SETTINGS: dict[str, Any] = {
    "permissions": {"files": True, "shell": True, "computer": True, "network": True},
    "approval_mode": "auto",            # auto | confirm
    "vision": True,                     # 截图作为图片发送给模型
    "max_steps": 40,                    # 单轮最多模型调用次数
    "temperature": None,                # None = 不发送
    "anthropic_max_tokens": 8192,
    "screenshot_max_side": 1600,
    "use_system_proxy": True,           # 跟随系统代理（Windows 注册表 / macOS scutil / 环境变量）
    "insecure_tls": False,              # 极端情况下跳过 TLS 证书校验（不推荐）
    "workspace_dir": "",                # 空 = data/workspace
    "glass_touch": 60,                  # Liquid Glass 触感 0–100（越大越接近原生 Apple）
    "background": {"kind": "none"},     # 自定义背景：none / image / video（文件存 data/background）
    "ultra": False,                     # Ultra 模型超频：为复杂任务注入纯文本提示词，不发送图片
    "custom_prompt": "",                # 自由度：用户自定义系统指令，注入系统提示词末尾
    "disabled_tools": [],               # 自由度：被停用的工具名列表（内置工具与插件工具共用）
}

PROVIDER_TYPES = ("openai", "anthropic")


def _now() -> float:
    return time.time()


def _atomic_write_json(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + f".tmp-{os.getpid()}-{threading.get_ident()}")
    data = json.dumps(obj, ensure_ascii=False, indent=1)
    tmp.write_text(data, encoding="utf-8")
    os.replace(tmp, path)


class Store:
    def __init__(self) -> None:
        paths.ensure_dirs()
        self._lock = threading.RLock()
        self._settings = self._load_json(paths.SETTINGS_FILE, None)
        if not isinstance(self._settings, dict):
            self._settings = copy.deepcopy(DEFAULT_SETTINGS)
            self._save_settings_unlocked()
        self._providers: list[dict] = self._load_json(paths.PROVIDERS_FILE, [])
        if not isinstance(self._providers, list):
            self._providers = []
        self._state: dict = self._load_json(paths.STATE_FILE, {})
        if not isinstance(self._state, dict):
            self._state = {}
        self._chat_cache: dict[str, dict] = {}

    # ---------------------------- 基础读写 ---------------------------- #
    @staticmethod
    def _load_json(path: Path, default: Any) -> Any:
        try:
            if path.exists():
                return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
        return default

    # ---------------------------- 设置 ---------------------------- #
    def get_settings(self) -> dict:
        with self._lock:
            s = copy.deepcopy(DEFAULT_SETTINGS)
            for k, v in self._settings.items():
                if k == "permissions" and isinstance(v, dict):
                    s["permissions"].update(v)
                else:
                    s[k] = v
            return s

    def update_settings(self, patch: dict) -> dict:
        if not isinstance(patch, dict):
            raise ValueError("设置格式错误")
        with self._lock:
            cur = self.get_settings()
            for k, v in patch.items():
                if k not in DEFAULT_SETTINGS:
                    continue
                if k == "permissions":
                    if isinstance(v, dict):
                        for pk, pv in v.items():
                            if pk in cur["permissions"]:
                                cur["permissions"][pk] = bool(pv)
                elif k == "approval_mode":
                    cur[k] = "confirm" if v == "confirm" else "auto"
                elif k in ("vision", "use_system_proxy", "insecure_tls", "ultra"):
                    cur[k] = bool(v)
                elif k == "max_steps":
                    try:
                        cur[k] = max(1, min(200, int(v)))
                    except Exception:
                        pass
                elif k == "temperature":
                    if v is None or v == "":
                        cur[k] = None
                    else:
                        try:
                            cur[k] = max(0.0, min(2.0, float(v)))
                        except Exception:
                            pass
                elif k in ("anthropic_max_tokens", "screenshot_max_side"):
                    try:
                        cur[k] = max(256, min(32768 if k == "anthropic_max_tokens" else 4096, int(v)))
                    except Exception:
                        pass
                elif k == "workspace_dir":
                    cur[k] = str(v or "").strip()
                elif k == "glass_touch":
                    try:
                        cur[k] = max(0, min(100, int(round(float(v)))))
                    except Exception:
                        pass
                elif k == "custom_prompt":
                    if v is None:
                        cur[k] = ""
                    elif not isinstance(v, str):
                        raise ValueError("custom_prompt 必须是文本")
                    else:
                        text = v.strip()
                        if len(text) > 100_000:
                            raise ValueError("自定义系统指令过长（上限 100000 字符）")
                        cur[k] = text
                elif k == "disabled_tools":
                    if v is None:
                        cur[k] = []
                    elif not isinstance(v, list):
                        raise ValueError("disabled_tools 必须是工具名数组")
                    else:
                        seen: list[str] = []
                        for item in v:
                            name = str(item or "").strip()
                            if not name:
                                continue
                            if not re.fullmatch(r"[A-Za-z0-9_.\-]{1,60}", name):
                                raise ValueError(f"工具名不合法：{name}")
                            if name not in seen:
                                seen.append(name)
                        if len(seen) > 200:
                            raise ValueError("停用工具数量过多（上限 200 个）")
                        cur[k] = seen
                # background 只通过背景上传/清除接口修改，这里忽略直接写入
            self._settings = cur
            self._save_settings_unlocked()
            return self.get_settings()

    def set_background(self, meta: dict) -> dict:
        with self._lock:
            cur = self.get_settings()
            cur["background"] = dict(meta)
            self._settings = cur
            self._save_settings_unlocked()
            return cur["background"]

    def clear_background(self) -> None:
        with self._lock:
            cur = self.get_settings()
            cur["background"] = {"kind": "none"}
            self._settings = cur
            self._save_settings_unlocked()

    def _save_settings_unlocked(self) -> None:
        _atomic_write_json(paths.SETTINGS_FILE, self._settings)

    def get_workspace(self) -> Path:
        s = self.get_settings()
        wd = s.get("workspace_dir") or ""
        if wd:
            try:
                p = Path(os.path.expandvars(os.path.expanduser(wd)))
                p.mkdir(parents=True, exist_ok=True)
                return p
            except Exception:
                pass
        paths.WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
        return paths.WORKSPACE_DIR

    # ---------------------------- 提供商 ---------------------------- #
    def list_providers_raw(self) -> list[dict]:
        with self._lock:
            return copy.deepcopy(self._providers)

    def get_provider_raw(self, pid: str) -> dict | None:
        with self._lock:
            for p in self._providers:
                if p["id"] == pid:
                    return copy.deepcopy(p)
        return None

    @staticmethod
    def public_provider(p: dict) -> dict:
        key = dpapi_decrypt(p.get("api_key_enc", ""))
        hint = ""
        if key:
            hint = ("…" + key[-4:]) if len(key) > 6 else "••••"
        return {
            "id": p["id"],
            "name": p.get("name", ""),
            "type": p.get("type", "openai"),
            "base_url": p.get("base_url", ""),
            "models": p.get("models", []),
            "has_key": bool(key),
            "key_hint": hint,
            "created": p.get("created", 0),
        }

    def list_providers_public(self) -> list[dict]:
        return [self.public_provider(p) for p in self.list_providers_raw()]

    def get_api_key(self, pid: str) -> str:
        p = self.get_provider_raw(pid)
        return dpapi_decrypt(p.get("api_key_enc", "")) if p else ""

    @staticmethod
    def _clean_models(models: Any) -> list[str]:
        out: list[str] = []
        if isinstance(models, list):
            for m in models:
                m = str(m).strip()
                if m and m not in out:
                    out.append(m)
        return out[:300]

    def add_provider(self, data: dict) -> dict:
        ptype = data.get("type", "openai")
        if ptype not in PROVIDER_TYPES:
            raise ValueError("不支持的提供商类型")
        name = str(data.get("name", "")).strip() or "未命名提供商"
        base_url = str(data.get("base_url", "")).strip().rstrip("/")
        if not base_url:
            raise ValueError("Base URL 不能为空")
        api_key = str(data.get("api_key", "") or "").strip()
        p = {
            "id": "p_" + uuid.uuid4().hex[:10],
            "name": name,
            "type": ptype,
            "base_url": base_url,
            "api_key_enc": dpapi_encrypt(api_key),
            "models": self._clean_models(data.get("models")),
            "created": _now(),
        }
        with self._lock:
            self._providers.append(p)
            _atomic_write_json(paths.PROVIDERS_FILE, self._providers)
        return self.public_provider(p)

    def update_provider(self, pid: str, data: dict) -> dict:
        with self._lock:
            for p in self._providers:
                if p["id"] != pid:
                    continue
                if "name" in data and str(data["name"]).strip():
                    p["name"] = str(data["name"]).strip()
                if "base_url" in data and str(data["base_url"]).strip():
                    p["base_url"] = str(data["base_url"]).strip().rstrip("/")
                if data.get("type") in PROVIDER_TYPES:
                    p["type"] = data["type"]
                if data.get("api_key"):  # 留空 = 保持原 Key
                    p["api_key_enc"] = dpapi_encrypt(str(data["api_key"]).strip())
                if "models" in data:
                    p["models"] = self._clean_models(data.get("models"))
                _atomic_write_json(paths.PROVIDERS_FILE, self._providers)
                return self.public_provider(p)
        raise KeyError("提供商不存在")

    def delete_provider(self, pid: str) -> None:
        with self._lock:
            self._providers = [p for p in self._providers if p["id"] != pid]
            _atomic_write_json(paths.PROVIDERS_FILE, self._providers)
            st = self.get_state()
            if st.get("active_provider_id") == pid:
                self.set_active("", "")

    # ---------------------------- 当前激活模型 ---------------------------- #
    def get_state(self) -> dict:
        with self._lock:
            s = dict(self._state)
            s.setdefault("active_provider_id", "")
            s.setdefault("active_model", "")
            return s

    def set_active(self, provider_id: str, model: str) -> dict:
        with self._lock:
            self._state["active_provider_id"] = provider_id or ""
            self._state["active_model"] = model or ""
            _atomic_write_json(paths.STATE_FILE, self._state)
            return self.get_state()

    # ---------------------------- 会话 ---------------------------- #
    @staticmethod
    def _chat_path(chat_id: str) -> Path:
        safe = "".join(c for c in chat_id if c.isalnum() or c in "_-")
        if not safe or safe != chat_id:
            raise KeyError("非法会话 ID")
        return paths.CHATS_DIR / f"{safe}.json"

    def list_chats(self) -> list[dict]:
        out: list[dict] = []
        with self._lock:
            for f in paths.CHATS_DIR.glob("*.json"):
                try:
                    c = json.loads(f.read_text(encoding="utf-8"))
                except Exception:
                    continue
                out.append({
                    "id": c.get("id"),
                    "title": c.get("title", "新任务"),
                    "created": c.get("created", 0),
                    "updated": c.get("updated", 0),
                    "message_count": len(c.get("messages", [])),
                })
        out.sort(key=lambda x: x.get("updated", 0), reverse=True)
        return out

    def create_chat(self, title: str = "新任务") -> dict:
        cid = "c_" + time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:4]
        chat = {
            "id": cid,
            "title": title,
            "created": _now(),
            "updated": _now(),
            "provider_id": "",
            "model": "",
            "messages": [],
            "last_stats": {},
        }
        self.save_chat(chat)
        return chat

    def get_chat(self, chat_id: str) -> dict:
        with self._lock:
            cached = self._chat_cache.get(chat_id)
            if cached is not None:
                return copy.deepcopy(cached)
            p = self._chat_path(chat_id)
            if not p.exists():
                raise KeyError("会话不存在")
            chat = json.loads(p.read_text(encoding="utf-8"))
            self._chat_cache[chat_id] = chat
            return copy.deepcopy(chat)

    def save_chat(self, chat: dict) -> None:
        with self._lock:
            chat["updated"] = _now()
            self._chat_cache[chat["id"]] = copy.deepcopy(chat)
            _atomic_write_json(self._chat_path(chat["id"]), chat)

    def delete_chat(self, chat_id: str) -> None:
        with self._lock:
            self._chat_cache.pop(chat_id, None)
            try:
                self._chat_path(chat_id).unlink(missing_ok=True)
            except KeyError:
                pass