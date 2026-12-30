"""AI Assistant 启动入口：启动本地服务 + 打开独立窗口（Windows 用 Edge 应用模式；macOS 用 Chrome/Edge 应用模式或默认浏览器）。

用法：
  py -3.14 app.py              # 正常启动（启动服务并打开窗口；窗口关闭后服务仍在后台）
  py -3.14 app.py --no-window  # 只启动服务（调试/服务器用）
  py -3.14 app.py --port 8765  # 指定端口
"""
from __future__ import annotations

import argparse
import ctypes
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

if os.name == "nt":
    import ctypes.wintypes as wt

ROOT = Path(__file__).resolve().parent
if not getattr(sys, "frozen", False) and str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nova import __version__, paths  # noqa: E402
from nova.agent import AgentManager  # noqa: E402
from nova.events import EventBus  # noqa: E402
from nova.server import Handler, NovaHTTPServer  # noqa: E402
from nova.store import Store  # noqa: E402

DEFAULT_PORT = 8765


def _setup_logging() -> None:
    paths.ensure_dirs()
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    fh = RotatingFileHandler(paths.LOG_FILE, maxBytes=2_000_000, backupCount=2, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    if sys.stderr is not None:
        try:
            sh = logging.StreamHandler(sys.stderr)
            sh.setFormatter(fmt)
            logger.addHandler(sh)
        except Exception:
            pass


def _dpi_aware() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _port_alive(port: int) -> bool:
    """端口上是否是「当前 Windows 账号」的 AI Assistant 实例（防止连到别的系统账号的服务）。"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1.2) as r:
            if r.status != 200:
                return False
            data = json.loads(r.read().decode("utf-8"))
            return data.get("app") == "nova" and data.get("account_id") == paths.CURRENT_ACCOUNT_ID
    except Exception:
        return False


def _read_port_file() -> int | None:
    try:
        return int(paths.PORT_FILE.read_text(encoding="utf-8").strip())
    except Exception:
        return None


def _pick_port(preferred: int) -> int:
    import socket
    for port in range(preferred, preferred + 60):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("找不到可用端口（8765-8824 都被占用）")


def _find_edge() -> str | None:
    cands = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Edge/Application/msedge.exe",
    ]
    for c in cands:
        if c.exists():
            return str(c)
    return None


def _logical_workarea() -> tuple[int, int, int, int]:
    """返回逻辑像素（DIP）下的屏幕工作区 (x, y, w, h)。"""
    if os.name != "nt":
        return (0, 0, 1440, 900)
    user32 = ctypes.windll.user32
    rect = wt.RECT()
    ok = user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)
    try:
        dpi = user32.GetDpiForSystem()
    except Exception:
        dpi = 96
    scale = 96.0 / (dpi or 96)
    if ok:
        return (round(rect.left * scale), round(rect.top * scale), round((rect.right - rect.left) * scale), round((rect.bottom - rect.top) * scale))
    return (0, 0, 1280, 800)


def _find_mac_browser() -> str | None:
    """macOS 上优先使用已安装的 Chrome / Edge / Brave / Chromium，以 --app 模式打开独立窗口。"""
    home = Path(os.environ.get("HOME", str(Path.home())))
    rels = [
        ("Google Chrome.app/Contents/MacOS/Google Chrome"),
        ("Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        ("Brave Browser.app/Contents/MacOS/Brave Browser"),
        ("Chromium.app/Contents/MacOS/Chromium"),
    ]
    for base in (Path("/Applications"), home / "Applications"):
        for rel in rels:
            cand = base / rel
            if cand.exists():
                return str(cand)
    return None


def launch_window(port: int) -> None:
    """打开 AI Assistant 独立窗口：Windows 用 Edge --app，macOS 用 Chrome/Edge --app 或默认浏览器。"""
    url = f"http://127.0.0.1:{port}/"
    if sys.platform == "darwin":
        _, _, wa_w, wa_h = _logical_workarea()
        win_w = max(1000, min(1500, wa_w - 32))
        win_h = max(680, min(960, wa_h - 32))
        browser = _find_mac_browser()
        if browser:
            args = [
                browser,
                f"--app={url}",
                f"--user-data-dir={paths.EDGE_PROFILE_DIR}",
                f"--window-size={win_w},{win_h}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-sync",
                "--disable-extensions",
                "--disable-background-mode",
                "--no-service-autorun",
            ]
            try:
                subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
                logging.getLogger("nova.app").info("macOS Chromium app window launched: %s (%dx%d)", url, win_w, win_h)
                return
            except Exception:
                logging.getLogger("nova.app").exception("launch macOS Chromium failed, fallback to default browser")
        try:
            subprocess.Popen(["open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
            logging.getLogger("nova.app").info("macOS default browser opened: %s", url)
        except Exception:
            logging.getLogger("nova.app").exception("open default browser failed, fallback to webbrowser")
            import webbrowser
            webbrowser.open(url)
        return

    edge = _find_edge()
    if not edge:
        import webbrowser
        webbrowser.open(url)
        return
    _, _, wa_w, wa_h = _logical_workarea()
    win_w = max(1000, min(1500, wa_w - 32))
    win_h = max(680, min(960, wa_h - 32))
    args = [
        edge,
        f"--app={url}",
        f"--user-data-dir={paths.EDGE_PROFILE_DIR}",
        f"--window-size={win_w},{win_h}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-sync",
        "--disable-extensions",
        "--disable-background-mode",
        "--no-service-autorun",
        "--disable-features=msEdgeSidebarV2,msEdgeSplitScreen,msEdgeWelcomePage,msEdgeOnRamp",
    ]
    try:
        subprocess.Popen(args, creationflags=0x00000008 | 0x00000200, close_fds=True)
        logging.getLogger("nova.app").info("Edge app window launched: %s (%dx%d)", url, win_w, win_h)
    except Exception:
        logging.getLogger("nova.app").exception("launch Edge failed, fallback to default browser")
        import webbrowser
        webbrowser.open(url)


def main() -> int:
    parser = argparse.ArgumentParser(description="AI Assistant 本地 AI Agent")
    parser.add_argument("--no-window", action="store_true", help="只启动服务，不打开窗口")
    parser.add_argument("--port", type=int, default=0, help="指定端口（默认 8765 起自动选择）")
    parser.add_argument("--stop", action="store_true", help="停止当前 Windows 账号的 AI Assistant 服务")
    args = parser.parse_args()

    if args.stop:
        port = _read_port_file()
        if not port or not _port_alive(port):
            print("当前 Windows 账号的 AI Assistant 没有在运行。")
            return 1
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/shutdown",
                data=b"{}",
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=4).read()
            print(f"AI Assistant 已停止（端口 {port}）。")
            return 0
        except Exception as e:
            print(f"停止 AI Assistant 失败（端口 {port}）：{e}")
            return 1

    _dpi_aware()
    _setup_logging()
    log = logging.getLogger("nova.app")
    log.info("AI Assistant %s starting (pid=%d, python=%s)", __version__, os.getpid(), sys.version.split()[0])

    # 已有实例？直接再开一个窗口即可
    existing = _read_port_file()
    if existing and _port_alive(existing):
        log.info("existing instance on port %s, opening window only", existing)
        if not args.no_window:
            launch_window(existing)
        return 0

    port = args.port or _pick_port(DEFAULT_PORT)
    store = Store()
    bus = EventBus()
    agent = AgentManager(store, bus)
    srv = NovaHTTPServer(("127.0.0.1", port), Handler, store, agent, bus, port)
    paths.PORT_FILE.write_text(str(port), encoding="utf-8")
    log.info("listening on http://127.0.0.1:%d  data=%s", port, paths.DATA_DIR)

    t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.3}, daemon=True, name="assistant-http")
    t.start()

    if not args.no_window:
        launch_window(port)

    try:
        while t.is_alive() and not srv.shutdown_event.is_set():
            time.sleep(0.4)
    except KeyboardInterrupt:
        log.info("KeyboardInterrupt, shutting down")
        srv.shutdown_event.set()
        try:
            srv.shutdown()
        except Exception:
            pass
    finally:
        try:
            srv.server_close()
        except Exception:
            pass
        try:
            if _read_port_file() == port:
                paths.PORT_FILE.unlink(missing_ok=True)
        except Exception:
            pass
        log.info("AI Assistant stopped")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        try:
            _setup_logging()
            logging.getLogger("nova.app").exception("fatal error in main")
        except Exception:
            pass
        raise