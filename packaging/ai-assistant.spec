# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for AI Assistant (Windows EXE / Linux binary / macOS .app)."""
import re
import sys
from pathlib import Path

PROJECT = Path(SPECPATH).resolve().parent
APP_VERSION = re.search(
    r'__version__\s*=\s*["\']([^"\']+)["\']',
    (PROJECT / "nova" / "__init__.py").read_text(encoding="utf-8"),
).group(1)
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")

# 图标属于构建产物：统一从已入库的 assets/icon.png 生成，保证 Web PWA 与 Linux .deb 图标齐全。
sys.path.insert(0, str(PROJECT / "packaging"))
try:
    import prepare_icons
    prepare_icons.generate(["web", "assets"])
except Exception as _icon_err:  # 图标生成失败不阻塞内核构建（仅在缺少 Pillow 时提示）
    print(f"[ai-assistant.spec] prepare_icons skipped: {_icon_err}")

icon_file = PROJECT / "assets" / ("ai-assistant.icns" if IS_MAC else "ai-assistant.ico")

hiddenimports = [
    "cryptography",
    "cryptography.hazmat.primitives.ciphers.aead",
    "PIL.Image",
    "PIL.ImageGrab",
]

datas = [(str(PROJECT / "web"), "web")]
# 把使用教程和许可证/第三方声明一起放进应用包，下载后随包附带。
for doc in ("使用教程.md", "README.md", "LICENSE", "THIRD-PARTY-NOTICES.md"):
    p = PROJECT / doc
    if p.exists():
        datas.append((str(p), "docs"))

a = Analysis(
    [str(PROJECT / "app.py")],
    pathex=[str(PROJECT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pytest", "mypy", "ruff"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

if IS_MAC:
    # macOS 标准 .app 结构：EXE（onedir）+ COLLECT + BUNDLE，
    # datas（web/ 与 docs/）由 PyInstaller 放进 Contents/Frameworks，codesign 后再打包 DMG。
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="AI Assistant",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        upx_exclude=[],
        name="AI Assistant",
    )
    app = BUNDLE(
        coll,
        name="AI Assistant.app",
        icon=str(icon_file),
        bundle_identifier="com.aicode.aiassistant",
        version=APP_VERSION,
        info_plist={
            "CFBundleShortVersionString": APP_VERSION,
            "CFBundleVersion": APP_VERSION,
            "CFBundleDisplayName": "AI Assistant",
            "LSMinimumSystemVersion": "11.0",
            "LSUIElement": True,
            "NSHighResolutionCapable": True,
            "NSAppleEventsUsageDescription": "AI Assistant 需要控制 System Events 来模拟键盘输入（仅在你授权后使用）。",
            "CFBundleDevelopmentRegion": "zh_CN",
        },
    )
elif IS_LINUX:
    # Linux：单文件 ELF，双击或在终端执行 ./AI-Assistant 即可运行。
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name="ai-assistant",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name="AI Assistant",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        icon=str(icon_file),
        version=str(PROJECT / "packaging" / "version_info.txt"),
    )
