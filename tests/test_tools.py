"""工具层实测：shell、文件、截屏、剪贴板、窗口、系统信息、安全拦截。"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
_TMP_DATA = Path(tempfile.mkdtemp(prefix="ai-assistant-tools-test-"))
os.environ["NOVA_DATA_DIR"] = str(_TMP_DATA)

from nova import safety  # noqa: E402
from nova.tools import ToolContext, execute_tool  # noqa: E402
from nova.tools import computer_tool  # noqa: E402
from nova.tools.system_tools import collect_system_info  # noqa: E402

PASS, FAIL = [], []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        PASS.append(name)
        print(f"[PASS] {name}")
    else:
        FAIL.append(name)
        print(f"[FAIL] {name} :: {detail[:500]}")


def main() -> int:
    ws = _TMP_DATA / "tmp" / "test_workspace"
    if ws.exists():
        shutil.rmtree(ws)
    ws.mkdir(parents=True)
    ctx = ToolContext(settings={"screenshot_max_side": 1600, "permissions": {"files": True, "shell": True, "computer": True, "network": True}}, workspace=ws, chat_id="test")

    # ---------- shell ----------
    r = execute_tool("shell", {"command": "Write-Output '你好 AI Assistant ✔'; Write-Output (1+1)"}, ctx)
    check("shell 中文输出与 UTF-8", (not r.is_error) and "你好 AI Assistant ✔" in r.text and "\n2" in r.text, r.text)

    r = execute_tool("shell", {"command": "Write-Error 'boom'; exit 7"}, ctx)
    check("shell 退出码与 stderr", r.is_error and "退出码 7" in r.text and "boom" in r.text, r.text)

    r = execute_tool("shell", {"command": "Start-Sleep -Seconds 8", "timeout": 1}, ctx)
    check("shell 超时强杀", r.is_error and "超时" in r.text, r.text)

    r = execute_tool("shell", {"command": "Start-Process notepad -Verb RunAs"}, ctx)
    check("shell 拦截 RunAs 提权", r.is_error and "已拦截" in r.text, r.text)

    r = execute_tool("shell", {"command": "reg add HKLM\\Software\\AIAssistantTest /v a /d 1 /f"}, ctx)
    check("shell 拦截 HKLM 注册表写入", r.is_error and "已拦截" in r.text, r.text)

    r = execute_tool("shell", {"command": "Set-Location C:\\Windows; (Get-Location).Path"}, ctx)
    check("shell cwd 参数生效", (not r.is_error) and "C:\\Windows" in r.text, r.text)

    # ---------- 文件 ----------
    r = execute_tool("write_file", {"path": "sub/hello.txt", "content": "第一行\n第二行 hello\n第三行\n"}, ctx)
    p = ws / "sub" / "hello.txt"
    check("write_file 创建文件", (not r.is_error) and p.exists() and p.read_text(encoding="utf-8").startswith("第一行"), r.text + r.text)

    r = execute_tool("read_file", {"path": "sub/hello.txt"}, ctx)
    check("read_file 带行号读取", "1→第一行" in r.text and "第二行 hello" in r.text, r.text)

    r = execute_tool("edit_file", {"path": "sub/hello.txt", "old_string": "第二行 hello", "new_string": "第二行 edited"}, ctx)
    check("edit_file 精确替换", (not r.is_error) and "第二行 edited" in p.read_text(encoding="utf-8"), r.text)

    r = execute_tool("edit_file", {"path": "sub/hello.txt", "old_string": "不存在的内容", "new_string": "x"}, ctx)
    check("edit_file 未匹配报错", r.is_error and "没有找到" in r.text, r.text)

    r = execute_tool("list_dir", {"path": "."}, ctx)
    check("list_dir 递归列表", "sub/" in r.text and "hello.txt" in r.text, r.text)

    r = execute_tool("find_files", {"path": ".", "content": "edited"}, ctx)
    check("find_files 内容搜索", "hello.txt:2" in r.text, r.text)

    r = execute_tool("file_op", {"action": "copy", "src": "sub/hello.txt", "dst": "sub/copy.txt"}, ctx)
    check("file_op 复制", (not r.is_error) and (ws / "sub" / "copy.txt").exists(), r.text)
    r = execute_tool("file_op", {"action": "delete", "src": "sub/copy.txt"}, ctx)
    check("file_op 删除文件", (not r.is_error) and not (ws / "sub" / "copy.txt").exists(), r.text)
    r = execute_tool("file_op", {"action": "info", "src": "sub/hello.txt"}, ctx)
    check("file_op 信息", "hello.txt" in r.text and "文件" in r.text, r.text)

    # ---------- 安全拦截函数 ----------
    check("提权检测: 正常命令放行", safety.check_admin_escalation("Get-ChildItem -Recurse") is None)
    check("提权检测: runas 拦截", safety.check_admin_escalation("runas /user:Administrator cmd") is not None)
    check("提权检测: net localgroup 拦截", safety.check_admin_escalation("net localgroup administrators bob /add") is not None)
    check("提权检测: sc create 拦截", safety.check_admin_escalation("sc.exe create evil binPath= c:\\x.exe") is not None)
    check("提权检测: schtasks SYSTEM 拦截", safety.check_admin_escalation("schtasks /create /tn x /tr c:\\x.exe /sc onlogon /ru SYSTEM") is not None)
    check("确认模式: 删除需要审批", safety.needs_approval("file_op", {"action": "delete", "src": "x"}, {"approval_mode": "confirm"}, ws)[0])
    check("确认模式: 默认不拦截 shell 读取", not safety.needs_approval("shell", {"command": "Get-Content a.txt"}, {"approval_mode": "confirm"}, ws)[0])
    check("确认模式: 危险 shell 需要审批", safety.needs_approval("shell", {"command": "Remove-Item -Recurse C:\\tmp\\x"}, {"approval_mode": "confirm"}, ws)[0])
    check("自动模式: 不需要审批", not safety.needs_approval("shell", {"command": "Remove-Item x"}, {"approval_mode": "auto"}, ws)[0])

    # ---------- 截屏 ----------
    t0 = time.time()
    r = execute_tool("computer", {"action": "screenshot"}, ctx)
    check("computer screenshot 返回图片", (not r.is_error) and bool(r.image) and (_TMP_DATA / r.image).exists(), r.text)
    if r.image:
        from PIL import Image
        with Image.open(_TMP_DATA / r.image) as im:
            size = im.size
        check("screenshot 分辨率不超过 1600", max(size) <= 1600 and size[0] > 400, f"{size}")
        print("   screenshot:", size, f"{time.time() - t0:.2f}s", "|", r.text.splitlines()[0])

    # ---------- 窗口 ----------
    r = execute_tool("computer", {"action": "list_windows"}, ctx)
    check("computer list_windows", (not r.is_error) and "PID" in r.text, r.text)

    # ---------- 剪贴板往返（结束后恢复原内容） ----------
    try:
        old = computer_tool.clipboard_get()
    except Exception:
        old = ""
    r1 = execute_tool("computer", {"action": "clipboard_set", "text": "AI Assistant 剪贴板测试 123 🚀"}, ctx)
    r2 = execute_tool("computer", {"action": "clipboard_get"}, ctx)
    check("clipboard set/get Unicode 往返", (not r1.is_error) and "AI Assistant 剪贴板测试 123 🚀" in r2.text, r1.text + " | " + r2.text)
    computer_tool.clipboard_set(old)

    # ---------- 键位解析 ----------
    check("键位解析 ctrl+shift+s", computer_tool._resolve_key_token("s")[0] == ord("S"))
    check("键位解析 enter", computer_tool._resolve_key_token("enter")[0] == 0x0D)
    check("键位解析 符号 ?", computer_tool._resolve_key_token("?")[2] & 1 == 1)

    # ---------- 系统信息 ----------
    r = execute_tool("system_info", {}, ctx)
    check("system_info 包含权限与屏幕", "标准用户" in r.text and "屏幕" in r.text and "工作目录" in r.text, r.text)
    print("----- system_info -----")
    print(r.text)
    print("-----------------------")

    # ---------- 权限拒绝（工具层由 agent 检查，这里验证静态函数） ----------
    from nova.tools import TOOL_BY_NAME, permission_granted
    check("permission_granted 关闭 shell 后拒绝", not permission_granted(TOOL_BY_NAME["shell"], {"permissions": {"shell": False, "files": True, "computer": True, "network": True}}))
    check("permission_granted system_info 始终允许", permission_granted(TOOL_BY_NAME["system_info"], {"permissions": {"shell": False, "files": False, "computer": False, "network": False}}))

    print(f"\n==== 结果：{len(PASS)} 通过，{len(FAIL)} 失败 ====")
    shutil.rmtree(_TMP_DATA, ignore_errors=True)
    if FAIL:
        print("失败项:", FAIL)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())