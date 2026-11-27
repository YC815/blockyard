#!/usr/bin/env bash
# 遊戲版 → Roblox Studio 要的檔 → <專案>/遊戲版/<名>/roblox/（school.glb、parts.json、apply_colors.luau；後續步驟見 scan/tools/game/roblox.py 檔頭）。已經有了就換掉。
#   bash scripts/game-roblox.sh data/projects/<專案> <遊戲版名>
# 輸出格式同 game-build.sh：「總步驟 N」、「== i 名稱」、「-- i 名稱：…」、失敗印「失敗：」、最後一行開頭「完成。」。
set -euo pipefail
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"

[[ $# -eq 2 ]] || { echo "用法：bash scripts/game-roblox.sh data/projects/<專案> <遊戲版名>" >&2; exit 2; }
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GAME="$(cd "$1" && pwd)/遊戲版/$2"
[[ -f "$GAME/模型/scene.glb" ]] || { echo "失敗：遊戲版 $2 還沒建好（缺 模型/scene.glb）" >&2; exit 1; }

T0=$SECONDS
echo "Roblox 輸出：遊戲版 $2"
echo "總步驟 1"
echo
echo "== 1 輸出 Roblox 檔（$(date +%H:%M) 開始）"
rm -rf "$GAME/roblox"
"$ROOT/scan/.venv/bin/python" "$ROOT/scan/tools/game/roblox.py" split "$GAME/模型" "$GAME/roblox" || { rc=$?; echo "失敗：輸出 Roblox 檔（結束碼 ${rc}）" >&2; exit "$rc"; }
echo "-- 1 輸出 Roblox 檔：$((SECONDS - T0)) 秒"
echo
echo "完成。輸出：${GAME#"$ROOT/"}/roblox"
