# 校園 3D 掃描（campus-scan）v1 設計

日期：2026-10-17。相機：Orbbec Gemini 336L（PID 0x0807、韌體 1.8.10、USB3.2）。筆電：MacBook Air M3 16GB（無風扇）、macOS 26（Tahoe）。

## 目標

抱著筆電、手持 336L 走過學校室內（走廊、樓梯、教室），得到**全域一致**的 3D 模型，輸出成可以直接做遊戲的格式，並用網頁第一人稱漫遊 demo 驗收。

範圍外：槍戰／解謎玩法、戶外大場景品質（戶外只做短段測試）、Gaussian splatting、人臉自動打碼、手機版漫遊。

## 成功標準

1. 現場：連續錄 30 分鐘，掉幀率低於 1%，筆電不因降頻中斷。
2. 重建：一段「繞一圈回到起點」的掃描，回到起點時 loop 接得上（沒有雙重牆）；多段可以合併成一張圖。
3. 遊戲化：產出 `scene.json`＋`scene.glb`＋`collision.glb`，Y 軸朝上、單位公尺、地板水平。
4. 漫遊：Chrome 裡用 WASD＋滑鼠走，有重力、會撞牆、能爬上樓梯；M3 Air 上 50 fps 以上。
5. 週一（2026-10-19）前：用 TUM `fr3/long_office_household` 跑通整條管線（模擬錄影 → 轉檔 → RTAB-Map → 匯出 → build → 漫遊）。

## 關鍵事實（決定設計的依據）

- 336L：主動雙目，基線 95 mm，depth FOV 90°×65°；可信深度 0.25–6 m（4 m 處空間精度約 1.6%）；RGB 與 IR 皆全域快門；6 軸 IMU（50–1000 Hz）與影像共用硬體時鐘；硬體 D2C 只支援 color 640×480 以下；RGB 自動曝光上限預設 33 ms。
- macOS 必須 root 才能開相機（UVCAssistant 佔住 UVC 裝置）；同一時間只能有一個程式開相機。
- pyorbbecsdk2 2.1.2（SDK 2.9.3）在本機已實測：color 1280×720 MJPG＋depth 848×480 Y16＋軟體對齊。SDK 的 `.bag` 錄影沒正常結束就壞、2.9.3 停止時偶發崩潰 → 不用 `.bag`。Mac 上異常結束後，下次啟動 IMU 會先吐舊樣本（OrbbecSDK_v2#189）。
- RTAB-Map 0.23.8 有 Apple Silicon（Tahoe）dmg，內建 Orbbec SDK v2 2.8.7；驅動 `CameraOrbbecSDK` 只測過 Astra 2。驅動行為：color 固定請求 RGB 格式、能硬體 D2C 就用、否則軟體 Align；IMU 預設開並內插附在每一幀；用 global timestamp；不套任何 Orbbec 濾波或 preset。
- Homebrew `rtabmap` 0.23.8 有 Apple Silicon bottle（不含 Orbbec 驅動，2027-07 停用），提供離線命令列工具。
- Mac 沒有 CUDA：BundleFusion、nvblox、Gaussian splatting SLAM 都不能用。

## 架構

```
現場  336L ─USB3─ MacBook Air
        ├ 主路線：RTAB-Map（sudo）邊走邊建圖，所有幀存進 data/db/<日期>_<段名>.db
        └ 備援：scan record（pyorbbecsdk2）錄原始資料到 data/raw/<日期>_<段名>/
回家  主路線：rtabmap-reprocess 重算／合併 → databaseViewer 人工挑錯 loop → rtabmap-export
      備援：scan convert（軟體 D2C）→ rtabmap-dataRecorder（讀影像建 db）→ rtabmap-reprocess -odom → 同上
      → data/export/<場景>/ 帶貼圖的 OBJ＋相機軌跡
      → scan build → data/build/<場景>/ scene.json＋scene.glb＋collision.glb
      → viewer（Vite＋TS＋Three.js）第一人稱漫遊
```

每個階段只靠檔案交接，可以單獨重跑。

```
scaner_school/
├── start.command / scripts/start.sh   現場一鍵啟動 RTAB-Map（sudo、防休眠、chown）
├── scan/        Python 3.12（uv）；CLI 子指令 doctor / record / convert / rtab / build
├── rtabmap/     RTAB-Map 參數檔（現場用、離線用）
├── viewer/      Vite＋TS＋Three.js＋three-mesh-bvh
├── docs/        設計、現場 SOP、週一測試清單、RTAB-Map 筆記
└── data/        不進 git：datasets/ raw/ db/ rtabmap_in/ export/ build/
```

