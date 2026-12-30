#!/usr/bin/env bash
# 使用 Android SDK 命令行工具链（aapt2 / javac / d8 / zipalign / apksigner）直接构建 APK，无需 Gradle 与网络依赖。
# 用法：bash build_apk.sh <version> <versionCode> [output-dir]
set -euo pipefail

VERSION="${1:-2.0.0}"
VERSION_CODE="${2:-20000}"
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT_DIR="${3:-$HERE/build}"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Android/Sdk}}"
if [ ! -d "$SDK" ] && [ -d "/usr/lib/android-sdk" ]; then SDK="/usr/lib/android-sdk"; fi
if [ ! -d "$SDK" ]; then echo "找不到 Android SDK（ANDROID_HOME/ANDROID_SDK_ROOT）" >&2; exit 1; fi

BT="$(ls -d "$SDK"/build-tools/* 2>/dev/null | sort -V | tail -n 1 || true)"
PLATFORM="$(ls -d "$SDK"/platforms/android-* 2>/dev/null | sort -V | tail -n 1 || true)"
if [ -z "$BT" ] || [ -z "$PLATFORM" ]; then echo "缺少 build-tools 或 platforms（SDK=$SDK）" >&2; exit 1; fi
ANDROID_JAR="$PLATFORM/android.jar"
echo "SDK=$SDK"
echo "build-tools=$BT"
echo "platform=$PLATFORM"

WORK="$OUT_DIR/work"
rm -rf "$WORK"
mkdir -p "$WORK/gen" "$WORK/classes" "$WORK/dex" "$WORK/flat" "$OUT_DIR"

"$BT/aapt2" compile --dir "$HERE/res" -o "$WORK/res.zip"
unzip -q "$WORK/res.zip" -d "$WORK/flat"
"$BT/aapt2" link \
  -o "$WORK/unsigned.apk" \
  -I "$ANDROID_JAR" \
  --manifest "$HERE/AndroidManifest.xml" \
  --java "$WORK/gen" \
  --min-sdk-version 26 \
  --target-sdk-version 34 \
  --version-code "$VERSION_CODE" \
  --version-name "$VERSION" \
  "$WORK"/flat/*.flat

find "$HERE/java" "$WORK/gen" -name '*.java' > "$WORK/sources.txt"
javac -encoding UTF-8 -source 8 -target 8 -bootclasspath "$ANDROID_JAR" -d "$WORK/classes" @"$WORK/sources.txt" 2>&1 | grep -v 'bootstrap class path' || true
if [ ! -f "$WORK/classes/com/aicode/aiassistant/mobile/MainActivity.class" ]; then
  echo "javac 编译失败" >&2
  exit 1
fi

"$BT/d8" --release --lib "$ANDROID_JAR" --output "$WORK/dex" $(find "$WORK/classes" -name '*.class')
(cd "$WORK/dex" && zip -q "$WORK/unsigned.apk" classes.dex)

"$BT/zipalign" -f -p 4 "$WORK/unsigned.apk" "$WORK/aligned.apk"

KS="$HERE/debug.keystore"
if [ ! -f "$KS" ]; then
  keytool -genkeypair -v -keystore "$KS" -alias androiddebugkey -storepass android -keypass android \
    -dname "CN=AI Assistant Debug,O=AI-Code-DeepSeek,C=CN" -keyalg RSA -keysize 2048 -validity 10000 >/dev/null 2>&1
fi

APK="$OUT_DIR/AI-Assistant-${VERSION}-Android.apk"
"$BT/apksigner" sign --ks "$KS" --ks-key-alias androiddebugkey --ks-pass pass:android --key-pass pass:android \
  --out "$APK" "$WORK/aligned.apk"
"$BT/apksigner" verify --verbose "$APK" | head -n 8
ls -l "$APK"
