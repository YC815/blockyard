"""drawplan.py <場景資料夾> <場景清單> <空間資料夾>：給網頁畫佈局當底圖，寫 <空間>/ref/：
  plan.png：合併場景房間座標的俯視圖（u 朝右、v 朝下），掃描貼圖（2 m 以下）＋目前牆線（紅），每公尺 40 px，沒有格線
  plan.json：{"u0","v0","ppm","yaw_deg","scene"}，u0、v0 是左上角
清單裡帶 "drawing" 的模組不算（底圖只給周圍，不畫 drawing 自己的牆）。量格局很慢，結果快取在 ref/layout.scene.pkl（場景重新掃描後刪掉）。"""
import json
import pickle
import sys
from pathlib import Path

import cv2
import numpy as np
import trimesh

from scan.game.layout import measure, to_room
from scan.game.mesh import wall_segments
from scan.game.room import apply_walls, attach_transform, door_rects, load_spec, merge_modules
from shapely.geometry import Polygon
from shapely.ops import unary_union

PPM = 40
scene, inst, space = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
ref = space / "ref"
ref.mkdir(parents=True, exist_ok=True)
scan = trimesh.load(scene / "模型" / "scene.glb", force="mesh")
cache = ref / "layout.scene.pkl"
if cache.exists():
    L = pickle.loads(cache.read_bytes())
else:
    L = measure(scan, multi=(scene / "場景.json").exists())
    cache.write_bytes(pickle.dumps(L))
spec = load_spec(inst)
spec["modules"] = [m for m in spec.get("modules", []) if "drawing" not in m]
if spec["modules"]:
    spec = merge_modules(scene, spec, L, inst.parent)
apply_walls(L, spec)
area = L.footprint if L.footprint is not None else Polygon(L.outline)
if spec.get("doors"):
    area = unary_union([area, *door_rects(L, spec)]).buffer(0)

y0 = L.floor_y
v = scan.vertices
keep = v[:, 1] < y0 + 1.6
uv = to_room(v[:, [0, 2]], L.yaw_deg)
lo = np.floor(uv[keep].min(0)) - 1
hi = np.ceil(uv[keep].max(0)) + 1
W, H = int((hi - lo)[0] * PPM), int((hi - lo)[1] * PPM)
im = np.full((H, W, 3), 40, np.uint8)  # 深底：四樓外廊的地磚接近白色
f = scan.faces
ok = v[f][:, :, 1].max(1) < y0 + 1.6
order = np.argsort(v[f][:, :, 1].mean(1))
cols = scan.visual.vertex_colors[:, :3]
px = ((uv - lo) * PPM).astype(np.int32)
for i in order:
    if ok[i]:
        cv2.fillPoly(im, [px[f[i]]], [int(x) for x in cols[f[i][0]][::-1]])
for a, b, n in wall_segments(area):
    p, q = ((to_room(np.array([a, b]), L.yaw_deg) - lo) * PPM).astype(int)
    cv2.line(im, tuple(int(x) for x in p), tuple(int(x) for x in q), (0, 0, 255), 2)
for a in spec.get("attach", []):  # 整組搬進來的舊遊戲版：畫碰撞網格的地板輪廓（藍），下面畫辦公室時才知道隔壁到哪裡
    game = inst.parent / a["game"]
    frame = json.loads((game / "instances.fit.json").read_text())["frame"]
    T = attach_transform(frame["yaw_deg"], L.yaw_deg, a["du"], a["dv"], L.floor_y - frame["floor_y"])
    c = trimesh.load(game / "模型" / "collision.glb", force="mesh")
    c.apply_transform(T)
    q = ((to_room(c.vertices[:, [0, 2]], L.yaw_deg) - lo) * PPM).astype(np.int32)
    for tri in c.faces[c.vertices[c.faces][:, :, 1].max(1) < y0 + 0.2]:
        cv2.fillPoly(im, [q[tri]], (150, 110, 70))
cv2.imwrite(str(ref / "plan.png"), im)
(ref / "plan.json").write_text(json.dumps({"u0": float(lo[0]), "v0": float(lo[1]), "ppm": PPM, "yaw_deg": float(L.yaw_deg), "scene": scene.name}, ensure_ascii=False))
print(f"寫出 {ref}：plan.png {W}×{H}，左上角 (u {lo[0]:g}, v {lo[1]:g})、{PPM} px/m、yaw {L.yaw_deg}")
