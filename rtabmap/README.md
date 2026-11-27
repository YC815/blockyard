# RTAB-Map

RTAB-Map 只在回家「量尺寸」時用命令列工具算軌跡、檢查。參數的單一來源是 `rtabmap/params.toml`。

## 1. 安裝

- 用瀏覽器下載 `RTABMap-0.23.8-Darwin-Tahoe-Apple-Silicon.dmg`（<https://github.com/introlab/rtabmap/releases/tag/0.23.8>），拖進「應用程式」。`scripts/fetch-deps.sh` 也會替你下載安裝（連同約 1.6 GB 的 TUM 測試資料）。
- 第一次開啟被擋時：系統設定 → 隱私權與安全性 → 「強制打開」。
- 離線命令列工具若 app 裡沒有，`brew install rtabmap`（0.23.8，已標 deprecated，2027-07 停用）。
- app 內附的工具在 `RTABMap.app/Contents/bin/`，但打包時沒修好函式庫路徑，直接在終端機跑會 `Library not loaded`（exit 134）；機器上若裝了 Homebrew 的 Qt，還會同時載入兩份 Qt（`Class … is implemented in both …`），可能莫名當機。一律用 `scan rtab …`：它會替工具設好 `DYLD_LIBRARY_PATH`、`DYLD_FRAMEWORK_PATH`（都指到 `Contents/Frameworks`）、`QT_PLUGIN_PATH`（`Contents/PlugIns`），不開視窗的工具另外設 `QT_QPA_PLATFORM=offscreen`。
- 現場用的 GUI 主程式（`Contents/MacOS/RTABMap`）自帶函式庫，不需要這些變數。

## 2. 現場怎麼用

> 已移除：336L 接不上（RTAB-Map 內附 Orbbec SDK 2.8.7 的彩色串流起不來），`scripts/start.command`、`start.sh` 已刪（見 git 歷史）。現場改用 Blockyard 錄影。下面留作紀錄。

1. 出發前雙擊 `開始.command`，管理頁按「相機自檢」（或直接雙擊 `scripts/doctor.command`）。
2. 雙擊 `scripts/start.command` → 輸入電腦密碼（macOS 開 Orbbec 要 root）。相機同一時間只能被一個程式開，腳本會先檢查風阻遊戲（port 8000）、閃身步（port 8765）、`scan record`／`scan doctor`、OrbbecViewer、另一個 RTAB-Map，有就停下來告訴你。
3. RTAB-Map 開啟後：「File → New database」（⌘N）→ 左上「▶ Start」開始建圖 → 走完按「■ Stop」→「File → Close database」→ 跳出「Save the new database?」按 **Save** → 存檔視窗把檔名改成段名（例如 `2F-東側.db`），存進 `data/db/`。
   - New database 不會問檔名，直接在工作目錄（預期是 `data/db/`）建 `rtabmap.tmp.db`；名字要到存檔視窗才打。預設檔名是日期（`yyMMdd-hhmmss.db`），要改掉。
   - **絕不按 Discard**：它會把這一段直接刪掉。Mac 上這顆鈕可能寫成「Don't Save」，也不能按。
   - 以上依 RTAB-Map 0.23.8 程式內的對話框文字整理，週一測試清單第 7 項實測確認。
   - 其他會跳出來的對話框（暫存資料庫已存在時 Yes／Ignore 怎麼選、關視窗的設定存檔）見 git 歷史裡的 `docs/現場SOP.md` 第 7 節（現場建圖已不使用）。
   - **（週一確認）** 啟動時可能跳出「Some parameters have been set on command line, do you want to set all other RTAB-Map's parameters to default?」（`start.sh` 一定帶命令列參數）。現在的做法是按 **No**；會不會出現、按哪個才對，週一第 7 項確認。
4. 關掉 RTAB-Map 視窗，腳本就結束，並把 root 寫出的檔案還給你。視窗停在「按 Enter 關閉…」，出錯的訊息會留在畫面上。

