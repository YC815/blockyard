# RTAB-Map

現場主路線：用 RTAB-Map 的 GUI 邊走邊建圖，回家用命令列工具合併、檢查、匯出。參數的單一來源是 `rtabmap/params.toml`。

## 1. 安裝

- 用瀏覽器下載 `RTABMap-0.23.8-Darwin-Tahoe-Apple-Silicon.dmg`（<https://github.com/introlab/rtabmap/releases/tag/0.23.8>），拖進「應用程式」。`scripts/fetch-deps.sh` 也會替你下載安裝（連同約 1.6 GB 的 TUM 測試資料）。
- 第一次開啟被擋時：系統設定 → 隱私權與安全性 → 「強制打開」。
- 離線命令列工具若 app 裡沒有，`brew install rtabmap`（0.23.8，已標 deprecated，2027-07 停用）。
- app 內附的工具在 `RTABMap.app/Contents/bin/`，但打包時沒修好函式庫路徑，直接在終端機跑會 `Library not loaded`（exit 134）；機器上若裝了 Homebrew 的 Qt，還會同時載入兩份 Qt（`Class … is implemented in both …`），可能莫名當機。一律用 `scan rtab …`：它會替工具設好 `DYLD_LIBRARY_PATH`、`DYLD_FRAMEWORK_PATH`（都指到 `Contents/Frameworks`）、`QT_PLUGIN_PATH`（`Contents/PlugIns`），不開視窗的工具另外設 `QT_QPA_PLATFORM=offscreen`。
- 現場用的 GUI 主程式（`Contents/MacOS/RTABMap`）自帶函式庫，不需要這些變數。

## 2. 現場怎麼用

1. 出發前雙擊 `doctor.command` 自檢相機。
2. 雙擊 `start.command` → 輸入電腦密碼（macOS 開 Orbbec 要 root）。相機同一時間只能被一個程式開，腳本會先檢查風阻遊戲（port 8000）、閃身步（port 8765）、`scan record`／`scan doctor`、OrbbecViewer、另一個 RTAB-Map，有就停下來告訴你。
3. RTAB-Map 開啟後按左上「▶ Start」開始建圖 → 走完按「■ Stop」→「File → Close database」存檔（預設存在 `data/db/`，檔名用段名，例如 `2F-東側.db`）。
4. 關掉 RTAB-Map 視窗，腳本就結束，並把 root 寫出的檔案還給你。

設定與暫存都在專案裡（`HOME` 指到 `data/rtabmap_home`），不會動到你原本的 RTAB-Map 設定。

## 3. 參數在哪

`rtabmap/params.toml`。

- `[core]`：核心參數，以 `--名稱 值` 帶給 GUI 和所有離線工具。目前的重點是每一幀都存成節點並保留影像（`Rtabmap/CreateIntermediateNodes`、`Mem/IntermediateNodeDataKept`），回家才能重算 odometry。
- `[live_camera]`：現場相機設定，每次 `start.command` 都會寫進 `data/rtabmap_home/.rtabmap/rtabmap.ini` 的 `[Camera]` 段；GUI 裡改的其他設定會保留。`IMU\strategy` 必須 ≥ 1，否則 odometry 不用 IMU。
- 看目前會帶哪些參數：`scan/.venv/bin/scan rtab core-args`。

## 4. 回家處理

```bash
scan/.venv/bin/scan rtab reprocess data/db/2F-東側.db data/db/2F-西側.db --out data/db/2F.db   # 多段合併
scan/.venv/bin/scan rtab view data/db/2F.db       # 看 loop 有沒有接錯，錯的刪掉
scan/.venv/bin/scan rtab export data/db/2F.db     # → data/export/2F/
scan/.venv/bin/scan build data/export/2F --name 2F
```

`export` 輸出 `<名稱>_mesh.obj`、`.mtl`、貼圖 `.jpg`，以及 `<名稱>_poses.txt`。座標 x 前、y 左、z 上，單位公尺。`poses.txt` 第一行是 `#timestamp x y z qx qy qz qw id`，之後每行 9 個數，中間幀也有位姿。

## 5. 備援路線（RTAB-Map 開不了 336L）

雙擊 `record.command` 錄 → `scan convert` → `scan rtab record-images` → `scan rtab reprocess --odom` → 同上（`view`、`export`、`build`）：

```bash
scan/.venv/bin/scan convert data/raw/<資料夾>                        # → data/rtabmap_in/<資料夾>/
scan/.venv/bin/scan rtab record-images data/rtabmap_in/<資料夾>      # → data/db/<資料夾>_raw.db
scan/.venv/bin/scan rtab reprocess data/db/<資料夾>_raw.db --out data/db/<資料夾>.db --odom
```

`<資料夾>` 是 `data/raw/` 底下那一段的資料夾名稱，例如 `20261018-115950_2F-東側-01`。

資料夾路徑（連同整個 repo 放的位置）不要有逗號 `,` 或分號 `;`：`record-images` 會卡住不結束、也沒有任何訊息（實測空格、中文、`=` 都沒問題；`scan record` 取的段名會自動把這些字元換成 `-`）。

這條路 RTAB-Map 用不到 IMU，`scan build` 會用地板把地圖校正水平。

`reprocess --odom` 會自動加 `-default`：dataRecorder 的 db 裡存的是「錄影專用」參數（例如 `Kp/MaxFeatures=-1`、不產生 ID），沿用它們重算會得到空地圖（`Received image ID is null`、`graph=0`）；加了 `-default` 後 300 幀得到 11 個關鍵幀加上中間幀，0 錯誤。現場 GUI 錄的 db 只是合併、不重算，所以不加。

## 6. 接錯 loop 時可以調的參數

先在 `scan rtab view` 人工刪掉錯的 loop，不夠再調：

- `Vis/MinInliers`（預設 20）：調高更嚴，但 odometry 也更容易跟丟。
- `RGBD/OptimizeMaxError`（預設 3.0）：調低更會拒絕可疑的 loop。

## 7. 實測數字

RTAB-Map 0.23.8、Apple Silicon、TUM 640×480、300 幀：

| 步驟 | 時間 | 輸出 |
| --- | --- | --- |
| `rtabmap-dataRecorder` | 15 秒 | db 78 MB |
| `rtabmap-reprocess` | 18 秒 | db 108 MB |
| `rtabmap-export`（`--texture_size 4096 --texture_count 1 --max_polygons 100000`） | 65 秒 | `sub_mesh.obj`（7.4 萬面）、`sub_mesh.mtl`、`sub_mesh.jpg`（7.9 MB）、`sub_poses.txt` |

`rtabmap-dataRecorder` 讀不到 ini 的 `[Core]` 段會印 WARN，無害。
