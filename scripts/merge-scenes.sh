#!/usr/bin/env bash
# 把專案裡幾段合併成一個場景 → <專案>/場景/<場景名>/（結構見 docs/資料結構.md）。
# 每段都要先生成正式模型（有 map.db）。列在最前面的段是座標原點。
# 各段要拍到別段的一部分（不一定是上一段：順序不影響，每輪挑接得上的先接），有一段跟其他段都找不到重疊會失敗。
#   caffeinate -i bash scripts/merge-scenes.sh data/projects/<專案> <場景名> <段資料夾A> <段資料夾B> [...]
# 跑完寫 <場景>/場景.json：segments（順序）、created、model（耗時、警告）。
# 輸出格式同 build-raw.sh：「總步驟 N」、「== i 名稱」、「-- i 名稱：…」、失敗印「失敗：」、最後一行開頭「完成。」。
# 對齊不用 RTAB-Map 合併 db：它的跨段閉環在跨域＋跨域小空間上三次只接上一次。見 scan/src/scan/merge.py。
# 以前合併過（原點相同）的段沿用舊場景的對齊，只比新加的段。
# 融合用快速模式（3 cm、不烘貼圖）：合併場景只給遊戲版量格局、對齊，不看掃描版。
set -euo pipefail
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"
unset SCAN_DATA_DIR

[[ $# -ge 4 ]] || { echo "用法：bash scripts/merge-scenes.sh data/projects/<專案> <場景名> <段資料夾A> <段資料夾B> [...]" >&2; exit 2; }
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCAN="$ROOT/scan/.venv/bin/scan"
PY="$ROOT/scan/.venv/bin/python"
PROJ="$(cd "$1" && pwd)"
NAME="$2"
shift 2
SCENE="$PROJ/場景/$NAME"
OUT="$SCENE/模型"
EXPORT="$SCENE/export.partial"  # merge 先寫這裡，build 完再搬進 $OUT/export（build 會整個換掉 ${OUT}）
[[ -f "$PROJ/project.json" ]] || { echo "失敗：${PROJ} 不是專案資料夾（沒有 project.json）" >&2; exit 1; }
[[ -x "$SCAN" ]] || { echo "失敗：找不到 ${SCAN}：先 uv sync --directory scan" >&2; exit 1; }

SEGS=()
for s in "$@"; do
  d="$PROJ/段/$s"
  [[ -f "$d/map.db" && -f "$d/raw/frames.csv" ]] || { echo "失敗：段 ${s} 還沒有正式模型（缺 map.db 或 raw/），先生成" >&2; exit 1; }
  SEGS+=("$d")
done
if [[ -e "$OUT" ]]; then
  echo "場景 ${NAME} 的輸出已經存在，要重做先刪掉：" >&2
  echo "  rm -rf '$OUT'" >&2
  exit 1
fi

T_START=$SECONDS
step() {  # step 編號 名稱 指令…
  local i="$1" label="$2" t0=$SECONDS rc=0
  shift 2
  echo
  echo "== ${i} ${label}（$(date +%H:%M) 開始）"
  "$@" || rc=$?
  if [[ $rc -ne 0 ]]; then
    echo "失敗：${label}（結束碼 ${rc}）" >&2
    exit "$rc"
  fi
  echo "-- ${i} ${label}：$((SECONDS - t0)) 秒"
}

echo "合併 $* → 場景 ${NAME}"
echo "總步驟 2"
mkdir -p "$SCENE"
rm -rf "$EXPORT"
step 1 "對齊並融合" "$SCAN" merge "${SEGS[@]}" --name "$NAME" --out "$EXPORT" --preview
step 2 "build" "$SCAN" build "$EXPORT" --name "$NAME" --out "$OUT" --imu "${SEGS[0]}/raw"
mv "$EXPORT" "$OUT/export"

"$PY" - "$SCENE/場景.json" "$((SECONDS - T_START))" "$@" <<'PY'
import json, sys
from datetime import datetime
from pathlib import Path
path, secs, segs = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3:]
now = datetime.now().isoformat(timespec="seconds")
data = json.loads(path.read_text()) if path.exists() else {}
data.update(segments=segs, model={"finished": now, "seconds": secs, "warnings": []})
data.setdefault("created", now)
tmp = path.with_suffix(".json.tmp")
tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
tmp.replace(path)
PY

echo
echo "總耗時 $(((SECONDS - T_START) / 60)) 分 $(((SECONDS - T_START) % 60)) 秒"
echo "完成。看結果：http://localhost:5173/?scene=${OUT#"$ROOT/data/projects/"}"
