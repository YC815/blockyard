#!/bin/bash
# Finder 雙擊：用 root 開 RTAB-Map 邊走邊建圖（會問一次電腦密碼）。結束：關掉 RTAB-Map 視窗。
cd "$(dirname "$0")"
exec scripts/start.sh
