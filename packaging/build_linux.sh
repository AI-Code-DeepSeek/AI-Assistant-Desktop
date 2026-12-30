#!/usr/bin/env bash
# 在 Linux 上构建 AI Assistant 发行包：单文件可执行程序 + tar.gz + .deb，并做一次启动烟测。
# 用法：bash packaging/build_linux.sh [version] [output-dir]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${1:-$(python3 -c "import sys; sys.path.insert(0, '$ROOT'); import nova; print(nova.__version__)")}"
OUT_DIR="${2:-$ROOT/dist-linux}"
WORK="$ROOT/build/linux"
PY="${PYTHON:-python3}"
mkdir -p "$OUT_DIR" "$WORK"

cd "$ROOT"
"$PY" -m PyInstaller --noconfirm --clean \
  --distpath "$OUT_DIR/bin" \
  --workpath "$WORK" \
  "$ROOT/packaging/ai-assistant.spec"

BIN="$OUT_DIR/bin/ai-assistant"
if [ ! -x "$BIN" ]; then
  echo "未找到 Linux 可执行文件：$BIN" >&2
  exit 1
fi

# 启动烟测：不打开窗口，只验证服务能启动并返回版本号
SMOKE_DIR="$(mktemp -d)"
PORT="$("$PY" -c "import socket; s=socket.socket(); s.bind(('127.0.0.1',0)); print(s.getsockname()[1]); s.close()")"
NOVA_DATA_DIR="$SMOKE_DIR" "$BIN" --no-window --port "$PORT" >"$SMOKE_DIR/smoke.log" 2>&1 &
SMOKE_PID=$!
OK=0
for _ in $(seq 1 40); do
  if "$PY" - "$PORT" "$VERSION" <<'PYEOF'
import json, sys, urllib.request
try:
    with urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/api/ping", timeout=1) as r:
        data = json.loads(r.read().decode("utf-8"))
    assert data.get("app") == "nova", data
    assert data.get("version") == sys.argv[2], data
    print("PING", data)
    sys.exit(0)
except Exception:
    sys.exit(1)
PYEOF
  then
    OK=1
    break
  fi
  if ! kill -0 "$SMOKE_PID" 2>/dev/null; then
    echo "烟测进程提前退出：" >&2
    cat "$SMOKE_DIR/smoke.log" >&2 || true
    exit 1
  fi
  sleep 1
done
if [ "$OK" != "1" ]; then
  echo "Linux 烟测失败" >&2
  cat "$SMOKE_DIR/smoke.log" >&2 || true
  kill "$SMOKE_PID" 2>/dev/null || true
  exit 1
fi
"$PY" - "$PORT" <<'PYEOF' >/dev/null 2>&1 || true
import sys, urllib.request
req = urllib.request.Request(f"http://127.0.0.1:{sys.argv[1]}/api/shutdown", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
urllib.request.urlopen(req, timeout=3).read()
PYEOF
for _ in $(seq 1 20); do
  kill -0 "$SMOKE_PID" 2>/dev/null || break
  sleep 0.5
done
kill "$SMOKE_PID" 2>/dev/null || true
wait "$SMOKE_PID" 2>/dev/null || true
rm -rf "$SMOKE_DIR"

# tar.gz（免安装）
STAGE="$WORK/tar/ai-assistant-${VERSION}-linux-x64"
rm -rf "$STAGE"
mkdir -p "$STAGE/docs"
cp "$BIN" "$STAGE/ai-assistant"
chmod 755 "$STAGE/ai-assistant"
for doc in 使用教程.md README.md LICENSE THIRD-PARTY-NOTICES.md; do
  [ -f "$ROOT/$doc" ] && cp "$ROOT/$doc" "$STAGE/docs/$doc"
done
cat > "$STAGE/run.sh" <<'EOF'
#!/usr/bin/env sh
DIR="$(cd "$(dirname "$0")" && pwd)"
exec "$DIR/ai-assistant" "$@"
EOF
chmod 755 "$STAGE/run.sh"
TAR="$OUT_DIR/AI-Assistant-${VERSION}-Linux-x64.tar.gz"
tar -czf "$TAR" -C "$WORK/tar" "ai-assistant-${VERSION}-linux-x64"

# .deb（Debian/Ubuntu 等）
DEB_ROOT="$WORK/deb/ai-assistant_${VERSION}_amd64"
rm -rf "$DEB_ROOT"
mkdir -p "$DEB_ROOT/DEBIAN" "$DEB_ROOT/opt/ai-assistant" "$DEB_ROOT/usr/bin" \
  "$DEB_ROOT/usr/share/applications" "$DEB_ROOT/usr/share/icons/hicolor/256x256/apps" \
  "$DEB_ROOT/usr/share/doc/ai-assistant"
cp "$BIN" "$DEB_ROOT/opt/ai-assistant/ai-assistant"
chmod 755 "$DEB_ROOT/opt/ai-assistant/ai-assistant"
ln -sf /opt/ai-assistant/ai-assistant "$DEB_ROOT/usr/bin/ai-assistant"
cp "$ROOT/assets/icon-256.png" "$DEB_ROOT/usr/share/icons/hicolor/256x256/apps/ai-assistant.png"
for doc in 使用教程.md README.md LICENSE THIRD-PARTY-NOTICES.md; do
  [ -f "$ROOT/$doc" ] && cp "$ROOT/$doc" "$DEB_ROOT/usr/share/doc/ai-assistant/$doc"
done
cat > "$DEB_ROOT/usr/share/applications/ai-assistant.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=AI Assistant
Comment=本地自控 AI Agent
Exec=/opt/ai-assistant/ai-assistant
Icon=ai-assistant
Terminal=false
Categories=Utility;Development;
StartupWMClass=ai-assistant
EOF
cat > "$DEB_ROOT/DEBIAN/control" <<EOF
Package: ai-assistant
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: amd64
Maintainer: AI-Code-DeepSeek <Lv20141127@126.com>
Homepage: https://github.com/AI-Code-DeepSeek/AI-Assistant-Desktop
Description: AI Assistant - local autonomous AI agent (open source, MIT)
EOF
dpkg-deb --build --root-owner-group "$DEB_ROOT" "$OUT_DIR/AI-Assistant-${VERSION}-Linux-amd64.deb"

ls -l "$OUT_DIR"/AI-Assistant-"${VERSION}"-Linux-* "$TAR" 2>/dev/null || true
sha256sum "$TAR" "$OUT_DIR/AI-Assistant-${VERSION}-Linux-amd64.deb" > "$OUT_DIR/SHA256SUMS-linux.txt"
cat "$OUT_DIR/SHA256SUMS-linux.txt"
