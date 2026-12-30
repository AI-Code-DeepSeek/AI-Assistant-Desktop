#!/usr/bin/env bash
# 在 macOS 上使用 xcodegen + xcodebuild 生成未签名 IPA，并通过 zip 打包。
# 用法：bash build_ipa.sh <version> <buildNumber> [output-dir]
# 免费 Apple ID 用户可用 AltStore / Sideloadly / Xcode 自签安装；或在 Safari 中作为 PWA「添加到主屏幕」。
set -euo pipefail

VERSION="${1:-2.0.0}"
BUILD_NUMBER="${2:-20000}"
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT_DIR="${3:-$HERE/build}"
SDK="${IOS_SDK:-iphoneos}"

command -v xcodegen >/dev/null 2>&1 || { echo "需要 xcodegen：brew install xcodegen" >&2; exit 1; }
command -v xcodebuild >/dev/null 2>&1 || { echo "需要在 macOS 上运行（缺少 xcodebuild）" >&2; exit 1; }

rm -rf "$HERE/build" "$HERE/AIAssistant.xcodeproj"
mkdir -p "$OUT_DIR"
(
  cd "$HERE"
  xcodegen generate
  xcodebuild \
    -project AIAssistant.xcodeproj \
    -scheme AIAssistant \
    -configuration Release \
    -sdk "$SDK" \
    -derivedDataPath "$HERE/build/DerivedData" \
    MARKETING_VERSION="$VERSION" \
    CURRENT_PROJECT_VERSION="$BUILD_NUMBER" \
    CODE_SIGNING_ALLOWED=NO \
    CODE_SIGNING_REQUIRED=NO \
    CODE_SIGN_IDENTITY="" \
    DEVELOPMENT_TEAM="" \
    build
)

APP="$HERE/build/DerivedData/Build/Products/Release-iphoneos/AIAssistant.app"
if [ ! -d "$APP" ]; then
  echo "未找到构建产物：$APP" >&2
  exit 1
fi

STAGE="$HERE/build/ipa"
rm -rf "$STAGE"
mkdir -p "$STAGE/Payload"
cp -R "$APP" "$STAGE/Payload/AIAssistant.app"
IPA="$OUT_DIR/AI-Assistant-${VERSION}-iOS-unsigned.ipa"
(cd "$STAGE" && zip -qry "$IPA" Payload)
ls -l "$IPA"
unzip -l "$IPA" | head -n 12
