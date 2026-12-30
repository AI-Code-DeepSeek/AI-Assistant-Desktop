"""集中管理 AI Assistant 的目录路径（按当前电脑账号隔离，便携、可整体备份）。

- 源码运行时：数据保存在项目根目录的 data/ 下，兼容旧版数据迁移。
- 打包运行时：Windows EXE 使用 %LOCALAPPDATA%\\AI Assistant，
  macOS APP 使用 ~/Library/Application Support/AI Assistant。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from .win_account import windows_identity

IS_FROZEN = bool(getattr(sys, "frozen", False))
if IS_FROZEN:
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent)).resolve()
    APP_DIR = Path(sys.executable).resolve().parent
    # Windows onefile：web 解压到 _MEIPASS/web；macOS .app：datas 也可能落在 Contents/Resources/web。
    _web_candidates = [
        RESOURCE_DIR / "web",
        APP_DIR.parent / "Resources" / "web",
        APP_DIR / "web",
    ]
    WEB_DIR = next((p for p in _web_candidates if p.is_dir()), _web_candidates[0])
else:
    APP_DIR = Path(__file__).resolve().parent.parent
    RESOURCE_DIR = APP_DIR
    WEB_DIR = APP_DIR / "web"
ROOT = APP_DIR


def _default_base_data_dir() -> Path:
    if not IS_FROZEN:
        return APP_DIR / "data"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "AI Assistant"
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(local) / "AI Assistant"
    xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / "AI Assistant"


# NOVA_DATA_DIR：测试/单实例覆盖，直接使用该目录（不做多账号拆分）。
# NOVA_BASE_DATA_DIR：自定义基础数据目录，仍按当前电脑账号拆分到 accounts/<account_id>。
CUSTOM_DATA_DIR = bool(os.environ.get("NOVA_DATA_DIR"))
if CUSTOM_DATA_DIR:
    BASE_DATA_DIR = Path(os.environ["NOVA_DATA_DIR"]).resolve()
    _IDENTITY = windows_identity()
    DATA_DIR = BASE_DATA_DIR
    ACCOUNTS_DIR = BASE_DATA_DIR
else:
    BASE_DATA_DIR = Path(os.environ.get("NOVA_BASE_DATA_DIR") or _default_base_data_dir()).resolve()
    _IDENTITY = windows_identity()
    ACCOUNTS_DIR = BASE_DATA_DIR / "accounts"
    DATA_DIR = ACCOUNTS_DIR / _IDENTITY["account_id"]

CURRENT_ACCOUNT_ID = _IDENTITY["account_id"]
CURRENT_PLATFORM = _IDENTITY.get("platform") or ("windows" if os.name == "nt" else ("macos" if sys.platform == "darwin" else "linux"))
CURRENT_WINDOWS_USER = _IDENTITY["user"]
CURRENT_WINDOWS_SID = _IDENTITY["sid"]

CHATS_DIR = DATA_DIR / "chats"
SCREENSHOTS_DIR = DATA_DIR / "screenshots"
UPLOADS_DIR = DATA_DIR / "uploads"
BACKGROUND_DIR = DATA_DIR / "background"
TMP_DIR = DATA_DIR / "tmp"
WORKSPACE_DIR = DATA_DIR / "workspace"
# 保留旧目录名 edge_profile，方便老用户无缝升级；macOS 上也用它存放 Chromium 窗口配置。
EDGE_PROFILE_DIR = DATA_DIR / "edge_profile"
LOG_DIR = DATA_DIR / "logs"
PLUGINS_DIR = DATA_DIR / "plugins"

SETTINGS_FILE = DATA_DIR / "settings.json"
PROVIDERS_FILE = DATA_DIR / "providers.json"
STATE_FILE = DATA_DIR / "state.json"
ACCOUNT_FILE = DATA_DIR / "account.json"
PORT_FILE = DATA_DIR / "port.txt"
LOG_FILE = LOG_DIR / "ai-assistant.log"

_LEGACY_ENTRIES = (
    "settings.json", "providers.json", "state.json",
    "chats", "screenshots", "uploads", "background", "tmp",
    "workspace", "edge_profile", "logs", "plugins",
)

_MIGRATED = False
_ACL_APPLIED = False


def _migrate_legacy() -> None:
    """把旧版单用户 data/ 根目录下的数据迁入当前电脑账号的独立目录。"""
    global _MIGRATED
    if _MIGRATED or CUSTOM_DATA_DIR:
        return
    _MIGRATED = True
    moved = []
    for name in _LEGACY_ENTRIES:
        src = BASE_DATA_DIR / name
        dst = DATA_DIR / name
        if not src.exists() or dst.exists():
            continue
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            moved.append(name)
        except Exception as e:  # 迁移失败不覆盖原数据
            try:
                print(f"[nova.paths] 迁移 {src} 失败：{e}", file=sys.stderr)
            except Exception:
                pass
    # 旧的全局 port.txt 不再使用（避免不同系统用户共用同一服务端口）
    old_port = BASE_DATA_DIR / "port.txt"
    if old_port.exists():
        try:
            old_port.unlink()
        except Exception:
            pass
    if moved:
        try:
            print(f"[nova.paths] 已把旧数据迁入账号目录 {DATA_DIR}: {', '.join(moved)}", file=sys.stderr)
        except Exception:
            pass


def _restrict_account_dir_acl() -> None:
    """在 Windows 上把账号数据目录 ACL 限制为当前用户与 SYSTEM；macOS 上设为 700。"""
    global _ACL_APPLIED
    if _ACL_APPLIED or CUSTOM_DATA_DIR:
        return
    _ACL_APPLIED = True
    if os.name == "nt":
        if os.environ.get("NOVA_SKIP_ACL", "").strip() in ("1", "true", "yes"):
            return
        sid = CURRENT_WINDOWS_SID
        if not sid.startswith("S-"):
            return
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.run(
                [
                    "icacls", str(DATA_DIR),
                    "/inheritance:r",
                    "/grant:r", f"*{sid}:(OI)(CI)F",
                    "/grant:r", "*S-1-5-18:(OI)(CI)F",
                    "/Q",
                ],
                capture_output=True,
                timeout=10,
                creationflags=flags,
            )
        except Exception:
            pass
    else:
        try:
            os.chmod(DATA_DIR, 0o700)
        except Exception:
            pass


def ensure_dirs() -> None:
    _migrate_legacy()
    for d in (DATA_DIR, CHATS_DIR, SCREENSHOTS_DIR, UPLOADS_DIR, BACKGROUND_DIR, TMP_DIR, WORKSPACE_DIR, EDGE_PROFILE_DIR, LOG_DIR, PLUGINS_DIR):
        d.mkdir(parents=True, exist_ok=True)
    _restrict_account_dir_acl()