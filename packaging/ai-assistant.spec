# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for AI Assistant 1.0.0 (Windows onefile EXE / macOS .app)."""
import sys
from pathlib import Path

PROJECT = Path(SPECPATH).resolve().parent
IS_MAC = sys.platform == "darwin"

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
        version="1.0.0",
        info_plist={
            "CFBundleShortVersionString": "1.0.0",
            "CFBundleVersion": "1.0.0",
            "CFBundleDisplayName": "AI Assistant",
            "LSMinimumSystemVersion": "11.0",
            "LSUIElement": True,
            "NSHighResolutionCapable": True,
            "NSAppleEventsUsageDescription": "AI Assistant 需要控制 System Events 来模拟键盘输入（仅在你授权后使用）。",
            "CFBundleDevelopmentRegion": "zh_CN",
        },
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