RTAB-Map 異常結束時，畫面會寫出結束代碼，暫存地圖留在 `data/db/rtabmap.tmp.db`，用 `scan/.venv/bin/scan rtab recovery data/db/rtabmap.tmp.db` 救回：原檔會改名成 `*.backup.db` 留著，救回的檔案用原來的檔名。救回後馬上改成這一段的名字：`mv -n data/db/rtabmap.tmp.db data/db/<段名>.db`（`-n`：同名檔已存在就不蓋掉）。不改的話，下次 New database 會跳出「暫存資料庫已存在」。只對異常結束留下的暫存檔用。救回後的大小不是判斷依據：實測有 57 MB 變 0.1 MB，也有 514 MB 幾乎不變；原檔都留在 `*.backup.db`。

不想用命令列也可以：重開 RTAB-Map，File → New database 跳出「暫存資料庫已存在」時按 **Yes**，照 git 歷史裡的 `docs/現場SOP.md` 第 7 節存成上一段的名字。GUI 救回不會留 `*.backup.db`；想留原檔就用上面的命令列。**絕不按 Ignore**，它會把上一段刪掉。

設定與暫存都在專案裡（`HOME` 指到 `data/rtabmap_home`），不會動到你原本的 RTAB-Map 設定。

## 3. 參數在哪

`rtabmap/params.toml`。

- `[core]`：核心參數，以 `--名稱 值` 帶給 GUI 和所有離線工具。
  - odometry 處理到的每一幀都存成節點並保留影像（`Rtabmap/CreateIntermediateNodes`、`Mem/IntermediateNodeDataKept`），回家才能重算 odometry。odometry 自己的緩衝（`Odom/ImageBufferSize`，預設 1）處理得比相機慢就丟幀，所以要靠下面的 `imgRate` 讓它跟得上；`Rtabmap/ImageBufferSize = 30` 只管 odometry 之後（建圖後端）的緩衝。
  - `Vis/MaxDepth = 6`：336L 可信的深度是 0.25–6 m，特徵只用 6 m 內的點。
- `[live_camera]`：現場相機設定，每次 `scripts/start.command` 都會寫進 `data/rtabmap_home/.rtabmap/rtabmap.ini` 的 `[Camera]` 段；GUI 裡改的其他設定會保留。`imgRate = 15` 把相機限在 15 fps（odometry 跟得上，無風扇的筆電也比較不容易降頻）；`IMU\strategy` 必須 ≥ 1，否則 odometry 不用 IMU。
- 看目前會帶哪些參數：`scan/.venv/bin/scan rtab core-args`。

## 4. 回家處理

**現在的正式流程是 `scripts/build-raw.sh`（單段）與 `scripts/merge-scenes.sh`（合併），管理頁按按鈕跑的就是它們，見專案 README「流程」。**
網格改用 `scan fuse`（TSDF＋烘貼圖）、合併改用 `scan merge`（自己對齊），原因見第 8 節。這一節與第 5 節留著當底層指令的參考。

跑得久的指令前面加 `caffeinate -i`：Mac 沒人碰會睡著，匯出會停在半路。

```bash
caffeinate -i scan/.venv/bin/scan rtab reprocess data/db/2F-東側.db data/db/2F-西側.db --out data/db/2F.db   # 多段合併
scan/.venv/bin/scan rtab view data/db/2F.db       # 看 loop 有沒有接錯，錯的刪掉
caffeinate -i scan/.venv/bin/scan rtab export data/db/2F.db --max-polygons 300000 --texture-count 1   # → data/export/2F/
caffeinate -i scan/.venv/bin/scan build data/export/2F --name 2F
```

`export` 一律加 `--max-polygons 300000 --texture-count 1`：`scan rtab export` 的預設是 100 萬面、4 張貼圖，沒量過，可能慢好幾倍。第 7 節整段 TUM 那張表的耗時與記憶體是用這組旗標量的（第一張 300 幀的表用的是別組旗標）。

`export` 輸出 `<名稱>_mesh.obj`、`.mtl`、貼圖 `.jpg`，以及 `<名稱>_poses.txt`。座標 x 前、y 左、z 上，單位公尺。`poses.txt` 第一行是 `#timestamp x y z qx qy qz qw id`，之後每行 9 個數，中間幀也有位姿。

多段合併（TUM 切成兩段重疊 498 幀，端到端實測）：

