#!/usr/bin/env bash
# 一輪 AI 重建（規劃 → 分工 → 建模 → 對照圖）。agent 指令範本來自管理頁的設定。輸出格式同 game-build.sh。
#   bash scripts/game-ai.sh <遊戲版空間資料夾> <段或場景資料夾> new|notes <同時幾個> <agent 指令範本>
set -euo pipefail
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"

[[ $# -eq 5 ]] || { echo "用法：bash scripts/game-ai.sh <遊戲版資料夾> <段或場景資料夾> new|notes <N> <指令範本>" >&2; exit 2; }
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec "$ROOT/scan/.venv/bin/scan" game ai "$1" --source "$2" --mode "$3" --parallel "$4" --cmd "$5"
