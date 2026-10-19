#!/bin/bash
# Finder 雙擊：用 root 開 RTAB-Map 邊走邊建圖（會問一次電腦密碼）。結束：關掉 RTAB-Map 視窗。
cd "$(dirname "$0")/.." || exit 1
scripts/start.sh
code=$?
echo; read -r -p "按 Enter 關閉…" _  # 出錯時訊息要留在畫面上
exit "$code"
