#!/usr/bin/env bash
# 遊戲版重建 → <專案>/遊戲版/<名>/模型/（scene.glb、collision.glb、scene.json）＋instances.fit.json。已經有了就整個換掉。
#   bash scripts/game-build.sh data/projects/<專案> <遊戲版名> [<掃描資料夾，相對專案：段/<段> 或 場景/<場景>；預設 場景/<遊戲版名>>]
# 輸出格式同 game-tour.sh：「總步驟 N」、「== i 名稱」、「-- i 名稱：…」、失敗印「失敗：」、最後一行開頭「完成。」。
set -euo pipefail
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"

[[ $# -ge 2 && $# -le 3 ]] || { echo "用法：bash scripts/game-build.sh data/projects/<專案> <遊戲版名> [<段/… 或 場景/…>]" >&2; exit 2; }
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCAN="$ROOT/scan/.venv/bin/scan"
PROJ="$(cd "$1" && pwd)"
GAME="$PROJ/遊戲版/$2"
[[ -f "$GAME/instances.json" ]] || { echo "失敗：遊戲版 $2 沒有 instances.json" >&2; exit 1; }
SRC="$PROJ/${3:-場景/$2}"
[[ -d "$SRC" ]] || { echo "失敗：找不到掃描 $SRC" >&2; exit 1; }

T0=$SECONDS
echo "遊戲版重建：$2"
echo "總步驟 1"
echo
echo "== 1 重建遊戲版（$(date +%H:%M) 開始）"
"$SCAN" game build "$SRC" --instances "$GAME/instances.json" --out "$GAME/模型" || { rc=$?; echo "失敗：重建遊戲版（結束碼 ${rc}）" >&2; exit "$rc"; }
echo "-- 1 重建遊戲版：$((SECONDS - T0)) 秒"
echo
echo "完成。模型：${GAME#"$ROOT/"}/模型"
