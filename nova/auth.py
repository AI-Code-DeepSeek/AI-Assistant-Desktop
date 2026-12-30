"""AI Assistant 本地多账号认证：Windows 账号绑定、密码登录、改密与找回。

账号与当前 Windows 用户 SID 绑定（数据目录也按 SID 隔离）；密码用 scrypt 加盐保存；
会话使用 HMAC 签名令牌并放在 HttpOnly Cookie 里；邮箱/短信验证码仅保存在内存中，
默认走真实 SMTP / SMS 网关，开发/自测可用 NOVA_AUTH_DEV_CODES=1 返回本地验证码。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import math
import os
import re
import secrets
import smtplib
import ssl
import threading
import time
import urllib.request
from email.header import Header
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any

from . import paths
from .store import dpapi_decrypt
from .win_account import windows_identity

log = logging.getLogger("nova.auth")

COOKIE_NAME = "nova_session"
AUTO_LOGIN_SECONDS = 30 * 24 * 3600
SESSION_SECONDS = 12 * 3600
CODE_TTL_SECONDS = 600
CODE_COOLDOWN_SECONDS = 45
MAX_CODE_ATTEMPTS = 5
MAX_LOGIN_FAILURES = 5
LOGIN_LOCK_SECONDS = 60
SCRYPT_N = 2 ** 14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
_PHONE_RE = re.compile(r"^1[3-9]\d{9}$")
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")


class AuthError(Exception):
    def __init__(self, message: str, status: int = 400, retry_after: int | None = None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def auth_disabled_for_tests() -> bool:
    """只在显式隔离数据目录 + NOVA_DISABLE_AUTH=1 时关闭 API 鉴权（供既有自测使用）。"""
    return bool(os.environ.get("NOVA_DATA_DIR") and os.environ.get("NOVA_DISABLE_AUTH") == "1")


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def _now() -> float:
    return time.time()


def _atomic_write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp-{os.getpid()}-{threading.get_ident()}")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _read_json_file(path: Path) -> dict:
    try:
        if path.exists():
            obj = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(obj, dict):
                return obj
    except Exception:
        pass
    return {}


def validate_username(raw: Any) -> str:
    name = str(raw or "").strip()
    if not name:
        raise AuthError("用户名不能为空")
    if len(name) > 32:
        raise AuthError("用户名最多 32 个字符")
    if _CTRL_RE.search(name):
        raise AuthError("用户名包含非法字符")
    return name


def validate_email(raw: Any, required: bool = True) -> str:
    email = str(raw or "").strip().lower()
    if not email:
        if required:
            raise AuthError("请填写邮箱，用于找回密码")
        return ""
    if len(email) > 254 or not _EMAIL_RE.fullmatch(email):
        raise AuthError("邮箱格式不正确")
    return email


def validate_phone(raw: Any, required: bool = False) -> str:
    phone = re.sub(r"[\s\-]+", "", str(raw or "").strip())
    if phone.startswith("+86"):
        phone = phone[3:]
    if not phone:
        if required:
            raise AuthError("请填写中国大陆手机号")
        return ""
    if not _PHONE_RE.fullmatch(phone):
        raise AuthError("请输入 11 位中国大陆手机号（1 开头，第二位 3–9）")
    return phone


def validate_new_password(password: Any, username: str = "", email: str = "") -> str:
    pw = str(password or "")
    if len(pw) < 8:
        raise AuthError("密码至少需要 8 位")
    if len(pw) > 128:
        raise AuthError("密码最多 128 位")
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        raise AuthError("密码必须同时包含字母和数字")
    if not pw.strip():
        raise AuthError("密码不能全是空白")
    low = pw.lower()
    if low in ("12345678", "123456789", "password1", "abc12345", "qwer1234"):
        raise AuthError("密码过于常见，请换一个更安全的密码")
    user_low = username.strip().lower()
    if user_low and len(user_low) >= 3 and user_low in low:
        raise AuthError("密码不能包含用户名")
    if email:
        local = email.split("@", 1)[0].strip().lower()
        if len(local) >= 3 and local in low:
            raise AuthError("密码不能包含邮箱前缀")
    return pw


def _hash_password(password: str, salt: bytes | None = None) -> dict:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=SCRYPT_DKLEN)
    return {
        "alg": "scrypt",
        "salt": _b64e(salt),
        "hash": _b64e(dk),
        "n": SCRYPT_N,
        "r": SCRYPT_R,
        "p": SCRYPT_P,
        "dklen": SCRYPT_DKLEN,
    }


def _verify_password(password: str, record: Any) -> bool:
    try:
        if not isinstance(record, dict) or record.get("alg") != "scrypt":
            return False
        salt = _b64d(str(record.get("salt") or ""))
        expected = _b64d(str(record.get("hash") or ""))
        actual = hashlib.scrypt(
            str(password).encode("utf-8"),
            salt=salt,
            n=int(record.get("n") or SCRYPT_N),
            r=int(record.get("r") or SCRYPT_R),
            p=int(record.get("p") or SCRYPT_P),
            dklen=int(record.get("dklen") or len(expected)),
        )
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def mask_email(email: str) -> str:
    if not email or "@" not in email:
        return ""
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        shown = local[:1] + "*"
    else:
        shown = local[:2] + "***"
    return f"{shown}@{domain}"


def mask_phone(phone: str) -> str:
    if not phone or len(phone) < 7:
        return ""
    return phone[:3] + "****" + phone[-4:]


class AuthService:
    def __init__(self, data_dir: Path | None = None, windows: dict | None = None):
        self.data_dir = Path(data_dir) if data_dir else paths.DATA_DIR
        self.account_file = self.data_dir / "account.json"
        self.lock = threading.RLock()
        self._windows = dict(windows) if windows else windows_identity()
        self._windows.setdefault("passwordless", False)
        self._windows.setdefault("domain", "")
        self._windows.setdefault("sid", "")
        self._windows.setdefault("account_id", "win-local")
        self._codes: dict[tuple[str, str], dict] = {}
        self._login_failures = 0
        self._login_locked_until = 0.0

    # ---------------------------- 环境与配置 ---------------------------- #
    def dev_codes(self) -> bool:
        return os.environ.get("NOVA_AUTH_DEV_CODES", "").strip().lower() in ("1", "true", "yes", "on")

    @property
    def mail_config_path(self) -> Path:
        return self.data_dir / "auth_mail.json"

    @property
    def sms_config_path(self) -> Path:
        return self.data_dir / "auth_sms.json"

    def _mail_config(self) -> dict:
        cfg = _read_json_file(self.mail_config_path)
        host = str(os.environ.get("NOVA_SMTP_HOST") or cfg.get("host") or "").strip()
        port_raw = os.environ.get("NOVA_SMTP_PORT") or cfg.get("port") or (465 if cfg.get("ssl", True) else 587)
        try:
            port = int(port_raw)
        except Exception:
            port = 465
        user = str(os.environ.get("NOVA_SMTP_USER") or cfg.get("username") or cfg.get("user") or "").strip()
        pwd_raw = str(os.environ.get("NOVA_SMTP_PASSWORD") or cfg.get("password") or "")
        pwd = dpapi_decrypt(pwd_raw) if pwd_raw.startswith("dpapi:") else pwd_raw
        from_addr = str(os.environ.get("NOVA_SMTP_FROM") or cfg.get("from") or cfg.get("from_addr") or user).strip()
        ssl_on = cfg.get("ssl", port == 465)
        starttls = cfg.get("starttls", port == 587)
        return {"host": host, "port": port, "username": user, "password": pwd, "from": from_addr, "ssl": bool(ssl_on), "starttls": bool(starttls)}

    def mail_configured(self) -> bool:
        if self.dev_codes():
            return True
        c = self._mail_config()
        return bool(c["host"] and c["from"])

    def _sms_config(self) -> dict:
        cfg = _read_json_file(self.sms_config_path)
        url = str(os.environ.get("NOVA_SMS_WEBHOOK") or cfg.get("webhook") or "").strip()
        token_raw = str(os.environ.get("NOVA_SMS_TOKEN") or cfg.get("token") or "")
        token = dpapi_decrypt(token_raw) if token_raw.startswith("dpapi:") else token_raw
        return {"webhook": url, "token": token.strip()}

    def sms_configured(self) -> bool:
        if self.dev_codes():
            return True
        return bool(self._sms_config()["webhook"])

    # ---------------------------- 账号文件 ---------------------------- #
    def _load_account_unlocked(self) -> dict | None:
        if not self.account_file.exists():
            return None
        try:
            obj = json.loads(self.account_file.read_text(encoding="utf-8"))
        except Exception as e:
            raise AuthError(f"账号文件损坏，无法读取：{e}", 500)
        if not isinstance(obj, dict) or not isinstance(obj.get("password"), dict) or not obj.get("account_id"):
            raise AuthError("账号文件格式异常，请检查 data/accounts 目录", 500)
        return obj

    def _save_account_unlocked(self, acct: dict) -> None:
        _atomic_write_json(self.account_file, acct)

    def account_exists(self) -> bool:
        return self.account_file.exists()

    def public_account(self, acct: dict) -> dict:
        return {
            "account_id": acct.get("account_id") or self._windows["account_id"],
            "username": acct.get("username") or self._windows["user"],
            "email": acct.get("email") or "",
            "phone": acct.get("phone") or "",
            "windows_user": acct.get("windows_user") or self._windows["user"],
            "windows_domain": acct.get("windows_domain") or self._windows.get("domain") or "",
            "windows_passwordless": bool(acct.get("windows_passwordless", self._windows.get("passwordless"))),
            "created": acct.get("created"),
            "updated": acct.get("updated"),
            "last_login": acct.get("last_login"),
            "password_updated": acct.get("password_updated"),
            "auto_login": not bool(acct.get("windows_passwordless", self._windows.get("passwordless"))),
        }

    def account_preview(self, acct: dict) -> dict:
        email = str(acct.get("email") or "")
        phone = str(acct.get("phone") or "")
        username = str(acct.get("username") or self._windows["user"])
        return {
            "username": username,
            "initial": username[:1].upper() if username else "N",
            "email_masked": mask_email(email),
            "phone_masked": mask_phone(phone),
            "has_email": bool(email),
            "has_phone": bool(phone),
        }

    def _windows_public(self, full: bool = True) -> dict:
        out = {
            "account_id": self._windows.get("account_id") or "",
            "passwordless": bool(self._windows.get("passwordless")),
            "platform": self._windows.get("platform") or paths.CURRENT_PLATFORM,
        }
        if full:
            out["user"] = self._windows.get("user") or ""
            out["domain"] = self._windows.get("domain") or ""
        return out

    def status(self, account: dict | None = None) -> dict:
        """认证状态。未登录时不返回已存在账号的用户名/邮箱等个人信息。"""
        with self.lock:
            if auth_disabled_for_tests():
                # 仅测试（已同时满足隔离数据目录 + NOVA_DISABLE_AUTH=1）：让前端直接进入主界面，
                # 方便既有 UI 回归探针在不带 Cookie 的情况下测试业务界面。
                fake = {
                    "account_id": self._windows.get("account_id") or "win-local",
                    "windows_sid": self._windows.get("sid") or "",
                    "windows_user": self._windows.get("user") or "本地用户",
                    "windows_domain": self._windows.get("domain") or "",
                    "windows_passwordless": bool(self._windows.get("passwordless")),
                    "username": self._windows.get("user") or "本地用户",
                    "email": "",
                    "phone": "",
                }
                return {
                    "ok": True,
                    "setup_required": False,
                    "authenticated": True,
                    "test_bypass": True,
                    "account": self.public_account(fake),
                    "account_preview": self.account_preview(fake),
                    "windows": self._windows_public(full=True),
                    "mail_configured": True,
                    "sms_configured": False,
                    "dev_codes": True,
                    "mail_config_path": str(self.mail_config_path),
                    "sms_config_path": str(self.sms_config_path),
                }
            exists = self.account_exists()
            acct = None
            preview = None
            if exists:
                acct = self._load_account_unlocked()
            if account:
                acct = account
            if acct and account:
                preview = self.account_preview(acct)
            return {
                "ok": True,
                "setup_required": not exists,
                "authenticated": bool(account),
                "account": self.public_account(account) if account else None,
                "account_preview": preview,
                "windows": self._windows_public(full=not exists or bool(account)),
                "mail_configured": self.mail_configured(),
                "sms_configured": self.sms_configured(),
                "dev_codes": self.dev_codes(),
                "mail_config_path": str(self.mail_config_path),
                "sms_config_path": str(self.sms_config_path),
            }

    # ---------------------------- 会话令牌 ---------------------------- #
    def _issue_session_unlocked(self, acct: dict) -> tuple[str, bool, int | None]:
        passwordless = bool(acct.get("windows_passwordless", self._windows.get("passwordless")))
        persistent = not passwordless
        ttl = AUTO_LOGIN_SECONDS if persistent else SESSION_SECONDS
        now = _now()
        payload = {
            "aid": acct["account_id"],
            "ver": int(acct.get("token_version") or 1),
            "iat": int(now),
            "exp": int(now + ttl),
            "auto": persistent,
            "jti": secrets.token_urlsafe(9),
        }
        body = _b64e(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
        sig = hmac.new(str(acct.get("token_secret") or "").encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
        token = f"{body}.{_b64e(sig)}"
        return token, persistent, (AUTO_LOGIN_SECONDS if persistent else None)

    def verify_session(self, token: str) -> dict | None:
        if not token or "." not in token:
            return None
        try:
            with self.lock:
                acct = self._load_account_unlocked()
                if not acct:
                    return None
                body, sig_text = token.split(".", 1)
                expected = hmac.new(str(acct.get("token_secret") or "").encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
                actual = _b64d(sig_text)
                if not hmac.compare_digest(expected, actual):
                    return None
                payload = json.loads(_b64d(body).decode("utf-8"))
                if payload.get("aid") != acct.get("account_id") or acct.get("account_id") != self._windows.get("account_id"):
                    return None
                if str(payload.get("aid")) != str(self._windows.get("account_id")):
                    return None
                if int(payload.get("ver") or 0) != int(acct.get("token_version") or 0):
                    return None
                if float(payload.get("exp") or 0) <= _now():
                    return None
                return acct
        except Exception:
            return None

    # ---------------------------- 首次建号 / 登录 / 退出 ---------------------------- #
    def setup(self, body: dict) -> tuple[dict, str, bool, int | None]:
        with self.lock:
            if self.account_exists():
                # 已有账号文件但损坏时优先报错，而不是误判为已存在
                self._load_account_unlocked()
                raise AuthError("当前电脑账号已创建 AI Assistant 账号，请直接登录", 409)
            username = validate_username(body.get("username") or self._windows.get("user"))
            email = validate_email(body.get("email"), required=True)
            phone = validate_phone(body.get("phone"), required=False)
            password = validate_new_password(body.get("password"), username, email)
            now = _now()
            acct = {
                "version": 1,
                "account_id": self._windows["account_id"],
                "windows_sid": self._windows.get("sid") or "",
                "windows_user": self._windows.get("user") or "",
                "windows_domain": self._windows.get("domain") or "",
                "windows_passwordless": bool(self._windows.get("passwordless")),
                "username": username,
                "email": email,
                "phone": phone,
                "password": _hash_password(password),
                "created": now,
                "updated": now,
                "last_login": now,
                "password_updated": now,
                "token_secret": secrets.token_urlsafe(48),
                "token_version": 1,
            }
            self._save_account_unlocked(acct)
            self._login_failures = 0
            self._login_locked_until = 0.0
            token, persistent, max_age = self._issue_session_unlocked(acct)
            log.info("account created: %s (%s)", acct["account_id"], acct["username"])
            return self.public_account(acct), token, persistent, max_age

    def authenticate(self, password: Any) -> tuple[dict, str, bool, int | None]:
        with self.lock:
            acct = self._load_account_unlocked()
            if not acct:
                raise AuthError("当前电脑账号还没有 AI Assistant 账号，请先创建", 409)
            now = _now()
            if now < self._login_locked_until:
                wait = max(1, math.ceil(self._login_locked_until - now))
                raise AuthError(f"密码错误次数过多，请 {wait} 秒后再试", 429, retry_after=wait)
            if not _verify_password(str(password or ""), acct.get("password")):
                self._login_failures += 1
                if self._login_failures >= MAX_LOGIN_FAILURES:
                    self._login_failures = 0
                    self._login_locked_until = now + LOGIN_LOCK_SECONDS
                    raise AuthError("密码错误次数过多，已锁定 60 秒", 429, retry_after=LOGIN_LOCK_SECONDS)
                left = MAX_LOGIN_FAILURES - self._login_failures
                raise AuthError(f"密码不正确（还可尝试 {left} 次）", 401)
            self._login_failures = 0
            self._login_locked_until = 0.0
            acct["last_login"] = now
            self._save_account_unlocked(acct)
            token, persistent, max_age = self._issue_session_unlocked(acct)
            return self.public_account(acct), token, persistent, max_age

    def logout(self, account: dict) -> None:
        with self.lock:
            acct = self._load_account_unlocked()
            if not acct:
                return
            acct["token_version"] = int(acct.get("token_version") or 1) + 10
            acct["updated"] = _now()
            self._save_account_unlocked(acct)

    def update_profile(self, account: dict, body: dict) -> dict:
        with self.lock:
            acct = self._load_account_unlocked()
            if not acct:
                raise AuthError("账号不存在", 404)
            if "username" in body:
                acct["username"] = validate_username(body.get("username"))
            if "email" in body:
                acct["email"] = validate_email(body.get("email"), required=True)
            if "phone" in body:
                acct["phone"] = validate_phone(body.get("phone"), required=False)
            acct["updated"] = _now()
            self._save_account_unlocked(acct)
            return self.public_account(acct)

    # ---------------------------- 验证码发送 ---------------------------- #
    def _purpose_label(self, purpose: str) -> str:
        return {
            "change_password": "修改 AI Assistant 密码",
            "reset_password": "重置 AI Assistant 密码",
        }.get(purpose, "AI Assistant 账号验证")

    def _deliver_email(self, to_email: str, code: str, purpose: str) -> dict:
        if self.dev_codes():
            log.info("DEV email code for %s (%s): %s", mask_email(to_email), purpose, code)
            return {"dev_code": code, "dev_channel": "email"}
        cfg = self._mail_config()
        if not cfg["host"] or not cfg["from"]:
            raise AuthError(
                "邮件服务未配置：请在数据目录创建 auth_mail.json（包含 host、port、username、password、from），"
                "或设置环境变量 NOVA_SMTP_HOST / NOVA_SMTP_USER / NOVA_SMTP_PASSWORD。",
                400,
            )
        text = (
            f"你的 AI Assistant 验证码是：{code}\n\n"
            f"用途：{self._purpose_label(purpose)}\n"
            f"有效期：{CODE_TTL_SECONDS // 60} 分钟。\n\n"
            "如果这不是你本人的操作，请忽略本邮件，不要向任何人透露验证码。\n"
        )
        msg = MIMEText(text, "plain", "utf-8")
        msg["Subject"] = Header("AI Assistant 账号安全验证码", "utf-8")
        msg["From"] = cfg["from"]
        msg["To"] = to_email
        try:
            ctx = ssl.create_default_context()
            if cfg["ssl"]:
                with smtplib.SMTP_SSL(cfg["host"], cfg["port"], timeout=12, context=ctx) as smtp:
                    if cfg["username"]:
                        smtp.login(cfg["username"], cfg["password"])
                    smtp.sendmail(cfg["from"], [to_email], msg.as_string())
            else:
                with smtplib.SMTP(cfg["host"], cfg["port"], timeout=12) as smtp:
                    smtp.ehlo()
                    if cfg["starttls"]:
                        smtp.starttls(context=ctx)
                        smtp.ehlo()
                    if cfg["username"]:
                        smtp.login(cfg["username"], cfg["password"])
                    smtp.sendmail(cfg["from"], [to_email], msg.as_string())
        except Exception as e:
            log.warning("send email failed: %s", type(e).__name__)
            raise AuthError(f"邮件发送失败（{type(e).__name__}）：请检查 SMTP 配置或网络", 502)
        return {}

    def _deliver_sms(self, phone: str, code: str, purpose: str) -> dict:
        if self.dev_codes():
            log.info("DEV sms code for %s (%s): %s", mask_phone(phone), purpose, code)
            return {"dev_code": code, "dev_channel": "phone"}
        cfg = self._sms_config()
        if not cfg["webhook"]:
            raise AuthError(
                "短信服务未配置：请在数据目录创建 auth_sms.json（包含 webhook，可选 token），"
                "或设置环境变量 NOVA_SMS_WEBHOOK / NOVA_SMS_TOKEN，由你接入的中国大陆短信网关发送验证码。",
                400,
            )
        payload = json.dumps(
            {"phone": phone, "code": code, "purpose": purpose, "purpose_label": self._purpose_label(purpose), "expire_minutes": CODE_TTL_SECONDS // 60},
            ensure_ascii=False,
        ).encode("utf-8")
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if cfg["token"]:
            headers["Authorization"] = f"Bearer {cfg['token']}"
        try:
            req = urllib.request.Request(cfg["webhook"], data=payload, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=12) as r:
                if not (200 <= r.status < 300):
                    raise RuntimeError(f"HTTP {r.status}")
        except Exception as e:
            log.warning("send sms failed: %s", type(e).__name__)
            raise AuthError(f"短信发送失败（{type(e).__name__}）：请检查短信网关配置", 502)
        return {}

    def send_code(self, channel: str, purpose: str, account: dict | None = None) -> dict:
        channel = "phone" if channel == "phone" else "email"
        if purpose not in ("change_password", "reset_password"):
            raise AuthError("不支持的验证码用途")
        with self.lock:
            acct = self._load_account_unlocked()
            if not acct:
                raise AuthError("当前电脑账号还没有 AI Assistant 账号", 404)
            if channel == "email":
                target = str(acct.get("email") or "")
                if not target:
                    raise AuthError("尚未绑定邮箱，无法通过邮箱验证")
                masked = mask_email(target)
            else:
                target = str(acct.get("phone") or "")
                if not target:
                    raise AuthError("尚未绑定手机号，无法通过短信验证")
                masked = mask_phone(target)
            now = _now()
            key = (channel, purpose)
            old = self._codes.get(key)
            if old and now - float(old.get("sent_at") or 0) < CODE_COOLDOWN_SECONDS:
                wait = max(1, math.ceil(CODE_COOLDOWN_SECONDS - (now - float(old["sent_at"]))))
                raise AuthError(f"发送过于频繁，请 {wait} 秒后再试", 429, retry_after=wait)
            code = f"{secrets.randbelow(1_000_000):06d}"
            result = self._deliver_email(target, code, purpose) if channel == "email" else self._deliver_sms(target, code, purpose)
            self._codes[key] = {"code": code, "expires": now + CODE_TTL_SECONDS, "attempts": 0, "sent_at": now}
            label = "邮箱" if channel == "email" else "手机号"
            out = {"ok": True, "channel": channel, "purpose": purpose, "masked": masked, "message": f"验证码已发送到{label} {masked}"}
            if result.get("dev_code"):
                out["dev_code"] = result["dev_code"]
                out["message"] = f"开发模式验证码：{result['dev_code']}（已发送到{label} {masked}）"
            return out

    def _verify_code_unlocked(self, channel: str, purpose: str, raw_code: Any) -> None:
        key = (channel, purpose)
        entry = self._codes.get(key)
        if not entry:
            raise AuthError("请先获取验证码")
        if _now() > float(entry.get("expires") or 0):
            self._codes.pop(key, None)
            raise AuthError("验证码已过期，请重新获取")
        code = re.sub(r"\s+", "", str(raw_code or ""))
        if not hmac.compare_digest(code, str(entry.get("code") or "")):
            entry["attempts"] = int(entry.get("attempts") or 0) + 1
            if entry["attempts"] >= MAX_CODE_ATTEMPTS:
                self._codes.pop(key, None)
                raise AuthError("验证码错误次数过多，请重新获取")
            raise AuthError("验证码不正确")
        self._codes.pop(key, None)

    # ---------------------------- 改密 / 找回 ---------------------------- #
    def change_password(self, account: dict, body: dict) -> tuple[dict, str, bool, int | None]:
        method = str(body.get("method") or "password").strip().lower()
        with self.lock:
            acct = self._load_account_unlocked()
            if not acct:
                raise AuthError("账号不存在", 404)
            new_password = validate_new_password(body.get("new_password"), str(acct.get("username") or ""), str(acct.get("email") or ""))
            if method == "password":
                if not _verify_password(str(body.get("old_password") or ""), acct.get("password")):
                    raise AuthError("旧密码不正确")
            elif method == "email":
                if not acct.get("email"):
                    raise AuthError("尚未绑定邮箱")
                self._verify_code_unlocked("email", "change_password", body.get("code"))
            elif method == "phone":
                if not acct.get("phone"):
                    raise AuthError("尚未绑定手机号")
                self._verify_code_unlocked("phone", "change_password", body.get("code"))
            else:
                raise AuthError("不支持的验证方式")
            if _verify_password(new_password, acct.get("password")):
                raise AuthError("新密码不能与旧密码相同")
            now = _now()
            acct["password"] = _hash_password(new_password)
            acct["password_updated"] = now
            acct["updated"] = now
            acct["token_version"] = int(acct.get("token_version") or 1) + 1
            self._save_account_unlocked(acct)
            self._login_failures = 0
            self._login_locked_until = 0.0
            token, persistent, max_age = self._issue_session_unlocked(acct)
            return self.public_account(acct), token, persistent, max_age

    def reset_password(self, body: dict) -> dict:
        channel = "phone" if str(body.get("channel") or "email").strip().lower() == "phone" else "email"
        with self.lock:
            acct = self._load_account_unlocked()
            if not acct:
                raise AuthError("当前电脑账号还没有 AI Assistant 账号", 404)
            new_password = validate_new_password(body.get("new_password"), str(acct.get("username") or ""), str(acct.get("email") or ""))
            if channel == "email" and not acct.get("email"):
                raise AuthError("尚未绑定邮箱")
            if channel == "phone" and not acct.get("phone"):
                raise AuthError("尚未绑定手机号")
            self._verify_code_unlocked(channel, "reset_password", body.get("code"))
            if _verify_password(new_password, acct.get("password")):
                raise AuthError("新密码不能与旧密码相同")
            now = _now()
            acct["password"] = _hash_password(new_password)
            acct["password_updated"] = now
            acct["updated"] = now
            acct["token_version"] = int(acct.get("token_version") or 1) + 1
            self._save_account_unlocked(acct)
            self._login_failures = 0
            self._login_locked_until = 0.0
            return self.public_account(acct)