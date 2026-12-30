"""安全边界：禁止提权（管理员及以上权限）、确认模式下的危险操作识别。"""
from __future__ import annotations

import ctypes
import os
import re
from pathlib import Path

# --------------------------------------------------------------------------- #
# 进程权限
# --------------------------------------------------------------------------- #
def is_admin() -> bool:
    try:
        if os.name == "nt":
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        if hasattr(os, "geteuid"):
            return os.geteuid() == 0
    except Exception:
        pass
    return False


# --------------------------------------------------------------------------- #
# 硬拦截：任何试图获取 / 使用管理员及以上权限的命令
# --------------------------------------------------------------------------- #
_ADMIN_BLOCKS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"(?i)(^|[;&|`\n\r]\s*|\s)runas(\.exe)?\s"), "runas 提权"),
    (re.compile(r"(?i)-verb\s+['\"]?runas\b"), "Start-Process -Verb RunAs（UAC 提权）"),
    (re.compile(r"(?i)\b(gsudo|sudo)\b"), "sudo/gsudo 类提权"),
    (re.compile(r"(?i)schtasks(\.exe)?\b[^\r\n]*?/ru\s+['\"]?(system|nt authority\\system|administrators|builtin\\administrators)"), "以 SYSTEM/管理员身份创建计划任务"),
    (re.compile(r"(?i)schtasks(\.exe)?\b[^\r\n]*?/rl\s+highest"), "创建最高权限计划任务"),
    (re.compile(r"(?i)\bregister-scheduledtask\b[^\r\n]*?-(user|principal)\b[^\r\n]*?(system|administrators)", ), "注册 SYSTEM 计划任务"),
    (re.compile(r"(?i)\bnet\s+localgroup\s+administrators\b"), "修改管理员组成员"),
    (re.compile(r"(?i)\badd-localgroupmember\b"), "修改管理员组成员"),
    (re.compile(r"(?i)\bsc(\.exe)?\s+(create|config|delete|failure)\b"), "修改 Windows 服务"),
    (re.compile(r"(?i)\b(new|set|remove|restart|stop|suspend|resume)-service\b"), "管理 Windows 服务"),
    (re.compile(r"(?i)\breg(\.exe)?\s+(add|delete|import|restore|load|unload)\b[^\r\n]*(hklm|hkey_local_machine|hkcr|hkey_classes_root|hkey_users|hku:|\bhku\\)"), "修改系统级注册表（HKLM/HKCR/HKU）"),
    (re.compile(r"(?i)\b(set|new|remove)-(itemproperty|item)\b[^\r\n]*['\"]?(hklm:|hkey_local_machine:|hkcr:|hkey_classes_root:|hku:|\bhkcr\\|\bhklm\\)"), "修改系统级注册表"),
    (re.compile(r"(?i)\b(bcdedit|diskpart|vssadmin|wbadmin|bootrec|takeown)\b"), "系统级磁盘/引导/备份管理工具"),
    (re.compile(r"(?i)\bset-mppreference\b|\badd-mppreference\b|\bdisableantispyware\b|\bdisablebehaviormonitoring\b"), "修改 Microsoft Defender 配置"),
    (re.compile(r"(?i)\b(enable|disable)-windowsoptionalfeature\b"), "启用/禁用 Windows 功能"),
    (re.compile(r"(?i)\b(net\s+user\s+\S+\s+/add|new-localuser|set-localuser|remove-localuser|enable-localuser|disable-localuser)\b"), "管理系统账户"),
    (re.compile(r"(?i)\bschtasks\b[^\r\n]*?/create\b[^\r\n]*?/ru\s+['\"]?system"), "注册 SYSTEM 计划任务"),
    # macOS 系统级配置 / 账户安全
    (re.compile(r"(?i)\blaunchctl\s+(load|unload|bootstrap|bootout|enable|disable|kickstart|submit)\b"), "修改 macOS 系统服务"),
    (re.compile(r"(?i)\bcsrutil\s+(disable|authenticated-root)\b"), "修改 macOS 系统完整性保护"),
    (re.compile(r"(?i)\bspctl\s+--master-disable\b"), "关闭 macOS Gatekeeper"),
    (re.compile(r"(?i)\bnvram\s+(-[cd]|boot-args)\b"), "修改 macOS 启动参数"),
    (re.compile(r"(?i)\bdiskutil\s+(erase\w*|partition\w*|reformat\w*|secureErase\w*|zeroDisk|randomDisk|apfs\s+deleteContainer)\b"), "磁盘格式化/擦除"),
    (re.compile(r"(?i)\bdscl\b[^\r\n]*?-passwd\b"), "修改 macOS 账户密码"),
    (re.compile(r"(?i)\bsystemsetup\b[^\r\n]*?-(createuser|deleteuser|adminUser|autologin)\b"), "修改 macOS 系统账户设置"),
    # Linux 系统级配置 / 账户安全
    (re.compile(r"(?i)\bsystemctl\s+(start|stop|restart|reload|enable|disable|mask|unmask|daemon-reload)\b"), "修改 Linux 系统服务"),
    (re.compile(r"(?i)\b(mount|umount|swapon|swapoff)\b"), "挂载/卸载文件系统或交换分区"),
    (re.compile(r"(?i)\b(usermod|useradd|userdel|groupadd|groupdel|visudo|chpasswd)\b"), "管理系统账户/权限"),
    (re.compile(r"(?i)\b(apt|apt-get|dnf|yum|pacman|zypper)\s+(install|remove|purge|upgrade|update)\b"), "安装/卸载系统级软件包"),
]


