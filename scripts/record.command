#!/bin/bash
# 進階：指令列錄影（平常在管理頁「錄新空間」錄；這支給沒開管理頁、要直接在終端機錄時用，會問一次電腦密碼）。
# 錄進管理頁目前選的專案（data/projects/.current），成品是 data/projects/<專案>/段/<時間>_<段名>-01/raw/。
cd "$(dirname "$0")/.." || exit 1
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"
PROJECT="$(head -n 1 data/projects/.current 2>/dev/null | tr -d '\r')"
if [[ -z "$PROJECT" || ! -d "data/projects/$PROJECT" ]]; then
  echo "還沒有選專案：先在管理頁（http://localhost:5273/）上方建立或選擇專案，再按「開始錄影」。"
  echo; read -r -p "按 Enter 關閉…" _
  exit 1
fi
echo "專案：${PROJECT}"
[[ -x scan/.venv/bin/scan ]] || uv sync --directory scan
read -r -p "段名（例如 2F-東側）：" NAME
caffeinate -dimsu -w $$ &  # 沒人碰 Mac 會睡著，錄到一半就斷了；-w $$：這支腳本結束，caffeinate 跟著結束
sudo scan/.venv/bin/scan record --project "data/projects/${PROJECT}" --name "${NAME:-seg}" --ae-max-ratio 0.3
echo; read -r -p "按 Enter 關閉…" _
