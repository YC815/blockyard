#!/usr/bin/env bash
# 現場一鍵啟動 RTAB-Map（scripts/start.command 會呼叫這支）。
# RTAB-Map 以 root 執行（macOS 開 Orbbec 要 root），HOME 指到 data/rtabmap_home：
# 設定、暫存 db、存檔都留在專案裡，不動使用者原本的 RTAB-Map 設定。
# 訊息裡變數後面緊接全形字（；：）一律寫成 ${名稱}：bash 3.2 在 UTF-8 環境會把全形字的位元組算進變數名稱，set -u 下直接 unbound variable 結束。
set -euo pipefail
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"
# 下面的資料夾都寫死在 $ROOT/data；scan 也要用同一個，live-ini 才會寫到 GUI 讀的地方
unset SCAN_DATA_DIR

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP="/Applications/RTABMap.app/Contents/MacOS/RTABMap"
SCAN="$ROOT/scan/.venv/bin/scan"
RHOME="$ROOT/data/rtabmap_home"
DB_DIR="$ROOT/data/db"

[[ -x "$APP" ]] || { echo "找不到 ${APP}：先安裝 RTAB-Map 0.23.8（見 rtabmap/README.md）" >&2; exit 1; }
if [[ ! -x "$SCAN" ]]; then
  command -v uv >/dev/null || { echo "找不到 uv" >&2; exit 1; }
  uv sync --directory "$ROOT/scan"
fi

# 相機同一時間只能被一個程式開
busy=""
for port in 8000 8765; do
  if nc -z localhost "$port" 2>/dev/null; then busy="$busy port:$port"; fi
done
if pgrep -f "scan record|scan doctor|OrbbecViewer|RTABMap.app/Contents/MacOS/RTABMap" >/dev/null; then busy="$busy 程式"; fi
if [[ -n "$busy" ]]; then
  echo "相機可能被佔用（${busy}）：先關掉風阻遊戲、閃身步、scan record/doctor、OrbbecViewer 或另一個 RTAB-Map。" >&2
  exit 1
fi

mkdir -p "$DB_DIR" "$RHOME"
"$SCAN" rtab live-ini >/dev/null
# 先收進變數再切成陣列：scan 失敗時 set -e 才會立刻中止（寫成 < <(…) 的話失敗會被吞掉，bash 3.2 還會在空陣列展開時報 unbound variable）
CORE_ARGS="$("$SCAN" rtab core-args --working-dir "$DB_DIR")"
ARGS=()
while IFS= read -r line; do ARGS+=("$line"); done <<< "$CORE_ARGS"

sudo -v
( while kill -0 "$$" 2>/dev/null; do sudo -n -v 2>/dev/null || true; sleep 60; done ) &
KEEPALIVE=$!
caffeinate -dimsu -w $$ &

cleanup() {
  kill "$KEEPALIVE" 2>/dev/null || true
  if ! sudo -n chown -R "$(id -u):$(id -g)" "$RHOME" "$DB_DIR" 2>/dev/null; then
    echo "請手動執行：sudo chown -R $(id -un) '$ROOT/data'" >&2
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

echo "啟動 RTAB-Map（root）。地圖存在 ${DB_DIR}；關掉 RTAB-Map 視窗就結束。"
cd "$DB_DIR"
rc=0
sudo /usr/bin/env HOME="$RHOME" "$APP" "${ARGS[@]}" || rc=$?
if [[ $rc -ne 0 ]]; then
  echo "RTAB-Map 異常結束（代碼 ${rc}）。這段的暫存地圖在 ${DB_DIR}/rtabmap.tmp.db，可用 rtabmap-recovery 救回，再改成這一段的名字（<段名> 自己換）：" >&2
  echo "  ${SCAN} rtab recovery ${DB_DIR}/rtabmap.tmp.db" >&2
  echo "  mv -n ${DB_DIR}/rtabmap.tmp.db ${DB_DIR}/<段名>.db   （-n：同名檔已存在就不蓋掉）" >&2
  exit "$rc"
fi
echo "RTAB-Map 已關閉。"
