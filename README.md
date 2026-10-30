# 校園 3D 掃描

用 Orbbec Gemini 336L 接 MacBook，手持走過學校室內（走廊、樓梯、教室），掃成可以做遊戲的 3D 模型，再用網頁第一／第三人稱走一遍驗收。

## 流程

```
現場   336L ──USB3── MacBook
         管理頁選專案 →「開始錄影」（scripts/record.command）：scan record → data/projects/<專案>/段/<時間>_<段名>/raw/
         管理頁「快速預覽」：3 cm 粗網格，幾分鐘，現場看哪裡沒掃到
         （scripts/start.command 的 RTAB-Map 現場建圖：336L 接不上，不使用）

回家   管理頁「生成模型」＝ scripts/build-raw.sh <段資料夾>（以下都在那一段的資料夾裡）：
         1 scan convert --every 2           30 fps 抽成 15 fps → work/rtabmap_in/
         2 scan rtab record-images          → work/raw.db
         3 scan rtab reprocess --odom       重算軌跡（中間幀也存）→ map.db
           scan rtab bridge                 跟丟一兩幀就另開的地圖，用陀螺儀接回去
           scan rtab gravity                用 IMU 補重力連線，並把整張地圖的起點轉正
           scan rtab loops                  在整張地圖補找閉環（位置近、時間隔很遠的關鍵幀）
           scan rtab check                  檢查有沒有跟丟或轉歪（印「警告：」）
         4 scan fuse                        全部幀 TSDF 融合＋原始照片烘貼圖
         5 scan build --imu                 用 IMU 校正地板、切塊、碰撞網格 → 模型/（預覽是 預覽/）
       管理頁「合併」＝ scripts/merge-scenes.sh <專案> <場景名> <段…>：
           scan merge                       各段自動對齊成同一套座標、一起融合 → 場景/<場景名>/模型/
         ↓
       viewer           → 瀏覽器走一圈
```

每個階段只靠檔案交接，可以單獨重跑。

## 現場：你要做什麼

在 Finder 雙擊專案最上層的 `開始.command`，會打開管理頁（`http://localhost:5273/`）。之後都在這頁操作：

1. 上方先選專案，沒有就按「新專案」建一個（`data/projects/<專案>/`，整包複製就能帶走，結構見 `docs/資料結構.md`）。錄影會錄進目前選的專案。
2. 出發前按「相機自檢」。全部 `[PASS]` 才出發。
3. 按「開始錄影」錄一段，會先問段名，錄到 `<專案>/段/<時間>_<段名>-01/`。
4. 錄完那段會出現在「段」，按「快速預覽」：粗網格，3 分半的錄影約 4–5 分鐘，用來看哪裡沒掃到。
5. 回家按「生成模型」（或「全部生成」把還沒做的段都排進去）：前 3 步沿用預覽的，只多跑融合。幾段要接起來，在段卡片勾「合併」、到右邊調順序（第一段是座標原點）、取場景名。
6. 要給別人或帶走：「打包」選「只帶模型」或「連原始錄影一起」，zip 放在 `data/exports/`。要給比較快的 Mac 算：選「給別台電腦算」，那邊照 zip 裡的「給處理的人看.txt」做完、打包「傳回成品」（模型＋合併要用的 map.db，不含原始錄影）傳回來，再用「匯入」放回來（兩邊都有的會問要保留哪一份）。

「相機自檢」「開始錄影」要開相機（root），會開一個終端機視窗，輸入電腦密碼後開始。也可以直接雙擊 `scripts/` 裡的 `doctor.command`、`record.command`（錄進 `data/projects/.current` 記的專案）。

生成、合併、打包、匯入、遊戲版的導覽影片都在背景排隊跑，一次跑一個，看得到第幾步、預估剩下時間與 log。成品已經有了要重做，按「刪掉重做」（只刪那一段的 `預覽/` 或 `模型/`）。工作紀錄在 `<專案>/工作紀錄/`。

`scripts/start.command`：RTAB-Map 現場建圖，336L 目前接不上（RTAB-Map 內附 Orbbec SDK 2.8.7 的彩色串流起不來），不使用。

怎麼走、怎麼分段：`docs/現場SOP.md`。第一次拿到相機要照 `docs/週一測試清單.md` 驗證。

## 回家：怎麼處理

平常只用管理頁。指令列等同：

```bash
caffeinate -i bash scripts/build-raw.sh data/projects/<專案>/段/<段資料夾>             # 正式模型 → 模型/，3 分半的錄影約 9 分鐘
bash scripts/build-raw.sh --preview data/projects/<專案>/段/<段資料夾>                     # 快速預覽 → 預覽/
caffeinate -i bash scripts/merge-scenes.sh data/projects/<專案> <場景名> <段資料夾A> <段資料夾B>   # 合併，第一個是原點
```

