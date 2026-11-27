# 舊管理頁（admin.ts／recpanel.ts）→ 新 UI 對照

入口：`src/main.ts` 沒有 `?scene=` 時動態 import `src/app/mount.tsx`（React 19＋Tailwind v4＋shadcn/ui）。

| 舊功能 | 新位置 |
|---|---|
| 專案選單：切換專案 | 頂列「專案下拉」（TopBar.tsx） |
| 新專案（名稱規則檢查、備註） | 專案下拉「新專案…」→ Dialogs.tsx ProjectForm；無專案時 Home.tsx NoProject |
| 匯入專案包（候選 zip、檢查、衝突逐項／全部選擇） | 頂列「⋯」→ 匯入 → Dialogs.tsx ImportForm |
| 打包（四種模式、大小估計） | 「⋯」→ 打包／給別台電腦算 → Dialogs.tsx PackForm |
| 重新整理 | 「⋯」→ 重新整理 |
| 沒選專案的起始畫面 | Home.tsx NoProject |
| 工作膠囊（跑中進度） | 頂列「工作」按鈕（數字＋轉圈） |
| 工作抽屜：進行中卡片（百分比、預計剩下、已經過、速率、步驟、子進度、即時輸出、完整 log、停止） | JobsSheet.tsx Running |
| 工作抽屜：排隊（預計開始／完成、取消） | JobsSheet.tsx Queued |
| 工作抽屜：紀錄（失敗原因、輸出已存在→刪掉再重做、中斷說明、再跑一次、Finder 顯示、開啟漫遊、警告、顯示全部） | JobsSheet.tsx History／Failure |
| 錄影視窗：段名、/record/start、預覽 300ms、警告、這段結束／下一段、錄完了、結束摘要、相機自檢 | RecordDialog.tsx（側欄「錄新空間」、空間頁「補錄」） |
| 相機自檢（/doctor 輪詢） | 「⋯」→ 相機自檢（開錄影視窗並自動跑）；錄影視窗內也有按鈕 |
| 補錄這個空間 | 空間頁「進階」→ 補錄這個空間 |
| 接區域（選段、排序、取名、衝突檢查） | 側欄場景「＋」→ Dialogs.tsx MergeForm |
| 全部生成掃描版（build-all） | 專案首頁（沒選空間時）「全部量尺寸」 |
| 空間卡片（五種狀態小格、進度條） | 側欄空間清單狀態圖示＋空間頁五格進度條（lib.ts spaceSteps） |
| 生成掃描版（含預估時間） | 主要按鈕「開始量尺寸」；進階每段「開始量尺寸（約 N）」 |
| 快速預覽（含預估時間）／開啟預覽 | 進階每段「快速檢查」「查看」 |
| 刪掉重做（預覽／掃描版）、確認框 | 進階每段「刪掉重做」 |
| 開啟掃描版 | 進階每段「查看」（量尺寸成品） |
| 開啟遊戲版 | 主要按鈕「進去走一圈」、縮圖點擊 |
| 導覽影片：做／重做／看 | 空間頁、場景頁「做導覽影片／看導覽影片」 |
| 畫佈局連結（有 drawing.json 的遊戲版） | 空間頁「畫佈局」；側欄「手畫空間」（輸入名字開 /draw.html） |
| 匯出模型／碰撞模型 .glb | 「輸出」下拉：下載 scene.glb、collision.glb |
| 遊戲版資訊（內容摘要、更新時間、參考掃描、合併模組） | 空間頁標題副行、進階區 |
| 遊戲版是模組（在區域裡）說明與「前往」 | 空間頁說明列＋「前往場景」按鈕 |
| 所在區域 | 進階→所在場景 |
| 警告（量尺寸、預覽、錄影錯誤、不完整） | 空間頁標題下警告框（lib.ts spaceWarnings） |
| 區域頁：開啟、掃描版、遊戲版、導覽、畫佈局、刪掉重接、接法、資料夾 | SceneView.tsx |
| 其他遊戲版（對不到空間） | 自成一個空間，列在側欄 |
| 資料夾路徑 | 進階區／場景頁「資料夾」 |
| 連線狀態、離線提示 | 頂列「連不到伺服器」＋主區頂端提示 |
| 通知（toast） | sonner Toaster |
| 選取記在網址 # | store.tsx（`#空間/名`、`#場景/名`） |
| Esc 關閉 | Radix 預設＋store.tsx（無視窗時取消選取） |
| 輪詢 /state、已經過／剩下每秒倒數 | store.tsx（每 2 秒）、bits.tsx Until／Since |
| 深淺色 | App.tsx 跟系統（`.dark`） |

## 新增（階段 3）
AI 重建／讓 AI 修旗子／複製任務／自動盯旗子（SpaceView.tsx、AiLog.tsx）、輸出 Roblox 模型、設定與環境檢查（SettingsDialog.tsx）、首次提醒列（App.tsx）。

## 已知缺口
- 進階「在 Finder 顯示」呼叫 `POST /api/reveal {project, path}`，後端沒有這支；失敗時改複製路徑並提示。
- 縮圖：沒有專屬縮圖 API，暫用最近一輪 AI 的 compare 圖，沒有就放圖示。
- 「走一圈」進度格的完成條件＝旗子已全部處理且至少修過一支；「輸出」完成需 `GameView.roblox`（後端尚未提供，目前永遠是「可輸出」）。
- AI 報告檔路徑：`report`/`log`/`compare` 以遊戲版資料夾為基準（`遊戲版/<名>/` ＋ 相對路徑），沒有再接 `run.dir`（`dir` 本身已含 `遊戲版/<名>/.ai/<id>`）。
