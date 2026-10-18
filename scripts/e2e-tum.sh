#!/usr/bin/env bash
# 沒有相機時的端到端測試：TUM fr3/long_office_household 走完整條管線。
#   第 1 節 單段：假錄影 → 轉檔 → RTAB-Map 重算 odometry → 匯出 → 軌跡誤差（ATE）→ build → viewer build
#   第 2 節 兩段合併：把同一份轉檔結果切成前 60% 與後 60%（中間重疊 20%），各自處理後合併，
#          驗證跨段連線（0 條 = 沒接起來）、合併後的 ATE 與軌跡起點
# 要跑一個小時左右（M3 Air 實測 65 分鐘，其中兩次 export 就占 55 分鐘），輸出很長。前面加 caffeinate -i（沒人碰 Mac 會睡著，會停在半路）：
#   caffeinate -i bash scripts/e2e-tum.sh > data/e2e.log 2>&1
# 轉檔沒加 --every：TUM 本來就是 30 fps，全部幀都轉。實景備援路線錄的是 30 fps，要加 --every 2（見 rtabmap/README.md 第 5 節）
set -euo pipefail
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"
# 下面的資料夾都寫死在 $ROOT/data；scan 也要用同一個
unset SCAN_DATA_DIR

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCAN="$ROOT/scan/.venv/bin/scan"
TUM="$ROOT/data/datasets/tum/rgbd_dataset_freiburg3_long_office_household"
NAME="tum-office"
ATE_MAX_CM=15  # RTAB-Map 在這個序列的公開結果約 2–5 cm；超過 15 cm 代表管線某處有錯
[[ -d "$TUM" ]] || { echo "找不到 $TUM" >&2; exit 1; }
[[ -x "$SCAN" ]] || { echo "找不到 ${SCAN}：先 uv sync --directory scan" >&2; exit 1; }

TIME_FILE="$(mktemp)"
trap 'rm -f "$TIME_FILE"' EXIT
TIMINGS=""
T_START=$SECONDS
ATE_CM=""

step() {  # step 名稱 指令…：執行並印出耗時與記憶體高峰（含子行程，例如 RTAB-Map 工具）
  local label="$1" t0=$SECONDS rc=0 mb took
  shift
  echo
  echo "== ${label}"
  /usr/bin/time -l -o "$TIME_FILE" "$@" || rc=$?
  if [[ $rc -ne 0 ]]; then
    echo "失敗：${label}（結束碼 ${rc}）" >&2
    exit "$rc"
  fi
  took=$((SECONDS - t0))
  mb="$(awk '/maximum resident set size/ { printf "%d", $1 / 1048576 }' "$TIME_FILE")"
  echo "-- ${label}：${took} 秒，記憶體高峰 ${mb} MB"
  TIMINGS="${TIMINGS}$(printf '%6d 秒  %6s MB  %s' "$took" "$mb" "$label")"$'\n'
}

run_ate() {  # run_ate 名稱 軌跡檔：對 TUM groundtruth 算 ATE，超過上限就失敗；數字（cm）放進 ATE_CM
  local label="$1" poses="$2" out
  out="$("$SCAN" rtab ate "$poses" "$TUM/groundtruth.txt")"
  echo "${label} ${out}"
  ATE_CM="$(echo "$out" | awk '{ print $3 }')"
  if ! [[ "$ATE_CM" =~ ^[0-9]+(\.[0-9]+)?$ ]]; then
    echo "失敗：讀不出 ${label}的 ATE：${out}" >&2
    exit 1
  fi
  if ! awk -v v="$ATE_CM" -v max="$ATE_MAX_CM" 'BEGIN { exit !(v <= max) }'; then
    echo "失敗：${label}的 ATE ${ATE_CM} cm 超過 ${ATE_MAX_CM} cm，管線某處有錯" >&2
    exit 1
  fi
}

