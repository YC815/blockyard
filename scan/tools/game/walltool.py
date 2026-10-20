"""walltool.py <遊戲版空間資料夾> <out.png> [u0,v0,u1,v1 只看這塊] [每公尺幾 px，預設 80]：牆線檢查（先跑 prep.py）。
在 ref/plan.png 上畫：紅＝清單（含 parts/*.json）的 walls、wall_holes；藍＝doors；綠＝region；黃＝自動量的輪廓（參考，常量歪）。
格線每 1 m 粗、每 0.25 m 細。"""
import json
import pickle
import sys
from pathlib import Path

import cv2
import numpy as np

from scan.game.layout import to_room
from scan.game.room import load_spec

space, out = Path(sys.argv[1]), sys.argv[2]
crop = [float(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 and sys.argv[3] else None
P = float(sys.argv[4]) if len(sys.argv) > 4 else 80
meta = json.loads((space / "ref" / "plan.json").read_text())
U0, V0, ppm0 = meta["u0"], meta["v0"], meta["ppm"]
spec = load_spec(space / "instances.json")
L = pickle.loads((space / "ref" / "layout.pkl").read_bytes())
im = cv2.resize(cv2.imread(str(space / "ref" / "plan.png")), None, fx=P / ppm0, fy=P / ppm0, interpolation=cv2.INTER_LINEAR)
im = (im * 0.75 + 255 * 0.25).astype(np.uint8)  # 淡一點，線比較清楚
H, W = im.shape[:2]


def px(uv):
    return ((np.asarray(uv, float) - [U0, V0]) * P).astype(np.int32)


for k in range(int((W - 1) / P * 4) + 1):
    x = int(k * P / 4)
    im[:, x] = im[:, x] * (0.55 if k % 4 == 0 else 0.85)
for k in range(int((H - 1) / P * 4) + 1):
    y = int(k * P / 4)
    im[y, :] = im[y, :] * (0.55 if k % 4 == 0 else 0.85)
cv2.polylines(im, [px(to_room(L.outline, L.yaw_deg))], True, (0, 200, 230), 1)
if "region" in spec:
    cv2.polylines(im, [px(spec["region"])], True, (0, 160, 0), 1)
if "walls" in spec:
    cv2.polylines(im, [px(spec["walls"])], True, (0, 0, 230), 2)
for h in spec.get("wall_holes", []):
    cv2.polylines(im, [px(h)], True, (0, 0, 230), 2)
for d in spec.get("doors", []):
    a = np.radians(d["rot"])
    along = np.array([np.cos(a), -np.sin(a)]) * d.get("width", 0.9) / 2  # 門寬沿家具本地 x
    c = np.array([d["u"], d["v"]])
    cv2.line(im, tuple(map(int, px(c - along))), tuple(map(int, px(c + along))), (230, 80, 0), 3)
for u in range(int(np.ceil(U0)), int(U0 + W / P) + 1):
    cv2.putText(im, str(u), (int((u - U0) * P) + 3, 16), 0, 0.5, (0, 0, 160), 1)
for v in range(int(np.ceil(V0)), int(V0 + H / P) + 1):
    cv2.putText(im, str(v), (3, int((v - V0) * P) - 3), 0, 0.5, (0, 0, 160), 1)
if crop:
    u0, v0, u1, v1 = crop
    im = im[max(0, int((v0 - V0) * P)):int((v1 - V0) * P), max(0, int((u0 - U0) * P)):int((u1 - U0) * P)]
cv2.imwrite(out, im)
print(f"walls {len(spec['walls'])} 點" if "walls" in spec else "清單還沒有 walls", f"，圖 {im.shape[1]}×{im.shape[0]}")
