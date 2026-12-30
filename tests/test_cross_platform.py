"""跨平台自测：身份识别、密码策略、AES-GCM 本机加密、zsh/PowerShell 终端、macOS 安全拦截。

可在 Windows / macOS 直接运行：
  python tests/test_cross_platform.py
"""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="ai-assistant-xplat-"))
os.environ["NOVA_DATA_DIR"] = str(TMP)
os.environ["NOVA_SKIP_ACL"] = "1"
os.environ["NOVA_DISABLE_AUTH"] = "1"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import nova.win_account as wa  # noqa: E402
from nova import safety  # noqa: E402
from nova.plugins import _shell_quote  # noqa: E402
import nova.tools as T  # noqa: E402
from nova.tools.shell_tool import run_shell  # noqa: E402

PASS = 0
FAIL = 0


def check(name: str, cond: bool, detail: object = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"[PASS] {name}")
    else:
        FAIL += 1
        print(f"[FAIL] {name}  ->  {detail}")


def main() -> int:
    # 1. 环境变量模拟账号（跨平台稳定标识）
    saved = {k: os.environ.get(k) for k in ("NOVA_WIN_USER", "NOVA_WIN_DOMAIN", "NOVA_WIN_SID", "NOVA_WIN_HAS_PASSWORD")}
    try:
        os.environ["NOVA_WIN_USER"] = "alice"
        os.environ["NOVA_WIN_DOMAIN"] = "MacBook"
        os.environ["NOVA_WIN_SID"] = "mac:501:AAAA-BBBB"
        os.environ["NOVA_WIN_HAS_PASSWORD"] = "0"
        wa.windows_identity.cache_clear()
        ident = wa.windows_identity()
        expected = "win-" + hashlib.sha256(b"mac:501:AAAA-BBBB").hexdigest()[:16]
        check("模拟账号 account_id 前缀与摘要稳定", ident["account_id"] == expected, ident)
        check("NOVA_WIN_HAS_PASSWORD=0 强制每次输入密码", ident["passwordless"] is True, ident)
        check("身份信息包含 platform 字段", ident.get("platform") in ("windows", "macos", "linux"), ident)

        os.environ["NOVA_WIN_HAS_PASSWORD"] = "1"
        wa.windows_identity.cache_clear()
        check("NOVA_WIN_HAS_PASSWORD=1 可保持登录", wa.windows_identity()["passwordless"] is False)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        wa.windows_identity.cache_clear()

    # 2. 当前平台默认身份策略
    cur = wa.windows_identity()
    if sys.platform == "darwin":
        check("macOS 默认识别为 macos 平台", cur["platform"] == "macos", cur)
        check("macOS 默认按无系统密码保守策略", cur["passwordless"] is True, cur)
        check("macOS 账号标识包含 GeneratedUID 或用户名", str(cur["sid"]).startswith("mac:"), cur)
    elif os.name == "nt":
        check("Windows 默认识别为 windows 平台", cur["platform"] == "windows", cur)
        check("Windows SID 形如 S-1-...", str(cur["sid"]).startswith("S-1-"), cur)
    else:
        check("Linux 平台字段为 linux", cur["platform"] == "linux", cur)

    # 3. API Key 加密保存（按模块导入，确保读取上面的环境变量）
    from nova import paths, store
    plain = "sk-cross-platform-secret-9876"
    enc1 = store.dpapi_encrypt(plain)
    enc2 = store.dpapi_encrypt(plain)
    prefix = "dpapi:" if os.name == "nt" else "enc:"
    check("密文带平台前缀且不含明文", enc1.startswith(prefix) and plain not in enc1, enc1[:24])
    check("两次加密结果不同（随机 IV/盐）", enc1 != enc2)
    check("密文可正确解密", store.dpapi_decrypt(enc1) == plain)
    if os.name != "nt":
        keyfile = paths.DATA_DIR / ".secret.key"
        mode = keyfile.stat().st_mode & 0o777
        check("非 Windows 本机密钥文件权限为 600", keyfile.exists() and mode == 0o600, oct(mode))

    # 4. 终端工具实测
    ws = TMP / "workspace"
    ws.mkdir(parents=True, exist_ok=True)
    ctx = T.ToolContext(settings={}, workspace=ws, chat_id="xplat", data_dir=paths.DATA_DIR)
    res = run_shell({"command": "echo cross-platform-ok"}, ctx)
    check("终端工具可执行 echo 并返回输出", (not res.is_error) and "cross-platform-ok" in res.text, res.text)

    # 5. 终端命令占位符安全引用
    if os.name == "nt":
        q = _shell_quote("a b'c", {"type": "string"})
        check("Windows 插件占位符用 PowerShell 单引号转义", q == "'a b''c'", q)
        check("Windows 插件布尔值输出 $true", _shell_quote(True, {"type": "boolean"}) == "$true")
    else:
        q = _shell_quote("a b'c; rm -rf /", {"type": "string"})
        check("macOS/Linux 插件占位符用 shlex 安全引用", q.startswith("'") and q.endswith("'") and "'; rm" not in q, q)
        check("macOS/Linux 插件布尔值输出 true/false", _shell_quote(True, {"type": "boolean"}) == "true")

    # 6. 提权与系统级修改拦截
    blocked = safety.check_admin_escalation("sudo rm -rf /tmp/x")
    check("sudo 提权命令被硬拦截", bool(blocked), blocked)
    if sys.platform == "darwin":
        check("launchctl 系统服务修改被拦截", bool(safety.check_admin_escalation("launchctl bootstrap system /Library/LaunchDaemons/x.plist")))
        check("csrutil disable 被拦截", bool(safety.check_admin_escalation("csrutil disable")))
        check("diskutil eraseDisk 被拦截", bool(safety.check_admin_escalation("diskutil eraseDisk APFS x disk2")))
        names = {s.name for s in T.TOOL_SPECS}
        expected_tools = {
            "shell", "read_file", "write_file", "edit_file", "list_dir", "find_files",
            "file_op", "computer", "web_fetch", "web_search", "system_info",
        }
        check("macOS 工具注册表包含全部基础工具", expected_tools <= names, names)
        comp = next((s for s in T.TOOL_SPECS if s.name == "computer"), None)
        acts = comp.parameters["properties"]["action"]["enum"] if comp else []
        check(
            "macOS computer 动作裁剪为 7 项",
            acts == ["screenshot", "type", "key", "wait", "launch", "clipboard_get", "clipboard_set"],
            acts,
        )
        check("macOS computer 描述标注首版范围", comp is not None and "首版 macOS 支持" in comp.description)

    # 7. 数据目录隔离结构
    check("NOVA_DATA_DIR 模式直接使用指定目录", paths.DATA_DIR == TMP.resolve(), paths.DATA_DIR)
    old_frozen = paths.IS_FROZEN
    try:
        paths.IS_FROZEN = True
        frozen_base = paths._default_base_data_dir()
    finally:
        paths.IS_FROZEN = old_frozen
    if sys.platform == "darwin":
        check("macOS 冻结数据目录指向 Application Support", str(frozen_base).endswith("Library/Application Support/AI Assistant"), frozen_base)
    elif os.name == "nt":
        check("Windows 冻结数据目录指向 LocalAppData", frozen_base.name == "AI Assistant" and "AppData" in str(frozen_base), frozen_base)
    else:
        check("Linux 冻结数据目录指向 XDG 数据目录", frozen_base.name == "AI Assistant", frozen_base)

    print(f"\n==== 跨平台测试结果：{PASS} 通过，{FAIL} 失败 ====")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    try:
        code = main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(code)
