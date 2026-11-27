#!/bin/bash
# 產生 repo 根目錄的 Blockyard.app（Electron 殼，載入 viewer/electron/main.mjs）。重跑會覆蓋。
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"
REPO="$PWD"
SRC="$REPO/viewer/node_modules/electron/dist/Electron.app"
APP="$REPO/Blockyard.app"
[[ -d viewer/node_modules ]] || pnpm --dir viewer install
[[ -d "$SRC" ]] || node viewer/node_modules/electron/install.js
[[ -d "$SRC" ]] || { echo "找不到 $SRC"; exit 1; }

rm -rf "$APP"
cp -R "$SRC" "$APP"
C="$APP/Contents"
mv "$C/MacOS/Electron" "$C/MacOS/Blockyard"

PL="$C/Info.plist"
setkey() { /usr/libexec/PlistBuddy -c "Set :$1 $2" "$PL" 2>/dev/null || /usr/libexec/PlistBuddy -c "Add :$1 string $2" "$PL"; }
setkey CFBundleName Blockyard
setkey CFBundleDisplayName Blockyard
setkey CFBundleIdentifier zone.chen.blockyard
setkey CFBundleExecutable Blockyard
setkey CFBundleIconFile blockyard
# Helper 子行程（GPU／Renderer）會多出 Dock 圖示的是 LSUIElement 沒設的才會；Electron 預設的 Helper 已是 LSUIElement，不動。

# 圖示：藍綠方塊格子
TMP="$(mktemp -d)"
uv run --no-project python - "$TMP/icon.png" <<'PY'
import struct, sys, zlib
N = 1024
rows = []
for y in range(N):
    row = bytearray([0])
    for x in range(N):
        m = 90                                   # 外框留白
        if m <= x < N - m and m <= y < N - m:
            cx, cy = (x - m) // 211, (y - m) // 211   # 4x4 格
            gap = (x - m) % 211 < 10 or (y - m) % 211 < 10
            if gap:
                px = (14, 40, 52)
            else:
                t = (cx + cy) % 3
                px = [(38, 166, 154), (30, 136, 229), (77, 208, 225)][t]
        else:
            px = (22, 32, 42)
        row += bytes(px) + b'\xff'
    rows.append(bytes(row))
raw = b''.join(rows)
def chunk(t, d):
    c = struct.pack('>I', len(d)) + t + d
    return c + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', N, N, 8, 6, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b'')
open(sys.argv[1], 'wb').write(png)
PY
IS="$TMP/blockyard.iconset"; mkdir "$IS"
for s in 16 32 128 256 512; do
  sips -z $s $s "$TMP/icon.png" --out "$IS/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$TMP/icon.png" --out "$IS/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$IS" -o "$C/Resources/blockyard.icns"
rm -rf "$TMP"

# 入口：換掉 Electron 預設的 default_app
rm -f "$C/Resources/default_app.asar"
mkdir -p "$C/Resources/app"
cat > "$C/Resources/app/package.json" <<'J'
{ "name": "blockyard", "productName": "Blockyard", "version": "0.1.0", "main": "index.mjs", "type": "module" }
J
printf "import %s;\n" "$(node -e 'console.log(JSON.stringify(process.argv[1]))' "file://$REPO/viewer/electron/main.mjs")" > "$C/Resources/app/index.mjs"

codesign --force --deep -s - "$APP"
echo "完成：$APP"
