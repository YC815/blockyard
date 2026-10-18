#!/bin/bash
# Finder 雙擊：出發前相機自檢（會問一次電腦密碼）。
cd "$(dirname "$0")"
[[ -x scan/.venv/bin/scan ]] || /opt/homebrew/bin/uv sync --directory scan
sudo scan/.venv/bin/scan doctor
echo; read -r -p "按 Enter 關閉…" _
