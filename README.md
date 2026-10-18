# 校園 3D 掃描

用 Orbbec Gemini 336L 接 MacBook，手持走過學校室內（走廊、樓梯、教室），掃成可以做遊戲的 3D 模型，再用網頁第一／第三人稱走一遍驗收。

## 流程

```
現場   336L ──USB3── MacBook
         ├ 主路線  start.command：RTAB-Map 邊走邊建圖  → data/db/<段名>.db
         └ 備援    record.command：scan record 錄原始資料 → data/raw/<日期>_<段名>/

回家   主路線  scan rtab reprocess（多段合併）→ scan rtab view（檢查）
       備援    scan convert --every 2 → scan rtab record-images → scan rtab reprocess --odom → 同上
         ↓
       scan rtab export --max-polygons 300000 --texture-count 1
         → data/export/<場景>/   帶貼圖的網格與相機軌跡
         ↓
       scan build       → data/build/<場景>/    scene.json、scene.glb、collision.glb
         ↓
       viewer           → 瀏覽器走一圈
```

每個階段只靠檔案交接，可以單獨重跑。

## 現場：你要做什麼

在 Finder 雙擊專案最上層的三個檔案：

- `doctor.command`：出發前自檢相機。全部 `[PASS]` 才出發。
- `start.command`：主路線。開 RTAB-Map 邊走邊建圖，地圖存在 `data/db/`。
- `record.command`：備援。RTAB-Map 開不了 336L 時，錄原始資料到 `data/raw/`。

怎麼走、怎麼分段：`docs/現場SOP.md`。第一次拿到相機要照 `docs/週一測試清單.md` 驗證。

## 回家：怎麼處理

步驟都在 `rtabmap/README.md`（第 4 節主路線、第 5 節備援）。跑得久的指令前面加 `caffeinate -i`：Mac 沒人碰會睡著，匯出會停在半路。主路線的指令：

```bash
caffeinate -i scan/.venv/bin/scan rtab reprocess data/db/段A.db data/db/段B.db --out data/db/合併.db   # 多段合併
scan/.venv/bin/scan rtab view data/db/合併.db             # 檢查 loop，接錯的刪掉
caffeinate -i scan/.venv/bin/scan rtab export data/db/合併.db --max-polygons 300000 --texture-count 1   # → data/export/合併/
caffeinate -i scan/.venv/bin/scan build data/export/合併 --name 場景名   # → data/build/場景名/
```

`export` 一定要加 `--max-polygons 300000 --texture-count 1`：不加的預設是 100 萬面、4 張貼圖，沒量過，可能慢好幾倍。

備援路線（`record.command` 錄的）前面先轉檔，`scan convert` 一律加 `--every 2`：

```bash
caffeinate -i scan/.venv/bin/scan convert data/raw/<資料夾> --every 2   # 備援錄 30 fps，抽成 15 fps，幀數才和主路線同量級
caffeinate -i scan/.venv/bin/scan rtab record-images data/rtabmap_in/<資料夾>
caffeinate -i scan/.venv/bin/scan rtab reprocess data/db/<資料夾>_raw.db --out data/db/<資料夾>.db --odom
```

之後同上（`view`、`export`、`build`）。`--every 2` 還沒用端到端驗證過，週一測試清單第 17 項要驗。

`scan build` 印出「注意：」開頭的行，代表地板可能沒校正對：開網頁確認地板是水平的。

## 網頁漫遊

```bash
cd viewer
pnpm install   # 第一次
pnpm dev
```

開 `http://localhost:5173/?scene=場景名`。沒帶 `?scene=` 會列出 `data/build/` 底下所有場景。場景資料夾換地方：啟動前設環境變數 `SCAN_BUILD_DIR`。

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
├── doctor.command  start.command  record.command   現場雙擊
├── scan/        Python 3.12（uv）：scan 指令
├── rtabmap/     RTAB-Map 參數（params.toml）與用法（README.md）
├── viewer/      網頁漫遊（Vite、TypeScript、Three.js）
├── scripts/     start.sh、fetch-deps.sh（下載測試資料與 RTAB-Map）、e2e-tum.sh（端到端測試）
├── docs/        現場SOP.md、週一測試清單.md、設計與計畫（superpowers/）
└── data/        不進 git
    ├── datasets/    TUM 測試資料
    ├── doctor/      doctor.png、device.json
    ├── raw/         備援錄影
    ├── rtabmap_in/  備援路線轉檔的輸出
    ├── db/          RTAB-Map 地圖
    ├── export/      匯出的網格與軌跡
    └── build/       scan build 的遊戲資產，網頁漫遊讀這裡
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

- RTAB-Map 的 Orbbec 驅動只測過 Astra 2，336L 還沒驗證。開不了就用備援路線。
- 備援路線沒有 IMU，地圖的「上」是每段第一幀相機的上方。`scan build` 只自動校正 25° 以內的傾斜。
- 備援路線錄 30 fps，轉檔要加 `--every 2` 抽成 15 fps。這個設定還沒用端到端驗證過，週一測試清單第 17 項要驗。
- 回家 `scan rtab export` 很慢又吃記憶體：TUM 測試的 2488 幀花 26 分鐘、用了 6479 MB（約 6.3 GB），是加 `--max-polygons 300000 --texture-count 1` 量的，每幀約 0.6 秒。所以每段先限 3–5 分鐘；週一測試清單第 14 項會量 5 分鐘一段的耗時與記憶體，再決定能不能拉長。
- 跨樓層與多段合併還沒用學校實景驗證。樓層長得像時可能接錯，要用 `scan rtab view` 檢查。
- 戶外品質差，只適合短段測試。
- 隱私：沒有自動打碼。挑沒有人的時候掃，公開前先取得學校同意。
- 網頁漫遊：頂著很陡的雜物一直走，畫面會上下晃（見上面的實測行為）。
