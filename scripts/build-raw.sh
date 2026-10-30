#!/usr/bin/env bash
# 一段錄影 → 網頁場景。段資料夾的結構見 docs/資料結構.md（data/projects/<專案>/段/<時間>_<段名>/）。
#   convert → record-images → reprocess --odom（中間幀也存）＋接回跟丟的地圖＋重力連線＋補閉環＋幾何閉環＋（標了的段）地板高度修正＋品質檢查 → fuse（TSDF＋烘貼圖）→ build
#   bash scripts/build-raw.sh [--preview] data/projects/<專案>/段/<段資料夾>
# --preview：快速預覽，3 cm 格子、只有頂點色，看哪裡沒掃到 → <段>/預覽/。3 分半的錄影約 5 分鐘。
# 不加：正式模型 → <段>/模型/（3 分半的錄影約 9 分鐘、記憶體高峰約 5.5 GB），做完刪掉 work/（轉檔、raw.db），
# 留 <段>/map.db（約 1 GB）給合併用。
# 前 3 步的輸出已經存在就沿用（例如先跑過預覽），所以預覽完再做正式模型只多跑融合。
# 跑完把耗時與警告寫進 <段>/段.json 的 preview 或 model。
# 正式模型要十分鐘以上，前面加 caffeinate -i，輸出導到檔案。
# 輸出格式是管理頁的合約（docs/資料結構.md）：「總步驟 N」、「== i 名稱」、「-- i 名稱：…」、「警告：…」、失敗印「失敗：」、最後一行開頭「完成。」。
set -euo pipefail
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"
unset SCAN_DATA_DIR