跑得久的前面加 `caffeinate -i`：Mac 沒人碰會睡著，會停在半路。

**log 裡的「警告：」**（管理頁用黃色標出來）：

- 「第 a–b 秒跟丟後沒有接回來」：那一段不會進模型，要補掃。常見原因是鏡頭對著白牆或天花板、轉太快。
- 「軌跡轉歪了，第 a–b 秒…」：那附近的牆或地板會是斜的。重錄那一段，轉身時放慢。

**合併**：每一段都要拍到前一段拍過的地方（例如從上一段的終點開始），找不到重疊會失敗。對齊是自己做的（找拍到同一處的關鍵幀、用深度算相對位置、多組投票），不用 RTAB-Map 合併 db：它的跨段閉環在跨域＋跨域小空間上三次只接上一次。

**為什麼這樣做**（2026-10-19 跨域實測，細節在 `rtabmap/README.md` 第 8 節）：

- 模型用 TSDF 融合全部幀、再用原始 1280×720 照片逐面烘貼圖，不用 `rtabmap-export`：後者只拿關鍵幀、每 4×4 像素取 1 點再擬合曲面，牆面波浪；貼圖把每張照片縮到約 140 px 寬拼成一張，很糊。
- 重力連線：RTAB-Map 讀影像資料夾時不讀 IMU，自己補。沒補時跨域小空間有一段轉歪 22°（一面牆倒下來），補了降到 7°。只加在關鍵幀：中間幀也加會把相鄰幀拉開，地板融合出兩層。
- 起點轉正（`scan rtab gravity`）：RTAB-Map 的地圖座標是第一幀相機，開頭相機俯仰多少整張圖就歪多少；最佳化時第一個節點固定，重力連線只能把後面扭過去。走廊開頭往下俯 42°，有 25% 的位姿被扭成上下顛倒；先整張轉正後偏差中位 1.4°。
- 補閉環（`scan rtab loops`，rtabmap-detectMoreLoopClosures 半徑 2 m、60°、5 輪）：重算軌跡找到的閉環太少時軌跡會慢慢漂。自主教室地板 4 分鐘往上飄 25 cm、14.7% 的地板格有兩層，補完 1.9–3.4%。工具存檔會因字典撞號以 FATAL 結束，所以在副本上跑、只把新閉環複製回來。
- 只融合 2 m 內的深度：遠處雙目深度有偏差，地板會變厚、疊層。
- 重算軌跡跟丟後自動重開一段（`Odom/ResetCountdown`），並靠閉環接回；不然跟丟一次，後面整段報廢。
- 接回跟丟的地圖（`scan rtab bridge`）：重開時 RTAB-Map 沿用上一幀的位置卻不連線，閉環沒接上就整段進不了模型（自主教室：第 19 秒甩鏡頭一幀沒對上，後面 6 分鐘全丟，模型只剩前 19 秒）。跟丟 2 秒內的直接連回去：轉動用陀螺儀積分（和 odometry 比，0.5 秒內差中位 0.5°）、平移當 0。補完自主教室 5713 幀全部進模型。

## 給別人用自己的方法重建

```bash
scan/.venv/bin/scan share data/projects/<專案> --out data/exports/<名字>.zip   # 預設：有正式模型的全部段與場景
```

每段：scene.glb（貼圖轉 WebP）、每秒最清楚的一張關鍵幀（去畸變）、對齊到彩色的深度（毫米）、每張的相機位姿（跟 scene.glb 同座標）；場景：合併模型＋各段換到場景座標的矩陣。不含原始錄影與 map.db，5 段約 1 GB（原始錄影 31 GB）。格式寫在包裡的 README.txt。

## 網頁漫遊

雙擊 `開始.command`，在管理頁選專案，按段卡片的「開啟預覽／開啟模型」或「場景」的「開啟」，新分頁就會開網頁漫遊。網址是 `http://localhost:5273/?scene=<場景 ID>`，場景 ID 是 `data/projects/` 底下的相對路徑（例如 `學校/段/20261019-083015_跨域-01/模型`、`學校/場景/跨域合併/模型`），放進網址要 URL 編碼。手動啟動：`cd viewer && pnpm install && pnpm dev`。專案資料夾換地方：啟動前設環境變數 `SCAN_BUILD_DIR`。

點畫面開始（滑鼠鎖定，Esc 放開）。按鍵：

