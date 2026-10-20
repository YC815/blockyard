# 物件還原（派給 agent 的共用說明）

目標：把一個空間裡的一件或幾件真實物件，重建成遊戲版用的輕量 3D 模型，造型、尺寸、顏色、位置都要貼近真實。你負責的物件、空間、代號寫在任務裡。
多從不同角度看錄影的照片，把造型細節做出來（機身分段、蓋子、把手、面板、腳、抽屜分格、出風管）。一件大約幾十到幾百個方塊、圓柱就夠，不要做到幾千個面。

## 路徑（repo 根目錄 `/Users/yushunchen/.z/pr/gemini336/scaner_school`，指令都在這裡跑）

- `$SEG`：段資料夾 `data/projects/<專案>/段/<段名>`（掃描模型、錄影）
- `$SP`：遊戲版空間資料夾 `data/projects/<專案>/遊戲版/<空間>`
  - `$SP/instances.json`：主清單，只能讀
  - `$SP/ref/layout.pkl`（下面叫 `$LAY`）：房間座標的定義
  - `$SP/ref/plan.png`：房間座標俯視圖，每公尺 40 px，左上角座標在 `$SP/ref/plan.json`
- `$T` = `scan/tools/game`；Python 用 `scan/.venv/bin/python`

## 房間座標

- u、v 是公尺，地板高 0。u 往右、v 往下（同規劃圖）。工具會換算成掃描座標。
- `rot`（度）：0＝正面（+z）朝 +v、本地 x 沿 +u；90＝正面朝 −u；−90＝正面朝 +u；180＝正面朝 −v。

## 工具（每個約 10–40 秒）

- 找照片：`$T/look.py $SEG $LAY out.jpg 名稱:u,v,h [名稱:u,v,h …]`
  - 每個點挑 2 張看得最清楚的幀，圖上標幀號 #。
  - 點選在物件表面或中心，h 是離地高。
- 原始照片：`$T/frame.py $SEG out.jpg 幀號 [幀號…]`
  - 1280×720，已去畸變。
  - 附近幀號可以換角度。
- 量尺寸：`$T/scanbox.py $SEG $LAY 前綴 u0 u1 v0 v1 [h0 h1]`
  - 印出方框裡掃描點的範圍、百分位、俯視最小外接矩形、高度分布。
  - 存三張圖：`_top`、`_front`（u–高度）、`_side`（v–高度），每格 1 cm。
  - 黑色、透明、反光的東西量不到，要靠照片判斷。
- 對照：`$T/propview.py $SEG $LAY 你的片段.json out.jpg 幀號,幀號,…`
  - 只建你的片段，從那幾幀的相機位置渲染。
  - 每列三張：照片｜掃描｜你的模型。
  - 至少挑 3 個不同角度。

## 只寫這兩個檔

### 1. `scan/src/scan/game/props/<空間代號>_<你的代號>.py`：參數化模型

照 `scan/src/scan/game/furniture.py` 的寫法（先讀它）：

```python
from dataclasses import dataclass
from scan.game.mesh import box, cylinder   # box(center, size, yaw=0)、cylinder(p0, p1, r, sections)

@dataclass
class KuaLaserBig:
    """大型雷射切割機：黑色機身、上蓋……（照片 #4980、#2712）"""
    width: float = 2.1
    def parts(self):
        return [("kuaLaserBig_body", box([0, 0.5, 0], [self.width, 1.0, 1.3])), ...]
```

- **原點**：在物件正下方地面，正面朝 +z，單位公尺。`parts()` 回傳 `[(材質名, trimesh 網格)]`。
- **類別名**：要獨特。目錄裡每個 dataclass 都會自動註冊成家具類型（kind＝類別名）。
- **說明第一句是中文名**（「大型雷射切割機：……」），檢視器會拿來顯示。
- **材質名**：加你的前綴（`kuaLaserBig_body`）。
  - 現成材質：`black_metal`、`gold`、`glass`（半透明）、`lamp_glow`（發光：螢幕、指示燈）。
- **吊在天花板上的東西**（吊燈、線捲、管線）：在檔尾加 `類別.no_fit = True`，擬合才不會把它移走或刪掉。
  - 用迴圈設定時，最後要 `del` 掉迴圈變數。
- **不要改** `furniture.py`、`room.py`、別人的檔。

### 2. `$SP/parts/<你的代號>.json`：位置、顏色

```json
{
  "types": {"kua_laser_big": {"kind": "KuaLaserBig"}},
  "items": [{"type": "kua_laser_big", "id": "kua_laser_big_1", "u": -3.52, "v": -3.93, "rot": -90, "fixed": true,
             "from": "照片 #4980、#2712；scanbox 量 2.10×1.35×1.08"}],
  "colors": {"kuaLaserBig_body": {"srgb": [0.08, 0.08, 0.09], "from": "照片 #4980：黑色機身"}},
  "remove_ids": ["laser_big"]
}
```

- **命名**：`types`、`id` 加你的前綴。
- **`fixed: true`**：自己量準的物件加這個，建置時不會被自動擬合移動或排整齊。
- **放在檯面上的東西**：在模型裡把底部抬高，不要另外寫 y。
- **可以逐件覆寫的參數**：只有 length、width、depth、height、y0、seats、mat、top、body。其他參數寫在 types，需要不同參數就開不同的 type。
- **`remove_ids`**：主清單裡被你取代的佔位物件 id。
- **`override_types`**：整個換掉某類型的造型，例如 `{"chair": {"kind": "你的精修椅"}}`，清單裡所有 chair 都會換，不用重擺。
- **照片貼片**（控制面板、貼紙、海報、機台正面）：寫一個 `"kind": "PhotoBox"` 的 item。
  - 帶 `width`、`height`、`depth`（貼紙約 0.005）、`y0`（底部離地）。
  - 系統會挑最正對的錄影照片，貼在它的正面（+z）。
- **顏色**：用 sRGB 0–1，從正常光線下的照片判斷，不要照搬掃描色（偏暗）。
  - 半透明的加 `"alpha": 0.4`。
- **天花板高度量錯**（吊著的東西被藏起來）：寫 `"ceiling_zones": [{"name": "<前綴>_ceil", "poly": [[u, v], …], "h": 3.03}]`。

## 驗證與回報

1. 確認類別有註冊：`scan/.venv/bin/python -c "from scan.game.props import discover; print(discover().keys())"`
2. 用 propview 從至少 3 個角度對照，根據結果修 1–2 輪。
3. 不要跑整間的 `scan game build`，不要 git commit，不要在前景跑不會結束的指令。
4. 回報（繁體中文、白話）：
   - 做了哪些物件、根據哪些幀。
   - 尺寸怎麼量的。
   - 最後一張 propview 圖的路徑。
   - 還不像的地方。
   - 主清單裡發現的錯（位置、重複、門），只回報、不要改。
