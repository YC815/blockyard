#!/bin/bash
# 進階：指令列相機自檢（平常在管理頁「錄新空間」按「相機自檢」；這支在終端機跑，會問一次電腦密碼）。
cd "$(dirname "$0")/.." || exit 1
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"
[[ -x scan/.venv/bin/scan ]] || uv sync --directory scan
sudo scan/.venv/bin/scan doctor
echo; read -r -p "按 Enter 關閉…" _
