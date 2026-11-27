"""prep.py <段資料夾> <遊戲版空間資料夾>：一個空間開工前跑一次，寫出 <空間>/ref/：
  layout.pkl：自動量的格局（地板高、房間方向、輪廓），look／scanbox／propview／floorpatch 的 <layout.pkl> 參數都用它
  plan.png：房間座標的俯視圖（掃描貼圖，2 m 以下），每公尺 40 px，格線每 1 m、邊上標 u（往右）、v（往下）
  plan.json：plan.png 左上角的 (u0, v0)、每公尺 px、段資料夾名，walltool 用
空間已經有 instances.json 且寫了 frame.yaw_deg 就用它（scan game build 也是），沒有就用這次量到的，新清單照印出來的值寫。"""
import json
import pickle
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
import trimesh

from scan.game.layout import measure, to_room, to_world

seg, space = Path(sys.argv[1]), Path(sys.argv[2])
ref = space / "ref"
ref.mkdir(parents=True, exist_ok=True)
L = measure(trimesh.load(seg / "模型" / "scene.glb", force="mesh"))
spec_path = space / "instances.json"
yaw = json.loads(spec_path.read_text()).get("frame", {}).get("yaw_deg") if spec_path.exists() else None
if yaw is not None:  # 已經有清單：房間座標以清單為準（掃描重建後自動量的方向會差零點幾度，片段裡的座標不能跟著轉）
    if abs(yaw - L.yaw_deg) > 0.01:
        print(f"房間方向用清單的 {yaw}°（這次量到 {L.yaw_deg}°）")
    L.yaw_deg = yaw
(ref / "layout.pkl").write_bytes(pickle.dumps(L))
uv = to_room(L.outline, L.yaw_deg)
u0, v0 = np.floor(uv.min(0)) - 1
u1, v1 = np.ceil(uv.max(0)) + 1
PPM = 40
cx, cz = to_world(np.array([(u0 + u1) / 2, (v0 + v1) / 2]), L.yaw_deg)
B = "/Applications/Blender.app/Contents/MacOS/Blender"
with tempfile.TemporaryDirectory() as d:
    out = f"{d}/plan.png"
    subprocess.run([B, "-b", "-P", str(Path(__file__).parent / "bl_top.py"), "--", str(seg / "模型" / "scene.glb"), out,
                    str(cx), str(cz), str(L.floor_y + 2.0), str(L.yaw_deg), str(u1 - u0), str(v1 - v0), str(PPM)], capture_output=True)
    im = cv2.imread(out)
if im is None:
    sys.exit("Blender 俯視渲染失敗（檢查 /Applications/Blender.app）")
for u in range(int(u0), int(u1) + 1):
    x = int((u - u0) * PPM)
    im[:, min(x, im.shape[1] - 1)] //= 2
    cv2.putText(im, str(u), (x + 2, 14), 0, 0.4, (0, 0, 200), 1)
for v in range(int(v0), int(v1) + 1):
    y = int((v - v0) * PPM)
    im[min(y, im.shape[0] - 1), :] //= 2
    cv2.putText(im, str(v), (2, y - 2), 0, 0.4, (0, 0, 200), 1)
cv2.imwrite(str(ref / "plan.png"), im)
(ref / "plan.json").write_text(json.dumps({"u0": float(u0), "v0": float(v0), "ppm": PPM, "segment": seg.name, "yaw_deg": float(L.yaw_deg)}, ensure_ascii=False))
print(f"寫出 {ref}：plan.png 左上角 (u {u0:g}, v {v0:g})、{PPM} px/m；frame.yaw_deg = {L.yaw_deg}、地板 y = {L.floor_y:.3f}")