PREVIEW=0
if [[ "${1:-}" == "--preview" ]]; then PREVIEW=1; shift; fi
[[ $# -eq 1 ]] || { echo "用法：bash scripts/build-raw.sh [--preview] data/projects/<專案>/段/<段資料夾>" >&2; exit 2; }
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCAN="$ROOT/scan/.venv/bin/scan"
PY="$ROOT/scan/.venv/bin/python"
SEG="$(cd "$1" && pwd)"
RAW="$SEG/raw"
WORK="$SEG/work"
IN="$WORK/rtabmap_in"
RAWDB="$WORK/raw.db"
DB="$SEG/map.db"
KIND=model OUT="$SEG/模型"
if [[ $PREVIEW -eq 1 ]]; then KIND=preview OUT="$SEG/預覽"; fi
EXPORT="$WORK/export-$KIND"  # fuse 先寫這裡，build 完再搬進 $OUT/export（build 會整個換掉 ${OUT}）
[[ -f "$RAW/frames.csv" ]] || { echo "失敗：${SEG} 不是段資料夾（沒有 raw/frames.csv）" >&2; exit 1; }
[[ -x "$SCAN" ]] || { echo "失敗：找不到 ${SCAN}：先 uv sync --directory scan" >&2; exit 1; }
NAME="$("$PY" -c 'import json, sys; print(json.load(open(sys.argv[1])).get("name") or "")' "$RAW/meta.json" 2>/dev/null || true)"
NAME="${NAME:-$(basename "$SEG")}"
OUTNAME="$NAME"
if [[ $PREVIEW -eq 1 ]]; then OUTNAME="${NAME}-預覽"; fi

if [[ -e "$OUT" ]]; then
  echo "${OUTNAME} 的輸出已經存在，要重做先刪掉：" >&2
  echo "  rm -rf '$OUT'" >&2
  exit 1
fi

# 抽成 15 fps：30 fps 錄的每 2 幀取 1，15 fps 錄的全取。fps 讀 meta.json 的 settings.color（例如 "1280x720 MJPG @30"）
FPS="$(grep -o '"color": "[^"]*@[0-9]*"' "$RAW/meta.json" 2>/dev/null | grep -o '@[0-9]*' | tr -d @ || true)"
FPS="${FPS:-30}"
EVERY=$((FPS / 15))
if [[ $EVERY -lt 1 ]]; then EVERY=1; fi

# record-images 與 reprocess 先寫到 .partial.db，成功才改名：中途失敗不會留下半成品被下一次當成「已存在」沿用
RAWDB_TMP="$WORK/raw.partial.db"
DB_TMP="$SEG/map.partial.db"
TIME_FILE="$(mktemp)"
WARN_FILE="$(mktemp)"
trap 'rm -f "$TIME_FILE" "$WARN_FILE" "$RAWDB_TMP" "$DB_TMP"' EXIT
TIMINGS=""
T_START=$SECONDS
mkdir -p "$WORK"

step() {  # step 編號 名稱 指令…：執行並印出耗時與記憶體高峰（含子行程，例如 RTAB-Map 工具）
  local i="$1" label="$2" t0=$SECONDS rc=0 mb took
  shift 2
  echo
  echo "== ${i} ${label}（$(date +%H:%M) 開始）"
  /usr/bin/time -l -o "$TIME_FILE" "$@" || rc=$?
  if [[ $rc -ne 0 ]]; then
    echo "失敗：${label}（結束碼 ${rc}）" >&2
    exit "$rc"
  fi
  took=$((SECONDS - t0))
  mb="$(awk '/maximum resident set size/ { printf "%d", $1 / 1048576 }' "$TIME_FILE")"
  echo "-- ${i} ${label}：${took} 秒，記憶體高峰 ${mb} MB"
  TIMINGS="${TIMINGS}$(printf '%6d 秒  %6s MB  %s' "$took" "$mb" "$label")"$'\n'
}

reuse() {  # reuse 編號 名稱 路徑：這一步的輸出已經存在，沿用
  echo
  echo "== ${1} ${2}（沿用）"
  echo "-- ${1} ${2}：沿用 ${3}"
}

warn() {  # 印出警告，也記下來寫進 段.json
  echo "警告：$1"
  echo "$1" >> "$WARN_FILE"
}

echo "來源 ${SEG}（$(($(wc -l < "$RAW/frames.csv") - 1)) 幀，${FPS} fps）→ ${OUTNAME}"
echo "總步驟 5"
if [[ -e "$DB" ]]; then
  reuse 1 "轉檔" "$DB"
  reuse 2 "寫成 RTAB-Map 資料庫" "$DB"
  reuse 3 "重算軌跡" "$DB"
else
  if [[ -e "$IN" ]]; then reuse 1 "轉檔" "$IN"; else step 1 "轉檔（${FPS} fps 每 ${EVERY} 幀取 1）" "$SCAN" convert "$RAW" --every "$EVERY" --out "$IN"; fi
  if [[ -e "$RAWDB" ]]; then
    reuse 2 "寫成 RTAB-Map 資料庫" "$RAWDB"
  else
    rm -f "$RAWDB_TMP"
    step 2 "寫成 RTAB-Map 資料庫" "$SCAN" rtab record-images "$IN" --out "$RAWDB_TMP"
    mv "$RAWDB_TMP" "$RAWDB"
  fi
  rm -f "$DB_TMP"
  step 3 "重算軌跡" "$SCAN" rtab reprocess "$RAWDB" --out "$DB_TMP" --odom
  mv "$DB_TMP" "$DB"
fi
# 跟丟一兩幀就另開的地圖用陀螺儀接回去（已經接過的不重複加，所以沿用的 map.db 也會補上）
"$SCAN" rtab bridge "$DB" --raw "$RAW"
KEYS="$(sqlite3 -readonly "$DB" "SELECT COUNT(*) FROM Node WHERE weight <> -1;")"  # 中間幀 weight 是 −1
SECS="$(awk -F, 'NR == 2 { first = $2 } NR > 1 { last = $2 } END { printf "%d", (last - first) / 1000000 }' "$RAW/frames.csv")"
echo "關鍵幀 ${KEYS} 個（錄影 ${SECS} 秒，正常約每秒 1 個）"
if [[ $KEYS -lt $((SECS * 8 / 10)) ]]; then warn "關鍵幀只有 ${KEYS} 個，比錄影秒數少很多，有一段可能沒追到"; fi
# 有錄到 IMU（TUM 假相機沒有）：補重力連線讓軌跡對準重力、用 IMU 校正地板（沒有找地板的 25° 上限）、檢查軌跡有沒有轉歪
IMU=()
CHECK=("$SCAN" rtab check "$DB")
if [[ $(wc -l < "$RAW/accel.csv" 2>/dev/null || echo 0) -gt 100 ]]; then
  IMU=(--imu "$RAW")
  "$SCAN" rtab gravity "$DB" --raw "$RAW"
  CHECK+=(--raw "$RAW")
fi
# 閉環太少時軌跡會慢慢漂（自主教室：地板 4 分鐘飄 25 cm），在整張地圖上補找；已經有的不重複加
"$SCAN" rtab loops "$DB"
# 影像閉環接不上的整塊偏移（自主教室最後 2 分鐘偏 35 cm、左右牆各兩份），用形狀對齊補；已加過的先刪再重算
"$SCAN" rtab icp "$DB" --raw "$RAW"
# 段.json 標了 "flat_floor": true（同一層樓、沒有高台台階）：把軌跡高度漂移修平（走廊：一直跟丟，地板飄高 0.8 m）
# 修正跟著這次的軌跡算、讀位姿時會被套用：有標的段直接覆寫（不先刪：中途取消會把修正弄丟，走廊地板飄 0.8 m），沒標的刪掉舊的
if "$PY" -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1])).get("flat_floor") else 1)' "$SEG/段.json" 2>/dev/null; then
  "$SCAN" rtab floor "$DB" --raw "$RAW"