## 元件

### 1. `scan doctor`（需 root；`--fake` 可無相機測試）

逐項 `[PASS]`／`[FAIL] 原因`，第一個 FAIL 後其餘標 `[SKIP]`（沿用 aero doctor 的形式）：

1. SDK 可匯入、版本。
2. 找到裝置：名稱、序號、韌體（< 1.2.20 警告）、連線必須 USB3.x。
3. 列出 color／depth 可用 profile；列出 color 640×480 可搭配的硬體 D2C depth profile；列出 color 是否提供 RGB 格式（RTAB-Map 驅動需要）。
4. 開 color 1280×720 MJPG＋depth 848×480 Y16＋IMU 10 秒：各串流實際 fps、IMU 頻率、時間戳單調、color/depth 時間差。
5. 內外參齊全：color／depth 內參與畸變、depth→color、accel/gyro→color 外參。
6. 磁碟：剩餘空間、實測寫入速度（需 > 50 MB/s）。電池電量。
7. 輸出 `data/doctor/doctor.png`（彩色與深度疊圖）與 `data/doctor/device.json`（裝置能力全紀錄，供遠端調參）。

### 2. RTAB-Map 主路線

- 安裝 `/Applications/RTABMap.app`（0.23.8 Tahoe Apple Silicon dmg）；離線工具用 app 內附的 `Contents/bin`（要帶 DYLD 環境變數，`scan rtab` 自動處理）。
- 參數單一來源 `rtabmap/params.toml`（`scan rtab live-ini` 寫進 `data/rtabmap_home/.rtabmap/rtabmap.ini`）：Orbbec 驅動、color 640×480（硬體 D2C）、depth 848×480、IMU 開、限 15 fps（odometry 跟得上、無風扇筆電不易降頻）、odometry 處理到的每一幀都成為節點存進 db（回家可重算 odometry）、特徵深度上限 6 m（`Vis/MaxDepth`）。loop 驗證維持 RTAB-Map 預設（TUM 端到端 ATE 1.3–2.2 cm；調嚴會漏掉真的 loop，漂移無法回家補救），週一試掃若接錯再調 `Vis/MinInliers`、`RGBD/OptimizeMaxError`，接錯的 loop 回家用 databaseViewer 刪。確切 key 已依 RTAB-Map 0.23.8 原始碼核對。
- `start.command` → `scripts/start.sh`：
  1. 檢查相機沒被佔（風阻遊戲 port 8000、閃身步 port 8765、`scan record`、OrbbecViewer）。
  2. `sudo -v` 並在背景續期；`caffeinate -dimsu -w`。
  3. 以 `HOME=data/rtabmap_home` 啟動 RTAB-Map，設定與暫存都留在專案裡，不動使用者原本的 `~/.rtabmap`；資料庫輸出到 `data/db/`。
  4. 以 root 執行 `/Applications/RTABMap.app/Contents/MacOS/RTABMap`。
  5. 結束時 `chown -R` 把 root 寫出的檔案還給使用者。

### 3. `scan record` 備援錄影（需 root；`--fake TUM_DIR` 可無相機測試）

- 串流：color 1280×720 MJPG@30（位元組原封不動存檔，不解碼）、depth 848×480 Y16@30、accel＋gyro 200 Hz。
- 執行緒：相機執行緒只負責取幀放進有界佇列（約 10 秒）；2–3 個寫檔執行緒把 depth 編成 16-bit PNG、寫 JPG、追加 CSV。佇列滿就丟幀並計數、畫面警告。
- 每段資料夾 `data/raw/<YYYYmmdd-HHMMSS>_<段名>/`：

  ```
  meta.json     裝置、韌體、profile、preset、工具版本、開始時間
  calib.json    color/depth 內參與畸變、depth→color 外參、accel/gyro→color 外參、depth scale
  color/000000.jpg …   MJPG 原檔
  depth/000000.png …   uint16 毫米
  frames.csv    idx, color_dev_us, depth_dev_us, color_global_us, depth_global_us
  accel.csv     t_dev_us, x, y, z（m/s²）
  gyro.csv      t_dev_us, x, y, z（rad/s）
  events.csv    t_global_us, event, detail
  ```

  逐幀寫檔、CSV 每行 flush：被強制中斷也只少最後幾幀，不會整包壞掉。