- 滑鼠：看
- `WASD`：走
- `Shift`：跑
- `Space`：跳（約 0.9 m 高）
- `C`：蹲下／站起。蹲下時碰撞體高 0.6 m，可以鑽桌子底下；上方有東西時站不起來
- `V`：切換第一／第三人稱。第三人稱看得到碰撞膠囊
- `F`：飛行（穿牆）。飛行時 `E` 上、`Q` 下
- `R`：回出生點
- `H`：顯示／隱藏說明

出生點下方沒掃到地板時會自動切成飛行，飛到有地板的地方按 `F` 切回走路。

實測行為：

- 跳：輕點 `Space` 同時往前走，桌高 0.95 m 以下跳得上去，1.0 m 以上跳不上去。按住 `Space` 沒有幫助。
- 走路會自動跨上 28 cm 以下的台階，所以樓梯走得上去。
- 只踩到桌子邊緣（腳大半在桌外）會滑下來，這是刻意的。
- 頂著很陡的雜物或斜面一直走，畫面會上下晃。這是碰撞的已知限制，不是掃描壞掉，往旁邊走開就好。

## 座標

- 單位公尺，Y 朝上，地板已校正水平（`scan build` 做的）。
- 原點是第一段的起點：第一段開始時相機所在的位置。相機離地大約一個人的高度，所以地板的 Y 是負的。
- 多段合併時，`scan rtab reprocess` 指令裡列在最前面的那一段是第一段（TUM 實測：換順序，原點就跟著換）。
- 網頁漫遊的 HUD 會顯示目前座標。
- 分開掃的段要有重疊才能合併成同一套座標。

## 資料夾在哪

```
scaner_school/
├── 開始.command    雙擊：管理頁（唯一入口）
├── scan/        Python 3.12（uv）：scan 指令
├── rtabmap/     RTAB-Map 參數（params.toml）與用法（README.md）
├── viewer/      管理頁與網頁漫遊（Vite、TypeScript、Three.js）
├── scripts/     doctor.command、record.command（管理頁按鈕開的）、build-raw.sh、merge-scenes.sh、game-tour.sh（管理頁生成／合併／導覽影片用的）、
│                start.command＋start.sh（RTAB-Map 現場建圖，不使用）、fetch-deps.sh、e2e-tum.sh（端到端測試）
├── docs/        資料結構.md、現場SOP.md、週一測試清單.md（舊）、設計與計畫（superpowers/）
└── data/        不進 git
    ├── projects/    專案：每個專案一個資料夾，段、場景、工作紀錄都在裡面（結構見 docs/資料結構.md）
    ├── exports/     管理頁「打包」的 zip
    ├── datasets/    TUM 測試資料
    ├── doctor/      doctor.png、device.json
    └── rtabmap_home/、rtabmap_ini/  RTAB-Map 的設定與暫存
```

## 開發與測試

```bash
cd scan && uv run pytest                  # Python 測試
cd viewer && pnpm test && pnpm build     # 網頁測試與打包
caffeinate -i bash scripts/e2e-tum.sh > data/e2e.log 2>&1   # 端到端（TUM 資料集，不用相機），約 65 分鐘
```

`scripts/e2e-tum.sh` 會跑完整條管線兩遍：單段，以及把同一段切成兩個重疊的資料集再合併。ATE 超過 15 cm 或兩段沒有接起來，腳本就失敗。要先跑 `bash scripts/fetch-deps.sh` 下載 TUM 資料與 RTAB-Map。實測數字在 `docs/週一測試清單.md` 的「已驗證」。

需要相機的指令（`doctor`、`camset`、不加 `--fake` 的 `record`）在 macOS 要 root：用 `sudo scan/.venv/bin/scan …`，不要用 `sudo uv run`。

## 已知限制

- RTAB-Map 現場建圖（`scripts/start.command`）接不上 336L：它內附的 Orbbec SDK 2.8.7 開不起彩色串流（我們錄影用的 2.9.3 正常）。只用錄影＋回家處理。
- 正式模型每段約錄影長度的 2.5 倍時間、記憶體高峰約 5.5 GB（跨域 3 分 40 秒：8 分半）。一次只跑一個，別同時跑別的重工作。
- 合併時整個場景一起融合在記憶體裡：一間教室約 5 GB，整棟一次合併會不夠，要分區合併。還沒做。
- 同一段重算軌跡，每次結果略有不同（RTAB-Map 不是每次都一樣），地板偶爾會有幾 % 的地方疊兩層。
- 跨樓層還沒用學校實景驗證。
- 戶外品質差，只適合短段測試。
- 隱私：沒有自動打碼。挑沒有人的時候掃，公開前先取得學校同意。
- 網頁漫遊：頂著很陡的雜物一直走，畫面會上下晃（見上面的實測行為）。
