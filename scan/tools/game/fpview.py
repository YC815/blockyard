"""fpview.py <場景或段> <instances.json> <out.png>：只算格局＋套模組牆線，俯視畫掃描（底）＋牆（紅），每公尺 40 px。L 快取在 <out>.L.pkl。"""
import sys, json, pickle, numpy as np, cv2, trimesh
from pathlib import Path
from scan.game.layout import measure
from scan.game.room import load_spec, merge_modules, apply_walls, door_rects
from scan.game.mesh import wall_segments
from shapely.ops import unary_union
seg, inst, out = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
cache = Path(out + ".L.pkl")
scan = trimesh.load(seg / "模型" / "scene.glb", force="mesh")
if cache.exists(): L = pickle.loads(cache.read_bytes())
else:
    L = measure(scan, multi=(seg / "場景.json").exists()); cache.write_bytes(pickle.dumps(L))
spec = load_spec(inst)
if "modules" in spec: spec = merge_modules(seg, spec, L, inst.parent)
apply_walls(L, spec)
area = L.footprint if L.footprint is not None else __import__("shapely.geometry").geometry.Polygon(L.outline)
if spec.get("doors"): area = unary_union([area, *door_rects(L, spec)]).buffer(0)
P = 40; v = scan.vertices
y0 = L.floor_y
keep = (v[:, 1] < y0 + 1.6)
b = area.bounds  # 範圍也包住牆線：手工合併的模組底下沒有掃描
lo = np.minimum(v[keep][:, [0, 2]].min(0), b[:2]) - 1; hi = np.maximum(v[keep][:, [0, 2]].max(0), b[2:]) + 1
W, H = (int((hi - lo)[0] * P), int((hi - lo)[1] * P))
im = np.full((H, W, 3), 255, np.uint8)
f = scan.faces; fv = v[f]; ok = fv[:, :, 1].max(1) < y0 + 1.6
order = np.argsort(fv[:, :, 1].mean(1))
cols = scan.visual.to_color().vertex_colors[:, :3] if hasattr(scan.visual, "to_color") else None
for i in order:
    if not ok[i]: continue
    pts = ((fv[i][:, [0, 2]] - lo) * P).astype(np.int32)
    c = cols[f[i][0]][::-1].tolist() if cols is not None else (180, 180, 180)
    cv2.fillPoly(im, [pts], [int(x) for x in c])
for a, b, n in wall_segments(area):
    cv2.line(im, tuple(((a - lo) * P).astype(int)), tuple(((b - lo) * P).astype(int)), (0, 0, 255), 2)
from scan.game.layout import to_world
for o in spec.get("wall_outlines", []):
    for key, col in (("region", (0, 170, 0)), ("poly", (255, 80, 0))):
        q = ((to_world(np.asarray(o[key], float), L.yaw_deg) - lo) * P).astype(np.int32)
        cv2.polylines(im, [q], True, col, 1)
crop = [float(c) for c in sys.argv[4].split(",")] if len(sys.argv) > 4 else None
for x in range(int(np.floor(lo[0])), int(hi[0]) + 1):
    X = int((x - lo[0]) * P); cv2.line(im, (X, 0), (X, H), (0, 160, 0), 1); cv2.putText(im, str(x), (X + 2, 14), 0, .45, (0, 120, 0), 1)
for z in range(int(np.floor(lo[1])), int(hi[1]) + 1):
    Z = int((z - lo[1]) * P); cv2.line(im, (0, Z), (W, Z), (0, 160, 0), 1); cv2.putText(im, str(z), (2, Z - 2), 0, .45, (0, 120, 0), 1)
if crop:
    x0, z0, x1, z1 = crop
    im = cv2.resize(im[int((z0 - lo[1]) * P):int((z1 - lo[1]) * P), int((x0 - lo[0]) * P):int((x1 - lo[0]) * P)], None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
cv2.imwrite(out, im)
print("yaw", L.yaw_deg, "floor", L.floor_y)
