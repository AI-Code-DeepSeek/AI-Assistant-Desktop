"""Nova 本地多账号认证全链路自测（独立数据目录，启用认证门禁与开发验证码）。"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TEST_DATA = ROOT / "tests" / "_tmp_auth_data"
ISO_BASE = ROOT / "tests" / "_tmp_auth_iso"
for p in (TEST_DATA, ISO_BASE):
    if p.exists():
        shutil.rmtree(p)

os.environ["NOVA_DATA_DIR"] = str(TEST_DATA)
os.environ.pop("NOVA_DISABLE_AUTH", None)
os.environ.pop("NOVA_BASE_DATA_DIR", None)
os.environ["NOVA_WIN_USER"] = "测试账号"
os.environ["NOVA_WIN_DOMAIN"] = "TESTPC"
os.environ["NOVA_WIN_SID"] = "S-1-5-21-1111111111-2222222222-3333333333-1001"
os.environ["NOVA_WIN_HAS_PASSWORD"] = "1"
os.environ["NOVA_AUTH_DEV_CODES"] = "1"
os.environ["NOVA_SKIP_ACL"] = "1"

from nova import auth as auth_mod  # noqa: E402
from nova.agent import AgentManager  # noqa: E402
from nova.events import EventBus  # noqa: E402
from nova.server import Handler, NovaHTTPServer  # noqa: E402
from nova.store import Store  # noqa: E402

PASS, FAIL = [], []
ACCOUNT_FILE = TEST_DATA / "account.json"


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        PASS.append(name)
        print(f"[PASS] {name}")
    else:
        FAIL.append(name)
        print(f"[FAIL] {name} :: {str(detail)[:800]}")


def call(base: str, method: str, path: str, body: dict | None = None, cookie: str | None = None, bearer: str | None = None):
    headers = {}
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if cookie:
        headers["Cookie"] = f"nova_session={cookie}"
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            raw = r.read()
            status = r.status
            hdrs = {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        raw = e.read()
        status = e.code
        hdrs = {k.lower(): v for k, v in e.headers.items()}
    try:
        obj = json.loads(raw.decode("utf-8")) if raw else {}
    except Exception:
        obj = {"_raw": raw.decode("utf-8", "ignore")}
    return status, obj, hdrs


def extract_cookie(hdrs: dict) -> tuple[str | None, int | None, str]:
    raw = hdrs.get("set-cookie") or ""
    if not raw:
        return None, None, ""
    first = raw.split(";", 1)[0]
    token = first.split("=", 1)[1] if "=" in first else ""
    max_age = None
    for part in raw.split(";")[1:]:
        part = part.strip()
        if part.lower().startswith("max-age="):
            try:
                max_age = int(part.split("=", 1)[1])
            except Exception:
                pass
    return token, max_age, raw


def main() -> int:
    store = Store()
    bus = EventBus()
    agent = AgentManager(store, bus)
    srv = NovaHTTPServer(("127.0.0.1", 0), Handler, store, agent, bus, 0)
    port = srv.server_address[1]
    srv.port = port
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
    BASE = f"http://127.0.0.1:{port}"

    try:
        # ---------------- 未登录状态与隐私 ----------------
        st, d, h = call(BASE, "GET", "/api/auth/status")
        check("status：未创建账号时 setup_required", st == 200 and d.get("setup_required") is True and d.get("authenticated") is False, d)
        check("status：首次建号返回当前 Windows 账号", d.get("windows", {}).get("user") == "测试账号" and d.get("windows", {}).get("passwordless") is False, d)
        check("status：未登录时不返回已存在账号的用户名/邮箱字段", "account_preview" in d and "account" in d, d)
        st, d, _ = call(BASE, "GET", "/api/state")
        check("未登录访问 /api/state 返回 401", st == 401 and d.get("ok") is False, (st, d))
        st, d, _ = call(BASE, "POST", "/api/providers", {"name": "x"})
        check("未登录访问业务 API 返回 401", st == 401, (st, d))
        st, d, _ = call(BASE, "GET", "/api/ping")
        check("ping 公开且带 account_id", st == 200 and d.get("account_id") == "win-" + __import__("hashlib").sha256(os.environ["NOVA_WIN_SID"].encode()).hexdigest()[:16], d)

        # ---------------- 首次建号校验 ----------------
        good = {"username": "小雪", "email": "test@example.com", "phone": "+86 138-0013-8000", "password": "NovaPass123"}
        st, d, _ = call(BASE, "POST", "/api/auth/setup", {**good, "password": "12345678"})
        check("建号：拒绝常见/弱密码", st == 400 and "密码" in d.get("error", ""), (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/setup", {**good, "password": "abcdefgh"})
        check("建号：密码必须包含字母和数字", st == 400 and "字母和数字" in d.get("error", ""), (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/setup", {**good, "password": "test12345"})
        check("建号：密码不能包含邮箱前缀", st == 400 and "邮箱前缀" in d.get("error", ""), (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/setup", {**good, "email": ""})
        check("建号：邮箱必填", st == 400 and "邮箱" in d.get("error", ""), (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/setup", {**good, "email": "not-an-email"})
        check("建号：邮箱格式校验", st == 400 and "邮箱" in d.get("error", ""), (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/setup", {**good, "phone": "12345"})
        check("建号：手机号格式校验", st == 400 and "手机号" in d.get("error", ""), (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/setup", {**good, "username": "   "})
        check("建号：用户名不能为空", st == 400 and "用户名" in d.get("error", ""), (st, d))
        check("建号失败时未写入账号文件", not ACCOUNT_FILE.exists())

        # ---------------- 建号成功 ----------------
        st, d, h = call(BASE, "POST", "/api/auth/setup", good)
        token, max_age, raw_cookie = extract_cookie(h)
        check("建号成功并返回账号信息", st == 200 and d.get("ok") and d.get("account", {}).get("username") == "小雪", (st, d))
        check("建号：手机号归一化为 11 位", d.get("account", {}).get("phone") == "13800138000", d)
        check("建号：Cookie 带 HttpOnly/SameSite=Strict/Path=/", token and "httponly" in raw_cookie.lower() and "samesite=strict" in raw_cookie.lower() and "path=/" in raw_cookie.lower(), raw_cookie)
        check("建号：有 Windows 密码时 Cookie 持久 30 天", max_age == auth_mod.AUTO_LOGIN_SECONDS, (max_age, raw_cookie))
        main_cookie = token
        st, d, _ = call(BASE, "GET", "/api/state", cookie=main_cookie)
        check("建号后 Cookie 可访问 /api/state", st == 200 and d.get("account", {}).get("username") == "小雪", (st, d if st != 200 else ""))
        st, d, _ = call(BASE, "POST", "/api/auth/setup", good)
        check("重复建号返回 409", st == 409, (st, d))

        # 账号文件安全
        raw_text = ACCOUNT_FILE.read_text(encoding="utf-8")
        acct_file = json.loads(raw_text)
        check("账号文件：密码是 scrypt 哈希且不含明文", acct_file["password"]["alg"] == "scrypt" and "NovaPass123" not in raw_text and "test@example.com" in raw_text, list(acct_file.get("password", {}).keys()))
        check("账号文件：包含 token_secret 与版本号", bool(acct_file.get("token_secret")) and int(acct_file.get("token_version", 0)) >= 1)
        check("账号文件：绑定 Windows SID", acct_file.get("windows_sid") == os.environ["NOVA_WIN_SID"])

        # 未登录旁路客户端看不到账号个人信息
        st, d, _ = call(BASE, "GET", "/api/auth/status")
        check("账号存在但未登录：status 不泄露用户名/邮箱/Windows 名", st == 200 and not d.get("authenticated") and d.get("account") is None and d.get("account_preview") is None and "user" not in d.get("windows", {}) and "test@example.com" not in json.dumps(d, ensure_ascii=False), d)
        st, d, _ = call(BASE, "GET", "/api/auth/status", cookie=main_cookie)
        check("已登录 status 返回账号预览与 Windows 用户名", st == 200 and d.get("authenticated") and d.get("account_preview", {}).get("username") == "小雪" and d.get("account_preview", {}).get("email_masked") == "te***@example.com" and d.get("windows", {}).get("user") == "测试账号", d)

        # ---------------- 登录 / 错误密码 ----------------
        st, d, h = call(BASE, "POST", "/api/auth/login", {"password": "WrongPass999"})
        check("登录：错误密码返回 401", st == 401 and "还可尝试" in d.get("error", ""), (st, d))
        st, d, h = call(BASE, "POST", "/api/auth/login", {"password": "NovaPass123"})
        token2, max_age2, _ = extract_cookie(h)
        check("登录：正确密码返回 Cookie", st == 200 and bool(token2) and max_age2 == auth_mod.AUTO_LOGIN_SECONDS, (st, max_age2, d))
        check("登录：新会话与建号会话不同", token2 != main_cookie)
        st, d, _ = call(BASE, "GET", "/api/state", cookie=token2)
        check("第二浏览器会话可访问 /api/state", st == 200, st)
        st, d, _ = call(BASE, "GET", "/api/state", bearer=main_cookie)
        check("Bearer 令牌也可访问 API", st == 200, st)

        # ---------------- 修改用户名/资料（无需密码） ----------------
        st, d, _ = call(BASE, "POST", "/api/auth/update-profile", {"username": "新名字"}, cookie=main_cookie)
        check("修改用户名无需密码/验证码", st == 200 and d.get("account", {}).get("username") == "新名字", (st, d))
        st, d, _ = call(BASE, "GET", "/api/state", cookie=main_cookie)
        check("state 中用户名即时更新", st == 200 and d.get("account", {}).get("username") == "新名字", d.get("account"))
        st, d, _ = call(BASE, "POST", "/api/auth/update-profile", {"username": ""}, cookie=main_cookie)
        check("修改用户名：空名被拒绝", st == 400, (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/update-profile", {"email": "bad"}, cookie=main_cookie)
        check("修改邮箱：格式错误被拒绝", st == 400 and "邮箱" in d.get("error", ""), (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/update-profile", {"phone": "999"}, cookie=main_cookie)
        check("修改手机号：格式错误被拒绝", st == 400 and "手机号" in d.get("error", ""), (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/update-profile", {"username": "新名字"}, bearer=token2)
        check("Bearer 也可修改资料", st == 200, (st, d))

        # ---------------- 改密：旧密码 ----------------
        st, d, _ = call(BASE, "POST", "/api/auth/change-password", {"method": "password", "old_password": "WrongPass1", "new_password": "NovaPass456"}, cookie=main_cookie)
        check("旧密码改密：旧密码错误被拒绝", st == 400 and "旧密码" in d.get("error", ""), (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/change-password", {"method": "password", "old_password": "NovaPass123", "new_password": "short1"}, cookie=main_cookie)
        check("旧密码改密：新密码太短被拒绝", st == 400 and "8 位" in d.get("error", ""), (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/change-password", {"method": "password", "old_password": "NovaPass123", "new_password": "NovaPass123"}, cookie=main_cookie)
        check("旧密码改密：新旧相同被拒绝", st == 400 and "相同" in d.get("error", ""), (st, d))
        st, d, h = call(BASE, "POST", "/api/auth/change-password", {"method": "password", "old_password": "NovaPass123", "new_password": "NovaPass456"}, cookie=main_cookie)
        new_cookie, _, _ = extract_cookie(h)
        check("旧密码改密成功并换发 Cookie", st == 200 and bool(new_cookie) and d.get("account", {}).get("username") == "新名字", (st, d))
        old_main_cookie = main_cookie
        main_cookie = new_cookie
        st, _, _ = call(BASE, "GET", "/api/state", cookie=old_main_cookie)
        check("旧密码改密后旧 Cookie 失效", st == 401, st)
        st, _, _ = call(BASE, "GET", "/api/state", cookie=token2)
        check("旧密码改密后其他会话 Cookie 失效", st == 401, st)
        st, d, _ = call(BASE, "POST", "/api/auth/login", {"password": "NovaPass123"})
        check("旧密码改密后旧密码不能登录", st == 401, (st, d))
        st, d, h = call(BASE, "POST", "/api/auth/login", {"password": "NovaPass456"})
        token3, _, _ = extract_cookie(h)
        check("旧密码改密后新密码可登录", st == 200 and bool(token3), (st, d))

        # ---------------- 改密：邮箱验证码 ----------------
        st, d, _ = call(BASE, "POST", "/api/auth/change-password/send-code", {"channel": "email"}, cookie=main_cookie)
        email_code = d.get("dev_code", "")
        check("改密邮箱验证码：发送成功并返回开发模式验证码", st == 200 and len(email_code) == 6 and "***@example.com" in d.get("masked", ""), (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/change-password", {"method": "email", "code": "000000" if email_code != "000000" else "111111", "new_password": "NovaPass789"}, cookie=main_cookie)
        check("改密邮箱验证码：错误验证码被拒绝", st == 400 and "验证码" in d.get("error", ""), (st, d))
        st, d, h = call(BASE, "POST", "/api/auth/change-password", {"method": "email", "code": email_code, "new_password": "NovaPass789"}, cookie=main_cookie)
        new_cookie, _, _ = extract_cookie(h)
        check("改密邮箱验证码：正确验证码改密成功", st == 200 and bool(new_cookie), (st, d))
        main_cookie = new_cookie
        st, d, _ = call(BASE, "POST", "/api/auth/change-password", {"method": "email", "code": email_code, "new_password": "NovaPass999"}, cookie=main_cookie)
        check("改密邮箱验证码：验证码一次性", st == 400, (st, d))

        # ---------------- 改密：手机验证码 ----------------
        st, d, _ = call(BASE, "POST", "/api/auth/change-password/send-code", {"channel": "phone"}, cookie=main_cookie)
        phone_code = d.get("dev_code", "")
        check("改密短信验证码：发送成功并脱敏手机号", st == 200 and len(phone_code) == 6 and d.get("masked") == "138****8000", (st, d))
        st, d, h = call(BASE, "POST", "/api/auth/change-password", {"method": "phone", "code": phone_code, "new_password": "NovaPass000"}, cookie=main_cookie)
        new_cookie, _, _ = extract_cookie(h)
        check("改密短信验证码：正确验证码改密成功", st == 200 and bool(new_cookie), (st, d))
        main_cookie = new_cookie

        # 未配置真实通道时的提示（开发验证码关闭）
        os.environ.pop("NOVA_AUTH_DEV_CODES", None)
        st, d, _ = call(BASE, "GET", "/api/auth/status", cookie=main_cookie)
        check("关闭开发验证码后 mail_configured=false", st == 200 and d.get("mail_configured") is False and d.get("sms_configured") is False, (d.get("mail_configured"), d.get("sms_configured")))
        st, d, _ = call(BASE, "POST", "/api/auth/change-password/send-code", {"channel": "email"}, cookie=main_cookie)
        check("未配置 SMTP 时邮箱验证码给出中文配置提示", st == 400 and "邮件服务未配置" in d.get("error", "") and "auth_mail.json" in d.get("error", ""), (st, d))
        os.environ["NOVA_AUTH_DEV_CODES"] = "1"

        # ---------------- 忘记密码：邮箱重置 ----------------
        st, d, _ = call(BASE, "POST", "/api/auth/forgot/send-code", {"channel": "email"})
        reset_code = d.get("dev_code", "")
        check("忘记密码：未登录可发送邮箱验证码", st == 200 and len(reset_code) == 6 and d.get("masked") == "te***@example.com", (st, d))
        st, d, h = call(BASE, "POST", "/api/auth/forgot/send-code", {"channel": "email"})
        check("忘记密码：验证码 45 秒冷却", st == 429 and d.get("error") and "秒" in d.get("error", "") and h.get("retry-after"), (st, d, h.get("retry-after")))
        st, d, _ = call(BASE, "POST", "/api/auth/forgot/reset", {"channel": "email", "code": "000000" if reset_code != "000000" else "111111", "new_password": "ResetPass123"})
        check("忘记密码：错误验证码被拒绝", st == 400 and "验证码" in d.get("error", ""), (st, d))
        st, d, h = call(BASE, "POST", "/api/auth/forgot/reset", {"channel": "email", "code": reset_code, "new_password": "ResetPass123"})
        ctoken, cmax, raw = extract_cookie(h)
        check("忘记密码：邮箱验证码重置成功并清理 Cookie", st == 200 and d.get("ok") and cmax == 0 and not ctoken, (st, d, raw))
        st, _, _ = call(BASE, "GET", "/api/state", cookie=main_cookie)
        check("忘记密码重置后旧会话 Cookie 失效", st == 401, st)
        st, _, _ = call(BASE, "POST", "/api/auth/login", {"password": "NovaPass000"})
        check("忘记密码重置后旧密码不能登录", st == 401, st)
        st, d, h = call(BASE, "POST", "/api/auth/login", {"password": "ResetPass123"})
        main_cookie, _, _ = extract_cookie(h)
        check("忘记密码重置后新密码可登录", st == 200 and bool(main_cookie), (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/forgot/reset", {"channel": "email", "code": reset_code, "new_password": "ResetPass456"})
        check("忘记密码：验证码不可复用", st == 400, (st, d))

        # ---------------- 忘记密码：短信重置（可选通道，已绑定手机号） ----------------
        st, d, _ = call(BASE, "POST", "/api/auth/forgot/send-code", {"channel": "phone"})
        sms_code = d.get("dev_code", "")
        check("忘记密码：短信验证码发送成功", st == 200 and len(sms_code) == 6 and d.get("masked") == "138****8000", (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/forgot/reset", {"channel": "phone", "code": sms_code, "new_password": "ResetPass456"})
        check("忘记密码：短信验证码重置成功", st == 200 and d.get("ok"), (st, d))
        st, d, h = call(BASE, "POST", "/api/auth/login", {"password": "ResetPass456"})
        main_cookie, _, _ = extract_cookie(h)
        check("短信重置后新密码可登录", st == 200 and bool(main_cookie), (st, d))

        # ---------------- 退出登录与会话吊销 ----------------
        saved_cookie = main_cookie
        st, d, h = call(BASE, "POST", "/api/auth/logout", cookie=saved_cookie)
        ctoken, cmax, _ = extract_cookie(h)
        check("退出登录成功并清除 Cookie", st == 200 and cmax == 0 and not ctoken, (st, d, cmax))
        st, _, _ = call(BASE, "GET", "/api/state", cookie=saved_cookie)
        check("退出登录后旧 Cookie 失效", st == 401, st)
        st, d, h = call(BASE, "POST", "/api/auth/login", {"password": "ResetPass456"})
        main_cookie, _, _ = extract_cookie(h)
        check("退出后可重新登录", st == 200 and bool(main_cookie), (st, d))

        # ---------------- 解绑手机号后的限制 ----------------
        st, d, _ = call(BASE, "POST", "/api/auth/update-profile", {"phone": ""}, cookie=main_cookie)
        check("可以清空手机号", st == 200 and d.get("account", {}).get("phone") == "", (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/forgot/send-code", {"channel": "phone"})
        check("未绑定手机号不能发短信验证码", st == 400 and "尚未绑定手机号" in d.get("error", ""), (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/change-password/send-code", {"channel": "phone"}, cookie=main_cookie)
        check("改密短信：未绑定手机号被拒绝", st == 400 and "尚未绑定手机号" in d.get("error", ""), (st, d))

        # ---------------- 登录失败限流 ----------------
        for _ in range(4):
            st, d, _ = call(BASE, "POST", "/api/auth/login", {"password": "WrongPass000"})
        check("连续 4 次错误密码仍返回 401", st == 401, (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/login", {"password": "WrongPass000"})
        check("第 5 次错误密码触发 60 秒锁定", st == 429 and "锁定" in d.get("error", ""), (st, d))
        st, d, _ = call(BASE, "POST", "/api/auth/login", {"password": "ResetPass456"})
        check("锁定期内即使密码正确也被拒绝", st == 429, (st, d))
        # 直接跳过锁定等待，验证锁定后可恢复
        srv.auth._login_locked_until = time.time() - 1
        st, d, h = call(BASE, "POST", "/api/auth/login", {"password": "ResetPass456"})
        main_cookie, _, _ = extract_cookie(h)
        check("锁定结束后正确密码可登录", st == 200 and bool(main_cookie), (st, d))

        # ---------------- 无 Windows 密码时的会话策略（单元） ----------------
        pwless_dir = TEST_DATA / "_pwless_unit"
        pwless = auth_mod.AuthService(pwless_dir, windows={"user": "无密用户", "domain": "PC", "sid": "S-1-5-21-9-9-9-1002", "account_id": "win-pwless", "passwordless": True})
        acc, tok, persistent, max_age = pwless.setup({"username": "无密用户", "email": "p@example.com", "password": "PwlessPass1"})
        check("无 Windows 密码：建号仍强制设置 AI Assistant 密码", bool(tok) and acc.get("windows_passwordless") is True)
        check("无 Windows 密码：会话 Cookie 不持久（关闭窗口/重启需再输密码）", persistent is False and max_age is None, (persistent, max_age))
        payload = json.loads(auth_mod._b64d(tok.split(".", 1)[0]).decode("utf-8"))
        check("无 Windows 密码：会话有效期为 12 小时", 11 * 3600 <= payload["exp"] - payload["iat"] <= 13 * 3600 and payload.get("auto") is False, payload)
        st = pwless.status(None)
        check("无 Windows 密码：status.windows.passwordless=true", st["windows"].get("passwordless") is True and st["windows"].get("account_id") == "win-pwless", st)

        # ---------------- 多 Windows 账号隔离 + 旧数据迁移（子进程） ----------------
        iso_base = ISO_BASE
        (iso_base / "chats").mkdir(parents=True, exist_ok=True)
        (iso_base / "settings.json").write_text(json.dumps({"old": True}), encoding="utf-8")
        (iso_base / "chats" / "c1.json").write_text(json.dumps({"id": "c1"}), encoding="utf-8")
        (iso_base / "port.txt").write_text("8765", encoding="utf-8")
        child_code = (
            "import json, os, sys; sys.path.insert(0, r'%s'); "
            "from nova import paths; paths.ensure_dirs(); "
            "print(json.dumps({'data_dir': str(paths.DATA_DIR), 'account_id': paths.CURRENT_ACCOUNT_ID, "
            "'has_settings': (paths.DATA_DIR/'settings.json').exists(), "
            "'has_chat': (paths.CHATS_DIR/'c1.json').exists()}))" % str(ROOT)
        )
        env_a = {**os.environ, "NOVA_WIN_SID": "S-1-5-21-555-555-555-2001", "NOVA_WIN_USER": "用户A", "NOVA_WIN_HAS_PASSWORD": "1", "NOVA_SKIP_ACL": "1", "NOVA_BASE_DATA_DIR": str(iso_base)}
        env_a.pop("NOVA_DATA_DIR", None)
        env_b = {**env_a, "NOVA_WIN_SID": "S-1-5-21-555-555-555-2002", "NOVA_WIN_USER": "用户B"}
        env_b.pop("NOVA_DATA_DIR", None)
        ra = subprocess.run([sys.executable, "-c", child_code], env=env_a, capture_output=True, text=True, timeout=30)
        rb = subprocess.run([sys.executable, "-c", child_code], env=env_b, capture_output=True, text=True, timeout=30)
        ja = json.loads(ra.stdout.strip().splitlines()[-1]) if ra.returncode == 0 and ra.stdout.strip() else {}
        jb = json.loads(rb.stdout.strip().splitlines()[-1]) if rb.returncode == 0 and rb.stdout.strip() else {}
        check("子进程 A 启动并迁入旧数据", ra.returncode == 0 and ja.get("has_settings") and ja.get("has_chat"), (ra.returncode, ra.stdout, ra.stderr))
        check("子进程 B 启动成功且看不到 A 的数据", rb.returncode == 0 and jb.get("has_settings") is False and jb.get("has_chat") is False, (rb.returncode, rb.stdout, rb.stderr))
        check("两个 Windows 账号的数据目录不同且在 accounts 下", ja.get("data_dir") and jb.get("data_dir") and ja["data_dir"] != jb["data_dir"] and "accounts" in ja["data_dir"] and ja["account_id"] != jb["account_id"], (ja, jb))
        check("旧数据已从根目录迁走且旧全局 port.txt 被清理", not (iso_base / "settings.json").exists() and not (iso_base / "chats").exists() and not (iso_base / "port.txt").exists())
        check("迁移后 A 的账号目录隔离完成", (Path(ja["data_dir"]) / "settings.json").exists() and (Path(jb["data_dir"])).exists())

        # ---------------- 验证码错误次数上限（单元） ----------------
        pwless.send_code("email", "change_password")
        for _ in range(5):
            try:
                pwless._verify_code_unlocked("email", "change_password", "000000")
            except auth_mod.AuthError:
                pass
        try:
            pwless._verify_code_unlocked("email", "change_password", pwless._codes.get(("email", "change_password"), {}).get("code", "x"))
            check("验证码 5 次错误后作废", False, "未抛错")
        except auth_mod.AuthError as e:
            check("验证码 5 次错误后作废", "请先获取验证码" in str(e) or "次数过多" in str(e), str(e))

    finally:
        try:
            srv.shutdown_event.set()
            srv.shutdown()
            srv.server_close()
        except Exception:
            pass
        for p in (TEST_DATA, ISO_BASE):
            try:
                if p.exists():
                    shutil.rmtree(p)
            except Exception:
                pass

    print(f"\n==== 认证测试结果：{len(PASS)} 通过，{len(FAIL)} 失败 ====")
    if FAIL:
        print("失败项：", "; ".join(FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())