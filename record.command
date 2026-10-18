#!/bin/bash
# Finder 雙擊：備援錄影（RTAB-Map 開不了相機時用；會問一次電腦密碼）。
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"
[[ -x scan/.venv/bin/scan ]] || uv sync --directory scan
read -r -p "段名（例如 2F-東側）：" NAME
caffeinate -dimsu -w $$ &  # 沒人碰 Mac 會睡著，錄到一半就斷了；-w $$：這支腳本結束，caffeinate 跟著結束
sudo scan/.venv/bin/scan record --name "${NAME:-seg}" --ae-max-ratio 0.3
echo; read -r -p "按 Enter 關閉…" _