- IMU 舊樣本：丟掉時間戳早於本次第一個影像幀 1 秒以上、或不單調的樣本。
- 預覽視窗（OpenCV＋Pillow 畫中文）約 10 Hz：彩色、深度色圖、狀態列（錄影中／段名／時間、各串流 fps、掉幀、佇列積壓、寫入 MB/s、磁碟剩餘分鐘、降頻、電量）。
- 警告（紅字＋提示音，同一種警告至少間隔 3 秒）：轉太快（陀螺儀 0.5 秒平均 > 60°/s）、畫面太糊（Laplacian 變異數低）、深度太少（0.25–6 m 有效比例 < 30%）、掉幀、磁碟 < 20 GB、降頻。
- 鍵盤：空白鍵開始／結束一段（相機不停）；Q／Esc 正常結束。SIGINT/SIGTERM/SIGHUP 一律走正常結束流程。

### 4. `scan convert`（備援資料 → RTAB-Map 輸入）

- 輸出 `data/rtabmap_in/<段名>/`：`rgb_sync/<秒.微秒>.jpg`、`depth_sync/<秒.微秒>.png`（張數相同、一一對應）、`calibration.yaml`（RTAB-Map CameraModel 格式），另複製 `accel.csv`、`gyro.csv` 備用。
- 預設輸出 640×360：color 先去畸變再縮放；depth 以軟體 D2C 對齊到去畸變後的 color（depth 反投影 → 外參轉換 → 針孔投影 → z-buffer 取最近）。calibration 的畸變係數為 0。
- 時間戳用 global timestamp（沒有就用裝置時間戳）。

### 5. `scan rtab`（RTAB-Map 命令列包裝）

- 自動找工具路徑（app bundle 內或 Homebrew）。
- `scan rtab record-images <rtabmap_in 資料夾>`：跑 `rtabmap-dataRecorder`（ini 設成 RGB-D Images 來源），產出原始資料 db。不用 `rtabmap-rgbd_dataset`：它把 TUM 內參和 depth ÷5 寫死。
- 參數單一來源 `rtabmap/params.toml`：`[core]` 以 `--名稱 值` 帶給 GUI 與工具；`[live_camera]` 寫進 `data/rtabmap_home/.rtabmap/rtabmap.ini`（GUI 以 `HOME=data/rtabmap_home` 啟動）。
- `scan rtab ate`：估計軌跡對 ground truth 的 ATE，驗證整條管線。
- `scan rtab reprocess <db…> --out merged.db [--odom]`：多段合併、可重算 odometry。
- `scan rtab export <db> --out data/export/<場景>/`：帶貼圖網格（限制面數）＋相機軌跡。
- 人工步驟（文件寫清楚）：`rtabmap-databaseViewer` 檢查並刪除錯誤 loop。

### 6. `scan build`（RTAB-Map 匯出 → 遊戲資產）

1. 讀 OBJ（多材質、多張貼圖）與相機軌跡。
2. 座標轉換：RTAB-Map（x 前、y 左、z 上）→ glTF（Y 上）：`(x, y, z) → (x, z, -y)`。
3. 地板校正：取近水平面的面積加權法向量（天花板翻正）求「上」方向，旋轉到 +Y；偏差 < 0.5° 就不動。
4. 清理：去掉面數或面積太小的不相連碎片（漂浮雜訊）。
5. 切塊：依面的重心在 XZ 平面分 10 m 格，每格一個 mesh node，全部放在同一個 `scene.glb`，共用材質與貼圖（不重複嵌貼圖），Three.js 才能逐塊做視錐剔除。
6. 碰撞網格：只留幾何、再減面（預設 30 萬面），輸出 `collision.glb`。
7. `scene.json`：

   ```json
   {
     "version": 1,
     "name": "fr3-office",
     "up": "+Y",
     "unit": "m",
     "render": "scene.glb",
     "collision": "collision.glb",
     "spawn": { "position": [0, 1.6, 0], "yaw": 0 },
     "bounds": { "min": [-5, -0.1, -5], "max": [5, 3, 5] },
     "tiles": [{ "name": "tile_0_0", "min": [0, 0, 0], "max": [10, 3, 10], "faces": 12345 }],
     "stats": { "renderFaces": 0, "collisionFaces": 0 }
   }
   ```

   `spawn` 取第一個相機位置；進場後靠重力落到地板。
8. 選用 `--pack`：用 gltf-transform 做 meshopt 壓縮、貼圖轉 WebP。

### 7. viewer（第一／第三人稱漫遊）