- 有沒有接起來：`reprocess` 最後印的 `Total loop closures = N (…, Inter=M)` 裡，`Inter` 是兩段之間的 loop 數，要大於 0。`Inter=0` 就是沒接起來（重疊不夠），先不要往下做。實測 `Inter=29`。
- 也可以直接查資料庫，兩端節點屬於不同段的連線數（實測 146 條）：`sqlite3 -readonly data/db/2F.db "SELECT COUNT(*) FROM Link l JOIN Node a ON a.id = l.from_id JOIN Node b ON b.id = l.to_id WHERE a.map_id <> b.map_id;"`
- 原點：列在最前面的那一段，起點就是 (0,0,0)。把兩個 db 的順序對調，原點就跟著換。
- 合併不加 `--odom`：每個 db 的 odometry 已經算好了。

## 5. 備援路線（RTAB-Map 開不了 336L）

管理頁「開始錄影」（`scripts/record.command`）錄 → `scan convert --every 2` → `scan rtab record-images` → `scan rtab reprocess --odom` → 同上（`view`、`export`、`build`）：

```bash
caffeinate -i scan/.venv/bin/scan convert data/raw/<資料夾> --every 2   # → data/rtabmap_in/<資料夾>/（30 fps 抽成 15 fps）
caffeinate -i scan/.venv/bin/scan rtab record-images data/rtabmap_in/<資料夾>   # → data/db/<資料夾>_raw.db
caffeinate -i scan/.venv/bin/scan rtab reprocess data/db/<資料夾>_raw.db --out data/db/<資料夾>.db --odom
```

`<資料夾>` 是錄影資料夾。現在的專案結構裡是 `data/projects/<專案>/段/<段資料夾>/raw/`（`docs/資料結構.md`），這些底層指令接受任何路徑。

`scan convert` 一律加 `--every 2`：`scan record` 錄的是 30 fps，抽成 15 fps，odometry 照樣跟得上（跨域 3296 幀實測，見第 8 節）。`build-raw.sh` 會照 `meta.json` 的 fps 自動決定。

`record-images` 開跑前會先檢查：資料夾裡要有 `calibration.yaml`、`rgb_sync/` 和 `depth_sync/` 不能是空的、兩邊張數要一樣、路徑（連同整個 repo 放的位置）不能有逗號 `,` 或分號 `;`。不通過就用一行中文說明並結束，不會去開 RTAB-Map：它的 RGB-D Images 來源一旦初始化失敗，無視窗的 dataRecorder 會卡在看不見的對話框，永遠不結束也沒有訊息。空格、中文、`=` 都沒問題；`scan record` 取的段名也會自動把這些字元換成 `-`。

RTAB-Map 讀影像資料夾時不讀 IMU：`scan rtab gravity` 依原始錄影的 IMU 自己補重力連線，`scan build --imu` 用 IMU 校正地板（第 8 節）。

備援錄了好幾段時，每一段都要各自跑完上面三步變成 `.db`，再用 `caffeinate -i scan/.venv/bin/scan rtab reprocess data/db/段A.db data/db/段B.db --out data/db/合併.db`（不加 `--odom`）合併。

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

整段 TUM（2488 幀，`bash scripts/e2e-tum.sh`）。記憶體高峰的 MB 是 `/usr/bin/time -l` 印的 byte 數除以 1048576（MiB）；export 是加 `--max-polygons 300000 --texture-count 1` 量的（`--texture-size` 8192、`--max-range` 4 都是預設）：

| 步驟 | 時間 | 記憶體高峰 |
| --- | --- | --- |
| `record-images`（dataRecorder） | 114 秒 | 254 MB |
| `reprocess --odom` | 96 秒 | 588 MB |
| `export`（`--max-polygons 300000 --texture-count 1`） | 1556 秒 | 6479 MB |
| 兩段合併 `reprocess a.db b.db`（共 2986 個節點） | 21 秒 | 373 MB |
| 合併後 `export`（同上參數） | 1753 秒 | 5589 MB |

`export` 的時間大致跟幀數成正比，每幀約 0.6 秒：它對每一幀（含中間幀）都算一次貼圖（log 的 `Processed camera N/總數`）。記憶體高峰 2488 幀是 6479 MB（約 6.3 GB）、2986 幀是 5589 MB（約 5.5 GB），不是幀數越多越高，原因沒查。現場主路線 15 fps 錄 10 分鐘約 9000 幀，備援 30 fps 不抽幀的話 5 分鐘就是 9000 幀，沒有量過會用多少，16 GB 的 Mac 可能不夠。週一要實測（舊的週一測試清單第 14、17 項，見 git 歷史）。