def check_admin_escalation(command: str) -> str | None:
    """若命令试图提权/修改系统级配置，返回拦截原因；否则 None。"""
    for pat, reason in _ADMIN_BLOCKS:
        if pat.search(command or ""):
            return reason
    return None


# --------------------------------------------------------------------------- #
# 确认模式：需要用户点“允许”的操作
# --------------------------------------------------------------------------- #
DANGER_SHELL: list[tuple[re.Pattern, str]] = [
    (re.compile(r"(?i)\b(remove-item|ri|rm|del|erase|rd|rmdir)\b"), "删除文件/目录"),
    (re.compile(r"(?i)\b(format|format-volume|clear-disk|initialize-disk|diskpart)\b"), "磁盘格式化/清理"),
    (re.compile(r"(?i)\b(shutdown|restart-computer|stop-computer|logoff)\b"), "关机/重启/注销"),
    (re.compile(r"(?i)\b(stop-process|taskkill)\b"), "结束进程"),
    (re.compile(r"(?i)\breg(\.exe)?\s+(delete|add)\b"), "修改注册表"),
    (re.compile(r"(?i)\b(curl|wget|invoke-webrequest|iwr|irm)\b[^\r\n]*\|\s*(iex|invoke-expression|bash|sh|cmd|powershell)"), "下载并执行外部脚本"),
    (re.compile(r"(?i)\b(iex|invoke-expression)\b"), "执行动态脚本"),
    (re.compile(r"(?i)\b(remove-itemproperty|set-itemproperty|new-itemproperty)\b[^\r\n]*(currentversion\\run|\\runonce)"), "修改开机自启动项"),
    (re.compile(r"(?i)\b(cipher\s+/w|cleanmgr|clear-recyclebin)\b"), "擦除磁盘/清空回收站"),
    (re.compile(r"(?i)\b(killall|pkill)\b|\bkill\s+-9\b"), "强制结束进程"),
    (re.compile(r"(?i)\b(diskutil\s+(erase\w*|partition\w*|reformat\w*|secureErase\w*)|mkfs|dd\s+if=)\b"), "磁盘格式化/擦除"),
]


def _outside_workspace(path_str: str, workspace: Path) -> bool:
    try:
        p = Path(os.path.expandvars(os.path.expanduser(str(path_str)))).resolve()
        p.relative_to(workspace.resolve())
        return False
    except Exception:
        return True


def needs_approval(tool_name: str, args: dict, settings: dict, workspace: Path) -> tuple[bool, str]:
    """确认模式下判断工具调用是否需要用户确认。返回 (需要?, 原因)。"""
    if settings.get("approval_mode") != "confirm":
        return False, ""
    args = args or {}
    if tool_name == "shell":
        cmd = str(args.get("command", ""))
        for pat, reason in DANGER_SHELL:
            if pat.search(cmd):
                return True, reason
        return False, ""
    if tool_name == "file_op":
        action = str(args.get("action", ""))
        if action == "delete":
            return True, "删除文件或目录"
        if action == "move":
            return True, "移动文件或目录"
        return False, ""
    if tool_name in ("write_file", "edit_file"):
        if _outside_workspace(str(args.get("path", "")), workspace):
            return True, "修改工作目录之外的文件"
        return False, ""
    return False, ""