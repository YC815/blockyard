---
name: game-rebuild
description: 從掃描錄影重建「遊戲版」模型（方塊格局＋參數化家具＋照片貼圖，貼合現實）：單一空間或合併場景（好幾段接起來），以及照使用者插旗的回報修正。使用者說「做遊戲版」「重建成遊戲模型」「還原物件／家具」「遊戲版的牆不對」「把某空間加進遊戲版」「處理回報」「我插旗了」「導覽影片」「room tour」時使用。
---

# 遊戲版重建

掃描模型只當參考，遊戲版的東西全部重做：
- 格局：牆線、門、天花板。
- 家具：參數化類別。
- 照片：從錄影截貼片。

做法是**模組化＋合併**：
1. 每個空間在自己那段錄影的房間座標寫一份清單（模組）。
2. 合併場景的清單用 `modules` 把各模組搬進來。
3. 格局在合併後的掃描上統一算。

在 repo 根目錄執行；`$T` = `scan/tools/game`，Python 用 `scan/.venv/bin/python`；長的指令（build、compare）一律背景跑。

## 資料位置

```
data/projects/<專案>/段/<段名>/            掃描（scripts/build-raw.sh 產生）
data/projects/<專案>/場景/<場景名>/        合併掃描（scripts/merge-scenes.sh 產生）
data/projects/<專案>/遊戲版/<空間>/        一個模組
  instances.json      主清單（includes: ["parts/*.json"]）
  parts/*.json        agent 各自寫的片段：一件物件一個檔、walls.json 是牆線
  ref/                prep.py 產生：layout.pkl、plan.png、plan.json
  instances.fit.json  build 的輸出（擬合後；合併場景引用模組時用它）
  模型/               build 的輸出：scene.glb、collision.glb、scene.json、textures/
data/projects/<專案>/遊戲版/<場景名>/       合併場景：instances.json 只寫 modules＋天花板顏色
scan/src/scan/game/props/<空間代號>_<代號>.py   物件模型（dataclass 自動註冊）
```

`data/` 不進 git：清單、片段只存在那裡，做完提醒使用者備份。

## 流程

### 1. 開一個空間（模組）

1. 段要先有正式掃描模型（`段/<段名>/模型/scene.glb`、`map.db`）。
2. 跑 `$T/prep.py data/projects/<專案>/段/<段名> data/projects/<專案>/遊戲版/<空間>`。
   - 會印出 `frame.yaw_deg`。
3. 看 `ref/plan.png`，用 `look.py`、`frame.py` 看照片，寫 `instances.json` 初稿：

```json
{
  "segment": "<段名>",
  "frame": {"yaw_deg": <prep 印的>},
  "region": [[u, v], …],
  "includes": ["parts/*.json"],
  "types": {"table": {"kind": "DiningTable", "width": 0.72, "depth": 0.86}},
  "items": [{"type": "table", "id": "table_1", "u": 0, "v": 0, "rot": 0, "from": "照片 #120"}],
  "colors": {"wall": {"srgb": [0.85, 0.84, 0.8], "from": "照片 #60"}, "floor": {"srgb": [0.68, 0.64, 0.58]}},
  "floor_patch": [u, v],
  "doors": [{"u": 2.47, "v": 0.2, "rot": -90, "width": 0.84, "hinge": "right"}]
}
```

- `region`：這個空間在房間座標的範圍。合併時，牆色、地板、分區只套在 region 裡。
- 初稿家具不用準，之後由 agent 精修。現成類別見 `scan/src/scan/game/furniture.py` 和 `props/`。
- 地板：
  - 先用 `$T/floorpatch.py <段> <ref/layout.pkl> out.jpg u,v u,v …` 試幾個取樣點，挑紋理清楚、顏色對的寫進 `floor_patch`。
  - 都偏色（反光、偏藍）就改用 `colors.floor` 指定顏色。
- 門一律開著（使用者要的）：
  - 門的中心要在牆線上。
  - `rot` 決定門板倒向哪邊；倒向房間內會擋視線時，改成倒向門外。

### 2. 派 agent 還原物件與牆線

一個 agent 負責一組物件（例如一台機器、一面牆的東西）；每個空間另派一個牆線 agent。全部背景平行跑。

brief 的開頭寫「先讀 `.claude/skills/game-rebuild/agents/props.md`（或 `walls.md`），照它做」，再給這幾項：
- `$SEG`、`$SP` 的實際路徑，空間代號（檔名前綴，例如 `kua`、`zz`、`corr`），你的代號。
- 負責哪些物件、大概位置（u、v）、主清單裡要被取代的佔位 id（`remove_ids`）。
- 已知的問題、使用者說過的事實。brief 裡的位置是猜的，要寫清楚讓 agent 以照片為準。
- 錄影幀號範圍（frames.csv 行數）。

