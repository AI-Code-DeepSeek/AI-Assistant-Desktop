"""终端工具：Windows 使用 PowerShell，macOS/Linux 使用 zsh/bash（标准用户，禁止提权）。"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

from .. import safety
from ..paths import TMP_DIR
from . import ToolContext, ToolResult

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
MAX_OUTPUT = 16000

PREAMBLE = (
    "$ProgressPreference = 'SilentlyContinue'\n"
    "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n"
    "$OutputEncoding = [System.Text.Encoding]::UTF8\n"
    "$ErrorActionPreference = 'Continue'\n"
)

POSIX_PREAMBLE = (
    "export LANG=\"${LANG:-en_US.UTF-8}\"\n"
    "export PYTHONIOENCODING=utf-8\n"
)


def _decode(b: bytes) -> str:
    if not b:
        return ""
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        try:
            return b.decode("gbk")
        except UnicodeDecodeError:
            return b.decode("utf-8", "replace")


def clip_middle(text: str, limit: int = MAX_OUTPUT) -> str:
    if len(text) <= limit:
        return text
    head = limit * 45 // 100
    tail = limit - head - 80
    return text[:head] + f"\n…[中间省略 {len(text) - head - tail} 个字符]…\n" + text[-tail:]


def _powershell_exe() -> str:
    windir = os.environ.get("SystemRoot", r"C:\Windows")
    cand = Path(windir) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if cand.exists():
        return str(cand)
    return shutil.which("powershell") or "powershell.exe"


def _posix_shell_exe() -> str:
    if sys.platform == "darwin":
        for cand in ("/bin/zsh", "/bin/bash", "/bin/sh"):
            if Path(cand).exists():
                return cand
    else:
        # Linux 默认 bash，其次 sh，最后才尝试 zsh
        for cand in ("/bin/bash", "/usr/bin/bash", "/bin/sh"):
            if Path(cand).exists():
                return cand
    return shutil.which("bash") or shutil.which("zsh") or "/bin/sh"


def _kill_tree(proc: subprocess.Popen, posix_session: bool) -> None:
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=10,
            )
        except Exception:
            proc.kill()
        return
    try:
        if posix_session:
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def run_shell(args: dict, ctx: ToolContext) -> ToolResult:
    command = args.get("command", "")
    if not isinstance(command, str) or not command.strip():
        return ToolResult("错误：command 不能为空", is_error=True)

    blocked = safety.check_admin_escalation(command)
    if blocked:
        return ToolResult(
            f"已拦截：该命令涉及「{blocked}」，需要管理员及以上权限。AI Assistant 以标准用户运行，禁止提权或修改系统级配置。"
            "如果任务确实需要管理员权限，请告知用户手动以管理员身份操作。",
            is_error=True,
        )

    cwd_raw = str(args.get("cwd") or "").strip()
    if cwd_raw:
        p = Path(os.path.expandvars(os.path.expanduser(cwd_raw.strip('"'))))
        if not p.is_absolute():
            p = ctx.workspace / p
        cwd = p.resolve()
        if not cwd.exists() or not cwd.is_dir():
            return ToolResult(f"错误：工作目录不存在：{cwd}", is_error=True)
    else:
        cwd = ctx.workspace

    try:
        timeout = float(args.get("timeout") or 60)
    except Exception:
        timeout = 60.0
    timeout = max(1.0, min(600.0, timeout))
    stdin_text = args.get("stdin")
    stdin_bytes = stdin_text.encode("utf-8") if isinstance(stdin_text, str) and stdin_text else None

    TMP_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["NOVA_WORKSPACE"] = str(ctx.workspace)
    env["PYTHONIOENCODING"] = "utf-8"
    posix_session = False

    if os.name == "nt":
        script = TMP_DIR / f"run_{uuid.uuid4().hex[:10]}.ps1"
        # UTF-8 with BOM，Windows PowerShell 5.1 才能正确识别中文脚本
        script.write_bytes(b"\xef\xbb\xbf" + (PREAMBLE + command + "\n").encode("utf-8"))
        exe = _powershell_exe()
        cmd = [exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)]
        popen_kwargs: dict = {"creationflags": CREATE_NO_WINDOW}
    else:
        script = TMP_DIR / f"run_{uuid.uuid4().hex[:10]}.sh"
        script.write_text(POSIX_PREAMBLE + command + "\n", encoding="utf-8")
        exe = _posix_shell_exe()
        cmd = [exe]
        if exe.endswith("zsh"):
            cmd.append("-f")
        cmd.append(str(script))
        popen_kwargs = {"start_new_session": True}
        posix_session = True

    t0 = time.time()
    timed_out = False
    try:
        proc = subprocess.Popen(
            cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            stdin=subprocess.PIPE if stdin_bytes is not None else subprocess.DEVNULL, env=env, **popen_kwargs,
        )
        try:
            out_b, err_b = proc.communicate(input=stdin_bytes, timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_tree(proc, posix_session)
            try:
                out_b, err_b = proc.communicate(timeout=5)
            except Exception:
                out_b, err_b = b"", b""
        rc = proc.returncode
    except Exception as e:
        shell_name = "PowerShell" if os.name == "nt" else "终端 Shell"
        return ToolResult(f"错误：无法启动{shell_name}：{e}", is_error=True)
    finally:
        try:
            script.unlink(missing_ok=True)
        except Exception:
            pass

    elapsed = time.time() - t0
    out = clip_middle(_decode(out_b).strip())
    err = clip_middle(_decode(err_b).strip())

    parts = [f"[退出码 {rc}]（{elapsed:.2f}s，目录 {cwd}）"]
    if timed_out:
        parts.append(f"[超时 {timeout:.0f}s，已强制终止进程树]")
    if out:
        parts.append("--- 标准输出 ---\n" + out)
    if err:
        parts.append("--- 标准错误 ---\n" + err)
    if not out and not err:
        parts.append("（无输出）")
    ok = (rc == 0) and not timed_out
    return ToolResult("\n".join(parts), is_error=not ok)