first_pose() {  # first_pose 名稱 軌跡檔：印出第一個位姿的 x y z，並說明是不是約等於原點（每軸 < 1 cm）
  local label="$1" poses="$2" xyz near
  xyz="$(awk '!/^#/ && NF >= 8 { print $2, $3, $4; exit }' "$poses")"
  if [[ -z "$xyz" ]]; then
    echo "失敗：${poses} 裡沒有位姿" >&2
    exit 1
  fi
  near="不是原點"
  if echo "$xyz" | awk '{ exit !($1 < 0.01 && $1 > -0.01 && $2 < 0.01 && $2 > -0.01 && $3 < 0.01 && $3 > -0.01) }'; then
    near="約等於原點 (0,0,0)"
  fi
  echo "${label}軌跡第一個位姿 x y z（公尺）：${xyz}（${near}）"
}

split_dataset() {  # split_dataset 來源 目的 起 迄：把來源資料夾（scan convert 的輸出）第 起–迄 張切成新資料集
  # 時間戳記在檔名（rgb_sync/<秒.微秒>.jpg 與 depth_sync/<秒.微秒>.png），同名硬連結過去，時間戳記跟著走
  local src="$1" dst="$2" first="$3" last="$4" f
  rm -rf "$dst"
  mkdir -p "$dst/rgb_sync" "$dst/depth_sync"
  cp "$src/calibration.yaml" "$dst/calibration.yaml"
  LC_ALL=C ls "$src/rgb_sync" | sed -n "${first},${last}p" | while IFS= read -r f; do
    ln "$src/rgb_sync/$f" "$dst/rgb_sync/$f"
    ln "$src/depth_sync/${f%.jpg}.png" "$dst/depth_sync/${f%.jpg}.png"
  done
  echo "${dst}：$(ls "$dst/rgb_sync" | wc -l | tr -d ' ') 張"
}

# 只清這個測試自己的輸出
for n in "$NAME" "${NAME}-a" "${NAME}-b" "${NAME}-merged"; do
  rm -rf "$ROOT/data/rtabmap_in/$n" "$ROOT/data/export/$n" "$ROOT/data/build/$n"
  rm -f "$ROOT/data/db/${n}_raw.db" "$ROOT/data/db/$n.db"
done
find "$ROOT/data/raw" -maxdepth 1 -type d -name "*_${NAME}-01" -exec rm -rf {} + 2>/dev/null || true

echo "######## 第 1 節：單段 ########"
step "1 假錄影" "$SCAN" record --fake "$TUM" --speed 2 --auto-start --no-preview --name "$NAME"
SEG="$(ls -d "$ROOT"/data/raw/*_"$NAME"-01 | tail -1)"
step "2 轉檔" "$SCAN" convert "$SEG" --size 640x480 --out "$ROOT/data/rtabmap_in/$NAME"
step "3 寫成 RTAB-Map 資料庫" "$SCAN" rtab record-images "$ROOT/data/rtabmap_in/$NAME" --out "$ROOT/data/db/${NAME}_raw.db"
step "4 重算 odometry" "$SCAN" rtab reprocess "$ROOT/data/db/${NAME}_raw.db" --out "$ROOT/data/db/$NAME.db" --odom
step "5 匯出" "$SCAN" rtab export "$ROOT/data/db/$NAME.db" --out "$ROOT/data/export/$NAME" --max-polygons 300000 --texture-count 1
run_ate "單段" "$ROOT/data/export/$NAME/${NAME}_poses.txt"
ATE_SINGLE_CM="$ATE_CM"
first_pose "單段" "$ROOT/data/export/$NAME/${NAME}_poses.txt"
step "6 build" "$SCAN" build "$ROOT/data/export/$NAME" --name "$NAME"
step "7 viewer build" pnpm --dir "$ROOT/viewer" build

