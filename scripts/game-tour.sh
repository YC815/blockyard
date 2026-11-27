#!/usr/bin/env bash
# 遊戲版的導覽影片 → <專案>/遊戲版/<名>/導覽/tour.mp4（鏡頭 shots.json、平面圖 plan.png）。已經有了就整個換掉。
#   bash scripts/game-tour.sh data/projects/<專案> <遊戲版名>
# 輸出格式同 build-raw.sh：「總步驟 N」、「== i 名稱」、「-- i 名稱：…」、渲染進度「n/N」、失敗印「失敗：」、最後一行開頭「完成。」。
set -euo pipefail
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"

[[ $# -eq 2 ]] || { echo "用法：bash scripts/game-tour.sh data/projects/<專案> <遊戲版名>" >&2; exit 2; }
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCAN="$ROOT/scan/.venv/bin/scan"
GAME="$(cd "$1" && pwd)/遊戲版/$2"
[[ -f "$GAME/模型/scene.json" && -f "$GAME/instances.fit.json" ]] || { echo "失敗：遊戲版 $2 還沒建好（缺 模型/scene.json 或 instances.fit.json）" >&2; exit 1; }

T0=$SECONDS
echo "導覽影片：遊戲版 $2"
echo "總步驟 1"
echo
echo "== 1 渲染導覽影片（$(date +%H:%M) 開始）"
"$SCAN" game tour "$GAME" || { rc=$?; echo "失敗：渲染導覽影片（結束碼 ${rc}）" >&2; exit "$rc"; }
echo "-- 1 渲染導覽影片：$((SECONDS - T0)) 秒"
# 沒有縮圖就從影片三分之一處截一張（走一圈按 Esc 時會換成使用者自己的角度）
if [[ ! -f "$GAME/thumb.jpg" ]] && command -v ffmpeg >/dev/null; then
  DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$GAME/導覽/tour.mp4" 2>/dev/null || echo 0)
  ffmpeg -v error -y -ss "$(awk -v d="$DUR" 'BEGIN{print d/3}')" -i "$GAME/導覽/tour.mp4" -frames:v 1 -vf scale=960:-2 -q:v 4 "$GAME/thumb.jpg" || true
fi
echo
echo "完成。影片：${GAME#"$ROOT/"}/導覽/tour.mp4"
