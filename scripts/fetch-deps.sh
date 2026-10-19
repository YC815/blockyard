#!/usr/bin/env bash
# 下載沒有相機時的測試資料（TUM fr3/long_office_household，約 1.6 GB），
# 並把 RTAB-Map 0.23.8（Apple Silicon、macOS Tahoe）裝到 /Applications。已經有的就跳過。
#   bash scripts/fetch-deps.sh                  兩個都裝
#   bash scripts/fetch-deps.sh --rtabmap-only   只裝 RTAB-Map（別台電腦幫忙算模型時用）
set -euo pipefail
RTABMAP_ONLY=0
if [[ "${1:-}" == "--rtabmap-only" ]]; then RTABMAP_ONLY=1; fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TUM_DIR="$ROOT/data/datasets/tum"
TUM_NAME="rgbd_dataset_freiburg3_long_office_household"
DMG_DIR="$ROOT/data/downloads"
DMG="$DMG_DIR/RTABMap-0.23.8-Darwin-Tahoe-Apple-Silicon.dmg"
DMG_URL="https://github.com/introlab/rtabmap/releases/download/0.23.8/RTABMap-0.23.8-Darwin-Tahoe-Apple-Silicon.dmg"

mkdir -p "$TUM_DIR" "$DMG_DIR"

if [[ $RTABMAP_ONLY -eq 0 && ! -d "$TUM_DIR/$TUM_NAME" ]]; then
  echo "下載 TUM 測試資料…"
  curl -fL --retry 3 -o "$TUM_DIR/$TUM_NAME.tgz" "https://cvg.cit.tum.de/rgbd/dataset/freiburg3/$TUM_NAME.tgz"
  tar -xzf "$TUM_DIR/$TUM_NAME.tgz" -C "$TUM_DIR"
  rm "$TUM_DIR/$TUM_NAME.tgz"
fi

if [[ ! -d /Applications/RTABMap.app ]]; then
  echo "下載並安裝 RTAB-Map 0.23.8…"
  [[ -f "$DMG" ]] || curl -fL --retry 3 -o "$DMG" "$DMG_URL"
  MNT="$(mktemp -d)"
  hdiutil attach -nobrowse -readonly -mountpoint "$MNT" "$DMG" >/dev/null
  if [[ ! -d "$MNT/RTABMap.app" ]]; then
    echo "dmg 裡找不到 RTABMap.app，內容：" >&2
    ls "$MNT" >&2
    hdiutil detach "$MNT" >/dev/null
    exit 1
  fi
  cp -R "$MNT/RTABMap.app" /Applications/
  hdiutil detach "$MNT" >/dev/null
fi

echo "RTAB-Map app 內附的命令列工具："
ls /Applications/RTABMap.app/Contents/bin 2>/dev/null | grep rtabmap || echo "（Contents/bin 沒有工具）"
echo "完成。"