- `pnpm dev` 後開 `http://localhost:5173/?scene=<名稱>`，讀 `data/build/<名稱>/`（Vite 中介層提供 `/scenes/*`，不複製進 dist）。
- 材質一律 unlit（光影已烘在掃描貼圖裡）、雙面顯示（碰撞不分正反面，只從一側掃到的桌面從下面看也要看得到）。
- 玩家：膠囊（半徑 0.3 m、總高 1.7 m、眼高 1.6 m），重力、走 3 m/s、Shift 跑 6 m/s、Space 跳（約 0.9 m）；碰撞用 three-mesh-bvh 對 `collision.glb` 做膠囊 shapecast；28 cm 以下的台階靠膠囊圓底跨上，50 cm 的平台跨不上。
- 站穩：只有腳下的接觸（推出方向與垂直夾角 ≤ 45°）且沒有在上升才算；離地 0.3 s 後陡的接觸只水平推開。所以不能沿桌緣爬上去，輕點跳得上的桌高上限約 0.95 m。離地 0.1 s 內、落地前 0.1 s 內按跳都算數。
- 蹲：C 切換，碰撞體高 0.6 m、眼高 0.5 m、速度 1.5 m/s；上方有東西時站不起來。
- 第三人稱：V 切換，攝影機在眼睛後方最多 3 m、被牆擋住就拉近；畫出碰撞膠囊（半透明＋被擋住也看得到的線框）。
- 出生點下方沒掃到地板時自動切成飛行。
- 按鍵：滑鼠鎖定視角、WASD、Shift、Space、C 蹲、V 視角、F 飛行（穿牆，除錯用）、R 回到出生點、H 顯示／隱藏說明。HUD 顯示 fps、座標、視角、姿勢與碰撞體尺寸。
- 已知限制：頂著大於 45° 的非垂直斜面（雜物）一直走，畫面會上下晃。
- 物理邏輯與渲染分離，可在 Node 裡用 Vitest 測（掉到地板停住、撞牆停住、跨上台階、跨不上 50 cm 平台、蹲著鑽進板下、跳上 0.75 m 箱子、上不去 1.1 m 箱子）。

## 錯誤處理

- 相機：開不了時列出原因與提示（是否 root、USB3、是否被別的程式佔用）；讀取中斷時記錄事件、自動重開，不中止錄影程式。
- 錄影：寫檔失敗（磁碟滿）→ 停止該段、保留已寫的資料、畫面大字提示。
- 轉檔與 build：輸入缺檔、張數不符、校正檔缺欄位都要給明確錯誤訊息，不輸出半成品。
- RTAB-Map 工具找不到：告訴使用者要安裝什麼。

## 測試

- Python（pytest）：校正檔讀寫與縮放、D2C 投影（合成平面＋已知外參）、檔名時間戳、IMU 舊樣本過濾、錄影寫檔與分段（假相機）、健康指標、轉檔端到端（小型合成資料）、build（合成貼圖網格 → 座標、校正、碎片清理、切塊、碰撞、scene.json）。
- 前端（Vitest）：scene.json 驗證、玩家物理。
- 端到端（週一前）：TUM `fr3/long_office_household` → `scan record --fake` → `scan convert` → `scan rtab record-images` → `scan rtab reprocess --odom` → `scan rtab export` → `scan rtab ate` → `scan build` → `pnpm build`。ATE 對照 TUM ground truth 記錄下來。
- 真機（週一）：照 `docs/週一測試清單.md`。

## 已知風險與對策

| 風險 | 對策 |
| --- | --- |
| RTAB-Map 的 Orbbec 驅動開不了 336L（只測過 Astra 2、color 固定要 RGB 格式） | 改 color 解析度再試；不行就用 `scan record` 備援 |
| 無風扇降頻 → 掉幀 → 跟丟 | 限 15 fps；狀態列顯示降頻；備援工具負載低 |
| 室內邊走邊拍運動模糊 | SOP 慢走慢轉；doctor 檢查曝光屬性能否設定並在備援工具中壓低上限 |
| 長得一樣的教室接錯 loop | 週一試掃確認；databaseViewer 人工刪除；必要時調嚴 `Vis/MinInliers`、`RGBD/OptimizeMaxError` |
| 白牆、玻璃、反光地板 | SOP 避開；接受破洞 |
| 備援路線 RTAB-Map 用不到 IMU → 地圖歪（地圖的「上」是每段第一幀相機的上方） | 每段開頭相機水平對前方 2 秒；build 的地板校正（≤ 25°） |
| 全校網格太大、16GB 不夠 | 分段匯出、限制面數、切塊 |
| 隱私 | 挑沒人時掃；公開前取得學校同意 |
