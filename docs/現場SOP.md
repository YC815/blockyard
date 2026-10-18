# 現場 SOP

在手機上照順序看。每項都很短。

## 1. 出發前

- 筆電充滿電，帶著充電器。
- 關掉會用到相機的程式：風阻遊戲、閃身步、OrbbecViewer、另一個 RTAB-Map。
- 雙擊 `doctor.command`，輸入電腦密碼。
- 每一行都要是 `[PASS]`，最後一行是「全部通過，可以出發。」。有 `[FAIL]` 就照那一行的說明處理，再跑一次。
- 「磁碟與電量」那一行要寫剩 100 GB 以上。不夠就先清檔案。

## 2. 架設

- 相機用 1/4 吋螺絲夾在筆電螢幕上緣，鏡頭朝前。
- USB-C 線直接插 Mac，不要經過 hub。

## 3. 什麼時候掃

- 挑沒有人的時候。人臉會被掃進去。
- 燈全開。
- 先取得學校同意。

## 4. 怎麼分段

- 每段 3–5 分鐘。一層樓掃不完就切成幾段，不要一段跨兩層樓（樓梯單獨一段）。
  - 原因：回家匯出很慢又吃記憶體。匯出每幀約 0.6 秒（TUM 測試，用 `--max-polygons 300000 --texture-count 1` 量的），所以看幀數。RTAB-Map 主路線是 15 fps：錄 1 分鐘約 900 幀、匯出約 9 分鐘；3 分鐘約 27 分鐘；5 分鐘約 45 分鐘（推算）。
  - 記憶體只量過 TUM 的 2488 幀（相當於 15 fps 錄 2.8 分鐘）：6479 MB。週一清單第 14 項量完 5 分鐘那段，再決定能不能拉長。
- 段名用「樓層-區域」，例如 `1F-穿堂`、`2F-東側`。
- 第一段從好認的地方開始，例如穿堂中央、面向走廊。那裡是整張圖的原點 (0,0,0)。
- 每一段開頭，重掃上一段的結尾約 1 分鐘。
  - 原因：沒有重疊的段，回家接不起來，就不知道兩個空間的相對位置。
- 樓梯單獨一段：
  - 從下層樓梯口開始，到上層樓梯口結束。
  - 燈全開、慢走、轉角慢轉。
  - 鏡頭對著台階和扶手，不要貼著白牆。
  - 不同樓層長得像，回家要用 `scan rtab view` 檢查有沒有把兩層接錯。

## 5. 怎麼走

- 速度約 0.5 公尺／秒，大約一秒走一步。
- 轉身要慢。
- 離牆 1–4 公尺。
- 避開白牆、玻璃、鏡子。鏡頭對到就轉開。
- 樓梯上下都慢慢掃。
- 教室：進去繞一圈再出來。
- 每段最後回到這段的起點。

## 6. 跟丟了

- RTAB-Map 畫面變紅，就是跟丟了。
- 停下來。
- 退回上一個畫面清楚的位置，面向剛剛看過的東西。
- 站著等，直到畫面不紅。

## 7. 開始與結束一段

1. 雙擊 `start.command`，輸入電腦密碼。RTAB-Map 開起來。
2. File → New database（⌘N）。它不會問檔名，直接開始一段。
3. 按左上「▶ Start」，開始走。
4. 走完按「■ Stop」。
5. File → Close database。跳出「Save the new database?」，按 **Save**。
6. 跳出存檔視窗：把檔名改成段名，存進 `data/db/`。預設檔名是日期，例如 `261019-091500.db`，一定要改。
7. 下一段回到第 2 步。
8. 全部掃完，關掉 RTAB-Map 視窗。

**絕不按 Discard**：它會把這一段直接刪掉。Mac 上這顆鈕可能寫成「Don't Save」，也不能按。

這一節依 RTAB-Map 0.23.8 程式內的對話框文字整理，週一測試清單第 7 項實測確認。

### 會跳出來的對話框怎麼按

- 一啟動就問「Some parameters have been set on command line, do you want to set all other RTAB-Map's parameters to default?」：按 **No**。
  - 週一確認這個對話框會不會出現。
