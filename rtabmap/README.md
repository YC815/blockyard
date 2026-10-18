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
3. RTAB-Map 開啟後先「File → New database」（⌘N），在 `data/db/` 底下用段名取檔名（例如 `2F-東側.db`），再按左上「▶ Start」開始建圖 → 走完按「■ Stop」→「File → Close database」存檔。**（週一確認：這個順序、以及沒先 New database 就按 Start 時地圖會存在哪，要實際操作一次才確定。）**
4. 關掉 RTAB-Map 視窗，腳本就結束，並把 root 寫出的檔案還給你。視窗停在「按 Enter 關閉…」，出錯的訊息會留在畫面上。

RTAB-Map 異常結束時，畫面會寫出結束代碼，暫存地圖留在 `data/db/rtabmap.tmp.db`，用 `scan/.venv/bin/scan rtab recovery data/db/rtabmap.tmp.db` 救回：原檔會改名成 `*.backup.db` 留著，救回的檔案用原來的檔名。只對異常結束留下的暫存檔用；對正常的 db 跑會得到小很多的檔案（實測 57 MB 變 0.1 MB，原檔仍在 `*.backup.db`）。

設定與暫存都在專案裡（`HOME` 指到 `data/rtabmap_home`），不會動到你原本的 RTAB-Map 設定。

## 3. 參數在哪

`rtabmap/params.toml`。

- `[core]`：核心參數，以 `--名稱 值` 帶給 GUI 和所有離線工具。
  - odometry 處理到的每一幀都存成節點並保留影像（`Rtabmap/CreateIntermediateNodes`、`Mem/IntermediateNodeDataKept`），回家才能重算 odometry。odometry 自己的緩衝（`Odom/ImageBufferSize`，預設 1）處理得比相機慢就丟幀，所以要靠下面的 `imgRate` 讓它跟得上；`Rtabmap/ImageBufferSize = 30` 只管 odometry 之後（建圖後端）的緩衝。
  - `Vis/MaxDepth = 6`：336L 可信的深度是 0.25–6 m，特徵只用 6 m 內的點。
- `[live_camera]`：現場相機設定，每次 `start.command` 都會寫進 `data/rtabmap_home/.rtabmap/rtabmap.ini` 的 `[Camera]` 段；GUI 裡改的其他設定會保留。`imgRate = 15` 把相機限在 15 fps（odometry 跟得上，無風扇的筆電也比較不容易降頻）；`IMU\strategy` 必須 ≥ 1，否則 odometry 不用 IMU。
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

`record-images` 開跑前會先檢查：資料夾裡要有 `calibration.yaml`、`rgb_sync/` 和 `depth_sync/` 不能是空的、兩邊張數要一樣、路徑（連同整個 repo 放的位置）不能有逗號 `,` 或分號 `;`。不通過就用一行中文說明並結束，不會去開 RTAB-Map：它的 RGB-D Images 來源一旦初始化失敗，無視窗的 dataRecorder 會卡在看不見的對話框，永遠不結束也沒有訊息。空格、中文、`=` 都沒問題；`scan record` 取的段名也會自動把這些字元換成 `-`。

這條路 RTAB-Map 用不到 IMU，`scan build` 會用地板把地圖校正水平。

`reprocess --odom` 會自動加 `-default`：dataRecorder 的 db 裡存的是「錄影專用」參數（例如 `Kp/MaxFeatures=-1`、不產生 ID），沿用它們重算會得到空地圖（`Received image ID is null`、`graph=0`）；加了 `-default` 後 300 幀得到 11 個關鍵幀加上中間幀，0 錯誤。現場 GUI 錄的 db 只是合併、不重算，所以不加。

## 6. 接錯 loop 時可以調的參數（週一試掃若接錯再調）

loop 驗證門檻目前維持 RTAB-Map 預設，不調嚴：預設值下 TUM 端到端 ATE 2.2 cm；調太嚴會漏掉真的 loop，漂移就救不回來，而接錯的 loop 回家用 `scan rtab view` 就能刪掉。週一試掃若真的接錯，先人工刪掉，不夠再調：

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
