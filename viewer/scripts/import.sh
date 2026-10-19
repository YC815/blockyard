#!/usr/bin/env bash
# 管理頁的匯入工作（viewer/jobs.ts 排的）：zip 先解壓到暫存資料夾，再一項一項搬（改名）進專案。
# 中途失敗或被停止：已經搬進去的搬回去、被覆蓋的放回來，不留半成品；暫存資料夾一律刪掉。
#   bash import.sh <zip> <暫存資料夾> <zip 裡的專案路徑> <專案資料夾> new
#   bash import.sh <zip> <暫存資料夾> <zip 裡的專案路徑> <專案資料夾> merge [add:<相對路徑>|overwrite:<相對路徑>|keep:<相對路徑> …]
# new：專案還不存在，整個搬過去（不帶 工作紀錄/，別台電腦的紀錄在這裡沒有意義，排隊中的還會被這邊拿去跑）。
# merge：add 本地沒有才搬、overwrite 蓋掉本地、keep 保留本地（只是印出來）。
# 暫存資料夾要跟專案在同一個磁碟（jobs.ts 放在 data/projects/.import-<id>），mv 才是改名、一步完成。
# 訊息裡變數後面緊接全形字一律寫成 ${名稱}：bash 3.2 會把全形字的位元組算進變數名稱。
set -euo pipefail
[[ $# -ge 5 ]] || { echo "用法：bash import.sh <zip> <暫存資料夾> <zip 裡的專案路徑> <專案資料夾> new|merge [動作:路徑…]" >&2; exit 2; }
ZIP="$1"
TMP="$2"
SRC="$TMP/x/$3"
DEST="$4"
MODE="$5"
shift 5
OLD="$TMP/old"
DONE=0
MOVED=()  # 搬進去的：「a:<路徑>」新加的、「o:<路徑>」覆蓋的（舊的在 $OLD/<路徑>）

rollback() {  # 照相反順序把搬進去的拿掉、被覆蓋的放回去；有一步失敗回傳 1
  local i spec rel bad=0
  for ((i = ${#MOVED[@]} - 1; i >= 0; i--)); do
    spec="${MOVED[$i]}"
    rel="${spec#*:}"
    rm -rf "${DEST:?}/$rel" || bad=1
    if [[ "${spec%%:*}" == "o" ]]; then mv "$OLD/$rel" "$DEST/$rel" || bad=1; fi
    echo "已復原：${rel}"
  done
  return $bad
}
cleanup() {
  if [[ $DONE -ne 1 ]] && ! rollback; then
    echo "復原沒有完全成功，請檢查 ${DEST}；被覆蓋的舊檔留在 ${OLD}" >&2
    return
  fi
  rm -rf "$TMP"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "匯入 ${ZIP} → ${DEST}"
echo "總步驟 2"
echo
echo "== 1 解壓縮（$(date +%H:%M) 開始）"
t0=$SECONDS
rm -rf "$TMP"
mkdir -p "$TMP/x"
rc=0
unzip -q "$ZIP" -d "$TMP/x" || rc=$?
if [[ $rc -ne 0 ]]; then
  echo "失敗：解壓縮（unzip 結束碼 ${rc}）" >&2
  exit 1
fi
[[ -f "$SRC/project.json" ]] || { echo "失敗：zip 裡沒有 ${3}/project.json" >&2; exit 1; }
echo "-- 1 解壓縮：$((SECONDS - t0)) 秒"
echo
echo "== 2 搬進專案（$(date +%H:%M) 開始）"
t0=$SECONDS
if [[ "$MODE" == "new" ]]; then
  [[ ! -e "$DEST" ]] || { echo "失敗：專案 ${DEST} 已經存在（排隊時還沒有），重新匯入一次就會改成逐段合併" >&2; exit 1; }
  rm -rf "$SRC/工作紀錄"
  mkdir -p "$(dirname "$DEST")"
  mv "$SRC" "$DEST"
  DONE=1
  echo "建立專案：${DEST}"
  for d in "$DEST"/段/* "$DEST"/場景/*; do
    if [[ -d "$d" ]]; then echo "搬入：${d#"$DEST"/}"; fi
  done
else
  [[ -d "$DEST" ]] || { echo "失敗：專案 ${DEST} 不見了" >&2; exit 1; }
  for spec in "$@"; do
    action="${spec%%:*}"
    rel="${spec#*:}"
    from="$SRC/$rel"
    to="$DEST/$rel"
    case "$action" in
      keep)
        echo "保留本地：${rel}"
        ;;
      add)
        if [[ ! -e "$from" ]]; then echo "略過：${rel}（zip 裡沒有）"; continue; fi
        if [[ -e "$to" ]]; then echo "保留本地：${rel}（排隊時本地還沒有，現在有了）"; continue; fi
        mkdir -p "$(dirname "$to")"
        mv "$from" "$to"
        MOVED+=("a:$rel")
        echo "搬入：${rel}"
        ;;
      overwrite)
        if [[ ! -e "$from" ]]; then echo "略過：${rel}（zip 裡沒有）"; continue; fi
        if [[ -e "$to" ]]; then
          mkdir -p "$(dirname "$OLD/$rel")"
          mv "$to" "$OLD/$rel"
          MOVED+=("o:$rel")
        else
          MOVED+=("a:$rel")
        fi
        mkdir -p "$(dirname "$to")"
        mv "$from" "$to"
        echo "覆蓋：${rel}"
        ;;
      *)
        echo "失敗：不認得的動作 ${spec}" >&2
        exit 1
        ;;
    esac
  done
  DONE=1
fi
echo "-- 2 搬進專案：$((SECONDS - t0)) 秒"
echo
echo "完成。匯入到 ${DEST}"
