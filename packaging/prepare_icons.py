#!/usr/bin/env python3
"""从已入库的 assets/icon.png 生成各平台图标（PWA、Linux 桌面、Android mipmap、iOS AppIcon）。

用法：
  python packaging/prepare_icons.py              # 生成全部
  python packaging/prepare_icons.py web assets   # 只生成指定分组（web / assets / android / ios）
生成的 PNG 已随仓库提供；本脚本用于重新生成或校验图标一致性（CI 打包前也会自动调用，保证 PWA 图标齐全）。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets" / "icon.png"

TARGETS: dict[str, list[tuple[str, int, bool]]] = {
    "web": [
        ("web/icon-192.png", 192, False),
        ("web/icon-512.png", 512, False),
        ("web/apple-touch-icon.png", 180, False),
    ],
    "assets": [
        ("assets/icon-256.png", 256, False),
    ],
    "android": [
        ("mobile/android/res/mipmap-mdpi/ic_launcher.png", 48, False),
        ("mobile/android/res/mipmap-hdpi/ic_launcher.png", 72, False),
        ("mobile/android/res/mipmap-xhdpi/ic_launcher.png", 96, False),
        ("mobile/android/res/mipmap-xxhdpi/ic_launcher.png", 144, False),
        ("mobile/android/res/mipmap-xxxhdpi/ic_launcher.png", 192, False),
    ],
    "ios": [
        ("mobile/ios/AIAssistant/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png", 1024, True),
    ],
}


def generate(groups: list[str] | None = None) -> list[Path]:
    from PIL import Image

    if not SRC.exists():
        raise FileNotFoundError(f"缺少源图标：{SRC}")
    wanted = groups or list(TARGETS.keys())
    unknown = [g for g in wanted if g not in TARGETS]
    if unknown:
        raise ValueError(f"未知图标分组：{unknown}")
    src = Image.open(SRC).convert("RGBA")
    written: list[Path] = []
    for group in wanted:
        for rel, size, rgb in TARGETS[group]:
            out = ROOT / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            im = src.resize((size, size), Image.Resampling.LANCZOS)
            if rgb:
                bg = Image.new("RGB", im.size, (7, 9, 12))
                bg.paste(im, mask=im.split()[-1])
                im = bg
            im.save(out, "PNG", optimize=True)
            written.append(out)
    return written


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    files = generate(args or None)
    for p in files:
        print(f"icon: {p.relative_to(ROOT)} ({p.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
