#!/usr/bin/env bash
# 管理頁的打包工作（viewer/jobs.ts 排的）：在 <目錄> 執行 zip -r -X，zip 裡最上層是 <資料夾>。
# 先寫成 <輸出>.partial.zip，成功才改名，失敗或被停止不會留下半個 zip。
#   bash pack.sh <輸出.zip> <目錄> <資料夾> <暫存資料夾（做完刪掉；沒有給空字串）> [zip -x 排除樣式…]
# 輸出格式照管理頁的合約（docs/資料結構.md）：總步驟、== 開始、-- 結束、失敗：、最後一行開頭「完成。」。
set -euo pipefail
[[ $# -ge 4 ]] || { echo "用法：bash pack.sh <輸出.zip> <目錄> <資料夾> <暫存資料夾或空字串> [排除樣式…]" >&2; exit 2; }
OUT="$1"
DIR="$2"
TOP="$3"
STAGING="$4"
shift 4
TMP="${OUT%.zip}.partial.zip"

cleanup() {
  rm -f "$TMP"
  if [[ -n "$STAGING" ]]; then rm -rf "$STAGING"; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "打包 ${DIR}/${TOP} → ${OUT}"
echo "總步驟 1"
echo
echo "== 1 打包（$(date +%H:%M) 開始）"
t0=$SECONDS
mkdir -p "$(dirname "$OUT")"
rm -f "$TMP"
cd "$DIR"
rc=0
if [[ $# -gt 0 ]]; then
  zip -r -X "$TMP" "$TOP" -x "$@" || rc=$?
else
  zip -r -X "$TMP" "$TOP" || rc=$?
fi
if [[ $rc -ne 0 ]]; then
  echo "失敗：打包（zip 結束碼 ${rc}）" >&2
  exit "$rc"
fi
mv "$TMP" "$OUT"
echo "-- 1 打包：$((SECONDS - t0)) 秒，$(du -h "$OUT" | cut -f1 | tr -d ' ')"
echo
echo "完成。${OUT}"