- File → New database 時跳出「Creating temporary database」，內容說暫存資料庫已經存在、「click Ignore to delete it」：
  - 意思：上一段沒存好（當掉，或救回後沒改名），`rtabmap.tmp.db` 還在。
  - 按 **Yes** 救回：先跳進度視窗，再跳「Save recovered database」存檔視窗。檔名（預設 `recovered.db`）改成**上一段**的段名，存進 `data/db/`。
  - 存完不會自動開新的一段。再按一次 File → New database，回到第 2 步。
  - 存檔視窗按了取消：救回的內容還留在 `data/db/rtabmap.tmp.db`。在終端機打 `mv -n data/db/rtabmap.tmp.db data/db/<上一段段名>.db` 改名（`-n`：同名檔已存在就不蓋掉）。
  - **絕不按 Ignore**：它會把上一段刪掉。
  - 按 No：什麼都不做，也開不了新的一段。
- 忘了 Close database 就直接關視窗：會跳出同一個「Save the new database?」。照樣按 **Save**，取段名。
- 關視窗時問「unsaved changed settings」之類的設定存檔：跟地圖無關，按 **Save**。按 Cancel 視窗不會關。
- 原則：任何對話框都不要按 Discard、Don't Save、Ignore。

## 8. RTAB-Map 開不了相機時（備援）

1. 雙擊 `record.command`，輸入段名，再輸入電腦密碼。
2. 視窗出現「待機中」。
   - 開始前先用滑鼠點一下預覽視窗，讓它拿到鍵盤。不然空白鍵可能打進終端機。
3. 相機水平對前方，按空白鍵開始錄，先不動 2 秒再走。
   - 備援沒有 IMU，地圖的「上」就是這一段第一幀相機的上方。所以每一段開頭都要水平對前方 2 秒。
4. 走完再按空白鍵，這一段結束。下一段再按一次空白鍵（段名會自動加 `-01`、`-02`）。
5. 全部結束按 Q。不要按視窗的 X。
6. 畫面上出現紅框錯誤：
   - 按空白鍵重新開一段，或
   - 按 Q 結束，再重開 `record.command`。
7. 畫面上的紅字警告：
   - 轉太快、太糊：放慢，轉身慢一點。
   - 深度太少：離牆遠一點（1–4 公尺），避開白牆、玻璃、鏡子。
   - 掉幀了、寫檔來不及（積壓 N/300）、降頻、溫度警告（level N）：按空白鍵結束這一段，等筆電降溫、積壓清掉，再開新的一段。
   - 磁碟只剩 N GB：按空白鍵結束這一段，先清出空間。
   - N 秒沒收到影像（後面可能接一句原因）：相機沒有在送影像，這段時間什麼都沒錄到。檢查 USB 線有沒有鬆。還是沒有就按 Q 結束，重開 `record.command`。
   - 看到不認得的紅字：按空白鍵結束這一段，記下那行字。
   - 結束時如果印出「這一段沒有錄到任何影像」：那一段是空的，檢查 USB 線與相機，重錄。
8. 回家轉檔（RTAB-Map 主路線不用這一步）：
   - `scan convert` 一律加 `--every 2`。備援錄的是 30 fps，抽成 15 fps，幀數才和主路線差不多，匯出才不會慢一倍。
   - `--every 2` 還沒用端到端驗證過，週一清單第 17 項要驗。
   - 段長和主路線一樣：3–5 分鐘。30 fps 錄 3 分鐘約 5400 幀，抽幀後約 2700 幀。
   - 完整指令在 `rtabmap/README.md` 第 5 節。

## 9. 回家

- 處理步驟全部在 `rtabmap/README.md`：主路線看第 4 節，備援看第 5 節。
- 跑得久的指令（`scan rtab reprocess`、`scan rtab export`、`scan build`）前面都加 `caffeinate -i`。原因：Mac 沒人碰會睡著，匯出會停在半路。
- 多段合併：`caffeinate -i scan/.venv/bin/scan rtab reprocess data/db/段A.db data/db/段B.db --out data/db/合併.db`。
  - 列在最前面的那一段，起點就是原點。
  - 備援錄的每一段，要先各自處理成 `.db`，再合併。
- 合併後用 `scan/.venv/bin/scan rtab view data/db/合併.db` 看，接錯的連線刪掉。
- 匯出：`caffeinate -i scan/.venv/bin/scan rtab export data/db/合併.db --max-polygons 300000 --texture-count 1`。旗標一定要加（完整指令在 `rtabmap/README.md` 第 4 節）。很慢：每幀約 0.6 秒（用這組旗標量的），主路線錄 1 分鐘約要 9 分鐘。先讓它跑著。
- 建置：`caffeinate -i scan/.venv/bin/scan build data/export/合併 --name 場景名`。如果印出「注意：」開頭的行：開網頁確認地板是水平的。
- 開網頁：`cd viewer && pnpm dev`，再開 `http://localhost:5173/?scene=場景名`。
