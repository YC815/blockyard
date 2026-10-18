#!/bin/bash
# Finder 雙擊：備援錄影（RTAB-Map 開不了相機時用；會問一次電腦密碼）。
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"
[[ -x scan/.venv/bin/scan ]] || uv sync --directory scan
read -r -p "段名（例如 2F-東側）：" NAME
sudo scan/.venv/bin/scan record --name "${NAME:-seg}" --ae-max-ratio 0.3
echo; read -r -p "按 Enter 關閉…" _