**每個 agent 交回：**
1. 用 SendUserFile 把它最後的對照圖傳給使用者檢查。
2. 讀它回報的「主清單的錯」，改 instances.json。
3. 主清單和片段打架時，以逐件量過的為準；兩個 agent 說法矛盾就先不動，用 compare 的圖判斷。

### 3. 建模組、對照

```bash
scan/.venv/bin/scan game build <段資料夾> --instances <SP>/instances.json --out <SP>/模型
scan/.venv/bin/python $T/compare.py <段資料夾> <SP>/模型 out.jpg [幀號,…]
```

- 建置依序做這些事：
  1. 擬合：用掃描點微調家具；推測的（`sure: false`）掃描裡找不到就拿掉。
  2. 補椅子。
  3. 排整齊。
  4. 截照片貼片。
- 對照圖每列是：照片｜遊戲版（網頁畫法，兩幀約 13 秒）；要掃描欄加 `--scan`（Blender，慢）。看完傳給使用者。

### 4. 合併場景

合併掃描先要有：`scripts/merge-scenes.sh data/projects/<專案> <場景名> <段A> <段B> …`。

場景清單 `遊戲版/<場景名>/instances.json`：

```json
{
  "name": "<場景名>",
  "modules": [{"name": "跨域", "segment": "<段名>", "spec": "../跨域/instances.json"}],
  "types": {}, "items": [],
  "colors": {"ceiling0": {"srgb": [0.9, 0.9, 0.88]}, "ceiling1": {"srgb": [0.9, 0.9, 0.88]}}
}
```

- `spec` 的選法：模組單獨建過，就指向它的 `instances.fit.json`（已擬合）；沒建過，就指向 `instances.json`。
- 模組的 type、id 會自動加上「模組名/」「模組名-」前綴。

```bash
scan/.venv/bin/scan game build data/projects/<專案>/場景/<場景名> --instances <場景清單> --out data/projects/<專案>/遊戲版/<場景名>/模型
scan/.venv/bin/python $T/compare.py data/projects/<專案>/場景/<場景名> <遊戲版模型> out.jpg 幀號,… --seg <段名>
scan/.venv/bin/python $T/fpview.py data/projects/<專案>/場景/<場景名> <場景清單> out.png [x0,z0,x1,z1]
```

`fpview` 畫的是合併後的牆（紅）和各模組的 walls（藍）、region（綠），用世界座標。

- 新空間有一塊別的模組也做過（走廊順便拍到）：在那個模組加 `exclude`（它自己房間座標的多邊形，好幾塊就給多邊形的清單），交給新模組。兩邊的牆線多邊形在交界要重疊幾公分，不然中間會留一條牆。
- 掃描合併接不上（例如另一段只從遠處拍到重疊處）、使用者同意手工接：`scan/.venv/bin/python $T/manual_scene.py data/projects/<專案> <舊場景> <新場景> <錨段> <錨遊戲版> <段>:<遊戲版>:du,dv …`。
  - du、dv：新空間房間座標加多少等於錨段的房間座標。用兩邊遊戲版都量過的牆、門、桌緣對；兩段都拍到同一面牆時用牆面點做 2D ICP（偏航固定 0），可以再精修。
  - 新場景只加位姿、網格沿用舊場景，掃描版看不到新段。接著照常寫場景清單、build。
  - 2026-10-21 公民素養坊、茶水間：錨在走廊，(25.6, 9.18)、(21.61, 3.915)。

### 5. 修正回報（使用者插旗）

使用者在網頁漫遊對準問題按 M、寫一句話，存在 `遊戲版/<名>/回報/`（notes.json＋截圖）。使用者說「處理回報」就照這個做：

1. `scan/.venv/bin/python $T/notes.py <遊戲版資料夾>`：列出待處理的。每則有：
   - 使用者的話、截圖路徑（用 Read 看，紅色旗＝準星打到的點）。
   - 打到的點落在哪個模組、模組房間座標 (u, v)、離地高度；直立面另給面朝的方向。
   - 附近家具的模組 id、定義在哪個檔；`look.py` 指令（看那一點的錄影照片）。
2. 看不懂使用者指哪裡、或要使用者決定的：`notes.py <SP> reply <編號> <問題>`，不要猜。
3. 派 agent（照第 2 步）：同一組東西的回報給同一個 agent（例如同一排桌椅的 3 則），每組一個、背景平行。brief 另外給：
   - 使用者原話（當事實，以照片還原）、截圖路徑、notes.py 印的模組座標與附近家具 id。
   - 先查原因再動手：常見是擬合把沒 `fixed` 的家具轉歪、量尺寸混到漂移的兩層、牆和貼牆物件互相吃進去。
   - 要換掉的主清單佔位沒有 id 的，先幫它們補 id（`remove_ids` 只認 id）。