`rtabmap-export` 有 `--density_radius`、`--density_angle`（每隔這個距離和角度只留一個位姿來組成點雲），我們包的 `scan rtab` 還沒有這兩個參數。直接呼叫 `rtabmap-export`（其餘旗標同上）對同一個 2488 幀的 db 試過 `--density_radius 0.1 --density_angle 15`（只留 206 個位姿組點雲）：626 秒（快 2.5 倍），記憶體高峰 5783 MB（比 6479 MB 少約 11%）。貼圖那一步仍然對 2488 幀各算一次（`Processed camera N/2488`），記憶體為什麼沒降沒查。所以它能省不少時間，記憶體只省一成。

## 8. 跨域實測（2026-10-19，336L 備援錄影 3 分 40 秒，M3 Air 16 GB）

正式流程（`build-raw.sh`）每一步：

| 步驟 | 時間 | 記憶體高峰 |
| --- | --- | --- |
| 1 轉檔（6591 幀抽成 3296 幀） | 2 分 | 0.5 GB |
| 2 寫成資料庫（`Images\sync_stamps=false`：不照時間播放） | 15 秒 | 0.3 GB |
| 3 重算軌跡＋重力連線＋檢查 | 2 分 | 0.6 GB |
| 4 `scan fuse`（TSDF 1 cm、2 m 內、40 萬面；烘貼圖） | 4 分 | 5.5 GB |
| 5 `scan build --imu` | 4 秒 | 1.7 GB |

合併跨域＋跨域小空間（`merge-scenes.sh`）：7 分；`scan merge` 自動對齊找到 16 組候選、13 組一致。

做過的比較（「地板有兩層的格子」：轉正後把地板切成 10 cm 格，一格裡有兩個高度差 2.5 cm 以上的算一格）：

| 做法 | 結果 |
| --- | --- |
| `rtabmap-export` 預設（全部 3296 幀當貼圖照片） | 每張照片在貼圖上只剩約 140 px 寬，很糊 |
| 只用關鍵幀貼圖 | 約 550 px 寬，清楚；但形狀仍是 Poisson 擬合，波浪 |
| TSDF 全部幀、3 m、沒補重力 | 疊兩層 5.2% |
| TSDF 全部幀、3 m、每一幀都補重力 | 11.4%：走路時的加速度把中間幀各拉偏幾度 |
| TSDF 全部幀、2 m、只在關鍵幀補重力 | 2.2%（另一次重算 7.3%：RTAB-Map 每次結果略不同） |
| TSDF 只用關鍵幀（217 幀） | 1.6%，但覆蓋少一半、表面粗糙 |
| 只融合轉得慢的幀 | 5.8%：轉速不是原因 |

其他實測：

- 跟丟：`Vis/MinInliers` 門檻 20，跨域第 770 幀附近只配到 15–24 個特徵，RANSAC 運氣差就跟丟；預設跟丟後不恢復（3296 幀廢了 2526 幀）。`Vis/MaxFeatures 2000`＋`Odom/ResetCountdown 1` 後跟丟一次就重開一段，靠閉環接回。
- 重力：沒補時跨域小空間 31–41 秒間軌跡轉歪約 20°（中段的牆倒下來），補了降到 7° 內；IMU 與找地板估的上方差 0.1–0.3°。
- RTAB-Map 合併（`reprocess a.db b.db`）跨域＋跨域小空間：預設參數接不上；`Rtabmap/LoopThr 0.05`、`Vis/MinInliers 15` 三次只接上一次。所以 `scan merge` 自己對齊。
- open3d 0.20：legacy `ScalableTSDFVolume` 永遠 0 面，用 tensor `VoxelBlockGrid`；`slam.Model.track_frame_to_model` 對 uint16 深度做雙邊濾波會丟錯。試過自己做 frame-to-model ICP 想壓掉疊層：TSDF 投射出的深度系統性偏深約 3 mm，修正會一路累積，沒採用。

