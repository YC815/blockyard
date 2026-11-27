#!/bin/bash
# Finder 雙擊：開 Blockyard（管理頁＋網頁漫遊的桌面 app）。沒有 app 就先做一個。
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"
[[ -x scan/.venv/bin/scan ]] || uv sync --directory scan  # 生成模型要用
[[ -d viewer/node_modules ]] || pnpm --dir viewer install
[[ -d Blockyard.app ]] || bash scripts/make-app.sh || { echo; read -r -p "做 app 失敗，按 Enter 關閉…" _; exit 1; }
open Blockyard.app