else
  rm -f "$SEG/floor_fix.json"
fi
CHECK_OUT="$("${CHECK[@]}")"
while IFS= read -r line; do
  case "$line" in
    警告：*) warn "${line#警告：}" ;;
    *) echo "$line" ;;
  esac
done <<< "$CHECK_OUT"
rm -rf "$EXPORT"
if [[ $PREVIEW -eq 1 ]]; then
  step 4 "融合網格（預覽）" "$SCAN" fuse "$DB" --raw "$RAW" --out "$EXPORT" --name "$OUTNAME" --preview
else
  step 4 "融合網格與貼圖" "$SCAN" fuse "$DB" --raw "$RAW" --out "$EXPORT" --name "$OUTNAME"
fi
step 5 "build" "$SCAN" build "$EXPORT" --name "$OUTNAME" --out "$OUT" ${IMU[@]+"${IMU[@]}"}  # bash 3.2 在 set -u 下展開空陣列會報 unbound variable
mv "$EXPORT" "$OUT/export"

if [[ $PREVIEW -eq 0 ]]; then
  echo
  echo "刪掉可重建的中間檔（要重做時從原始錄影重轉）：$(du -sh "$WORK" 2>/dev/null | awk '{ print $1 }')"
  rm -rf "$WORK"
fi

"$PY" - "$SEG/段.json" "$KIND" "$((SECONDS - T_START))" "$WARN_FILE" <<'PY'
import json, sys
from datetime import datetime
from pathlib import Path
path, kind, secs, warn_file = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), Path(sys.argv[4])
data = json.loads(path.read_text()) if path.exists() else {}
warnings = [w for w in warn_file.read_text().splitlines() if w]
data[kind] = {"finished": datetime.now().isoformat(timespec="seconds"), "seconds": secs, "warnings": list(dict.fromkeys(warnings))}
tmp = path.with_suffix(".json.tmp")
tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
tmp.replace(path)
PY

echo
echo "######## 結果 ########"
echo "各步驟耗時與記憶體高峰："
printf '%s' "$TIMINGS"
echo "總耗時 $(((SECONDS - T_START) / 60)) 分 $(((SECONDS - T_START) % 60)) 秒"
echo
du -sh "$DB" "$OUT"
echo
echo "完成。看結果：http://localhost:5273/?scene=${OUT#"$ROOT/data/projects/"}"
