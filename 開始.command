#!/bin/bash
# Finder 雙擊：唯一入口。開管理頁（專案、錄影的段、生成模型、合併、打包匯入、網頁漫遊）。
# 結束：關掉這個視窗（或按 Ctrl+C）。正在跑的生成不會跟著停，排隊中的要等下次打開才會開始。
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"
URL="http://localhost:5273/"
if curl -s -o /dev/null "$URL"; then
  echo "管理頁已經在跑，直接開瀏覽器。"
  open "$URL"
  exit 0
fi
[[ -x scan/.venv/bin/scan ]] || uv sync --directory scan  # 生成模型要用
[[ -d viewer/node_modules ]] || pnpm --dir viewer install
( for _ in $(seq 1 60); do curl -s -o /dev/null "$URL" && break; sleep 1; done; open "$URL" ) &
pnpm --dir viewer dev --port 5273 --strictPort
echo; read -r -p "按 Enter 關閉…" _  # 起不來時錯誤訊息要留在畫面上