4. agent 都交回後重建合併場景（模組不用單獨建），看 build log 的件數有沒有對。
5. 每則：`notes.py <SP> shot <編號>` 渲染「插旗時｜現在」→ Read 看過確認修對 → `notes.py <SP> fixed <編號> <原因＋改了什麼>`（狀態改「待確認」，對照圖附在回覆裡）。全部對照圖一次用 SendUserFile 傳給使用者。
   - 左邊是瀏覽器截圖、右邊是 Blender 渲染，光線本來就不一樣，只比形狀、位置。
   - 回覆寫白話：原因一句、改成什麼一句、不確定的地方。
6. 確認、還沒好由使用者在檢視器按（旗子變綠、或變回紅色並補一句話）；下一輪從 1 重來。

### 6. 導覽影片

使用者在管理頁遊戲版卡片按「做導覽影片」（工作排隊，`scripts/game-tour.sh`）；指令列：

```bash
scan/.venv/bin/scan game tour <遊戲版資料夾> [--plan-only]   # 輸出 <遊戲版>/導覽/：tour.mp4、shots.json、plan.png
```

- 自動挑鏡頭：每顆從空地往前推 1–2.2 m（3–5 秒），挑「新看到最多地板和家具」的，鏡頭數依地板面積（每 10 m² 一顆，4–18 顆），從出生點附近照最近鄰排、交叉淡化剪接。
- 實測：跨域合併 72 m² → 6 顆約 25 秒；自主教室-小舞台-走廊 277 m² → 14 顆約 60 秒。渲染用網頁走動模式同一套 three.js 畫法（`viewer/scripts/tour-render.mjs`：Vite＋無頭 Chrome，用 GPU），畫面跟走動模式一樣。
- 先 `--plan-only` 看 `plan.png`（箭頭＝鏡頭、編號＝順序）。鏡頭不好就改 `scan/src/scan/game/tour.py` 的參數（`EYE`、`PITCH`、`VFOV`、`SPEED`、離障礙物距離），不要手挑鏡頭。

### 7. 收尾

- 一定要看對照圖：從錄影幀號挑門、牆角、重點物件，每個場景 6–8 張，傳給使用者。
- `git add` 只加確認過的檔：`props/<檔>.py`、改過的 `room.py`、測試。不要 `git add scan/src/scan/game` 整個目錄，會把 agent 寫到一半的檔一起帶進去。commit 不 push。
- 檢視器：
  - 管理頁的遊戲版清單點開即可。
  - G 切換遊戲版和掃描版。
  - I 開家具面板，點家具顯示中文名和依據。
  - M 插旗回報、N 回報清單（見第 5 步）。
  - 卡片上「做導覽影片」「看導覽影片」（見第 6 步）。

## 清單欄位速查

| 欄位 | 用途 |
| --- | --- |
| `frame.yaw_deg` | 房間座標的方向。寫了就固定（prep、build 都照它），掃描重建後座標不會跟著轉；新空間照 prep 印的值寫 |
| `types.<名>.kind` | 家具類別（`furniture.py` 或 `props/`）；其他鍵是類別參數 |
| item `u, v, rot` | 房間座標（公尺）。rot：0＝正面朝 +v，90＝朝 −u，−90＝朝 +u，180＝朝 −v |
| item `fixed` | 量準的：不擬合、不排整齊 |
| item `sure: false` | 推測的：擬合找不到就拿掉 |
| item `wall` / 類別 `on_wall` | 貼到最近的牆 |
| item `free_rot` | 不拉成直角（斜放的椅子） |
| 類別屬性 `no_fit = True` | 吊在天花板上的：不擬合、不刪 |
| `walls` / `wall_holes`（多半寫在 `parts/walls.json`） | 手寫牆線（牆內側多邊形）、房間裡的實心柱。蓋過自動格局；合併時只換掉該模組 region 裡的 |
| `doors` | 開著的門：地板接通、門楣、90° 門板。`width`、`height`、`hinge` |
| `colors.<材質>` | `srgb`（0–1，照片在正常光線下的顏色）、`alpha`；`wall`、`floor` 是整個模組的牆色、地板色 |
| `wall_zones` / `floor_zones` | 分區：`poly` 或 `u_min…`，加 `srgb` 或 `patch`（從照片截）；地板分區可加 `draw`（`{"kind":"wood"}` 程式畫木地板，順 u 方向；`{"kind":"speckle"}` 地毯），平均色＝`srgb` |
| `floor_draw` | 模組整體的地板用程式畫（寫法同 `draw`）。**地板不可純色**：`floorpatch.py` 截不到（鏡頭很少朝下）就用這個 |
| 模組 `place` | 合併清單裡的模組擺正：`{"from":[[u,v],[u,v]],"to":[[u,v],[u,v]]}` 兩點對兩點；追蹤漂移歪掉時用，物件自動 fixed，compare 的鏡頭也跟著搬 |
| PhotoBox `min_front` | 斜拍可接受的正對度（預設 0.3；<0.3 改看平面中心的視線） |
| door `style: "frosted"` | 霧面玻璃門 |
| `ceiling_zones` | 指定區域的天花板高 `h`（自動量把挑高量成降板時用） |
| `remove_ids` / `override_types` | 片段拿掉主清單的佔位、整個換掉某類型的造型 |
| PhotoBox item | `width`、`height`、`depth`、`y0`：從錄影挑最正對的照片貼正面 |