echo
echo "######## 第 2 節：兩段重疊合併 ########"
IN="$ROOT/data/rtabmap_in/$NAME"
TOTAL="$(ls "$IN/rgb_sync" | wc -l | tr -d ' ')"
CUT=$(( (TOTAL * 6 + 9) / 10 ))  # 60%，進位
echo "共 ${TOTAL} 幀：a 取第 1–${CUT} 幀，b 取第 $((TOTAL - CUT + 1))–${TOTAL} 幀，重疊 $((2 * CUT - TOTAL)) 幀"
split_dataset "$IN" "$ROOT/data/rtabmap_in/${NAME}-a" 1 "$CUT"
split_dataset "$IN" "$ROOT/data/rtabmap_in/${NAME}-b" $((TOTAL - CUT + 1)) "$TOTAL"
for part in a b; do
  p="${NAME}-${part}"
  step "8 ${part} 段：寫成資料庫" "$SCAN" rtab record-images "$ROOT/data/rtabmap_in/$p" --out "$ROOT/data/db/${p}_raw.db"
  step "9 ${part} 段：重算 odometry" "$SCAN" rtab reprocess "$ROOT/data/db/${p}_raw.db" --out "$ROOT/data/db/$p.db" --odom
done
MERGED="$ROOT/data/db/${NAME}-merged.db"
step "10 合併（不加 --odom）" "$SCAN" rtab reprocess "$ROOT/data/db/${NAME}-a.db" "$ROOT/data/db/${NAME}-b.db" --out "$MERGED"

# 兩端節點屬於不同 map 的連線 = 跨段連線（RTAB-Map db：Node.map_id 是第幾段，Link.from_id／to_id 指向 Node.id）
MAPS="$(sqlite3 -readonly "$MERGED" "SELECT COUNT(DISTINCT map_id) FROM Node;")"
CROSS="$(sqlite3 -readonly "$MERGED" "SELECT COUNT(*) FROM Link l JOIN Node a ON a.id = l.from_id JOIN Node b ON b.id = l.to_id WHERE a.map_id <> b.map_id;")"
echo "合併後的 db：${MAPS} 段，跨段連線 ${CROSS} 條"
if [[ "$CROSS" -eq 0 ]]; then
  echo "兩段沒有接起來" >&2
  exit 1
fi

step "11 匯出合併結果" "$SCAN" rtab export "$MERGED" --out "$ROOT/data/export/${NAME}-merged" --max-polygons 300000 --texture-count 1
run_ate "合併" "$ROOT/data/export/${NAME}-merged/${NAME}-merged_poses.txt"
ATE_MERGED_CM="$ATE_CM"
first_pose "合併" "$ROOT/data/export/${NAME}-merged/${NAME}-merged_poses.txt"
step "12 合併結果 build" "$SCAN" build "$ROOT/data/export/${NAME}-merged" --name "${NAME}-merged"

echo
echo "######## 結果 ########"
echo "單段 ATE ${ATE_SINGLE_CM} cm；合併 ATE ${ATE_MERGED_CM} cm（上限 ${ATE_MAX_CM} cm）；合併 db ${MAPS} 段、跨段連線 ${CROSS} 條"
echo
echo "各步驟耗時與記憶體高峰："
printf '%s' "$TIMINGS"
echo "總耗時 $(((SECONDS - T_START) / 60)) 分 $(((SECONDS - T_START) % 60)) 秒"
echo
echo "資料夾與資料庫大小："
du -sh "$SEG" "$IN" "$ROOT"/data/db/"${NAME}"*.db "$ROOT"/data/export/"${NAME}"*
echo
echo "匯出與遊戲資產的檔案："
ls -lh "$ROOT/data/export/$NAME" "$ROOT/data/build/$NAME" "$ROOT/data/export/${NAME}-merged" "$ROOT/data/build/${NAME}-merged"
echo
echo "完成。看結果：開一個終端機，cd viewer && pnpm dev，網址 http://localhost:5173/?scene=${NAME} 與 http://localhost:5173/?scene=${NAME}-merged"