## 常見問題

| 看到 | 原因 | 處理 |
| --- | --- | --- |
| 房間中間有白色長條、柱子 | 高櫃、機台被自動格局刻成假牆 | 派牆線 agent 寫 `walls` |
| 牆鋸齒、斜角、家具半截在牆外 | 自動格局量歪 | 同上 |
| 吊燈、線捲消失 | 被擬合當成掃描裡沒有而刪掉 | 類別加 `no_fit = True`，或 item 加 `fixed` |
| 合併後家具變兩份 | 模組的 instances.fit.json 還帶著 includes（2026-10-20 以前建的），片段被合了兩次 | 重建那個模組，新的 fit.json 不帶 includes |
| 合併場景地板全是純色 | 模組 `patch` 用合併後的座標與相機找不到照片，靜靜退回顏色；看 `模型/textures` 有沒有對應檔 | 改 `floor_draw`／`draw` |
| 地板偏藍、斑駁 | 取樣點有反光，或合併時拿到別段的照片 | `floorpatch.py` 換點，或改用 `colors.floor` |
| 門在牆前面浮著、或埋進牆 | 門的 u、v 不在牆線上 | 牆線 agent 回報的實測位置 |
| 吊著的東西被天花板藏起來 | 挑高被量成降板 | `ceiling_zones` |
| 單段跟另一段漂移（牆差 10–20 cm） | 錄影追蹤漂移 | 照掃描畫牆，家具才對得上；回報使用者 |
| 轉角斜切、檯面歪一個角度 | 沒 `fixed` 的家具被擬合轉歪（看 instances.fit.json 的 `fit.turn_deg`、rot 跟清單差很多） | 逐件量準、加 `fixed` |
| 檯面上的東西埋進牆、貼牆海報看不到 | 量深度時背面取到漂移那層、前緣取正常那層，物件做太深；或貼牆物件寫死 u、牆線一移就被蓋住 | 同一層量前後緣；牆移了，檢查寫死 u 的貼牆物件 |
| 家具間距太近 | 家具尺寸量大（水平面被桌上的東西、人帶大），不是房間量窄 | 先量兩側靠牆家具到牆的距離確認房間寬，再量家具本身（桌腳、框） |

## 工具一覽（`$T` = `scan/tools/game`）

| 工具 | 用法 |
| --- | --- |
| `prep.py <段> <SP>` | 開空間：ref/layout.pkl、plan.png、plan.json |
| `look.py <段> <layout.pkl> out.jpg 名:u,v,h …` | 每個點挑 2 張看得清楚的照片 |
| `frame.py <段> out.jpg 幀號 …` | 原始幀（去畸變） |
| `scanbox.py <段> <layout.pkl> 前綴 u0 u1 v0 v1 [h0 h1]` | 掃描點量尺寸＋三視圖（快取在 ~/.cache/scan-game） |
| `propview.py <段> <layout.pkl> 片段.json out.jpg 幀,…` | 只建一個片段，跟照片、掃描並排 |
| `walltool.py <SP> out.png [u0,v0,u1,v1] [px/m]` | 牆線、門、region 畫在規劃圖上 |
| `floorpatch.py <段> <layout.pkl> out.jpg u,v …` | 試地板照片取樣點 |
| `compare.py <段或場景> <遊戲版模型> out.jpg [幀,…] [--seg 段名] [--scan]` | 照片｜遊戲版（`--scan` 加掃描欄） |
| `fpview.py <場景> <清單> out.png [x0,z0,x1,z1]` | 合併場景的格局與各模組牆線（世界座標） |
| `notes.py <SP> [--all]`／`shot`／`reply`／`fixed <編號> …` | 使用者插旗的回報：列出（模組座標、家具在哪個檔）、從插旗視角重拍、回覆 |
