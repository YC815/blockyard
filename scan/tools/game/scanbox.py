"""scanbox.py <段資料夾> <layout.pkl> <out 前綴> u0 u1 v0 v1 [h0 h1]：房間座標的方框裡（離地 h0–h1，預設 0–2.6 m）的掃描點：
印出尺寸（u、v、高度範圍與百分位、最小外接矩形），存三張圖：<前綴>_top.png（俯視，顏色＝高度）、_front.png（u–高度，掃描色）、_side.png（v–高度，掃描色）。
每格 1 cm，格線每 10 cm（淡）／1 m（深），座標標在邊上。"""
import sys, pickle, numpy as np, cv2, trimesh
from pathlib import Path
from scan.game.layout import to_room
seg, L, out = Path(sys.argv[1]), pickle.load(open(sys.argv[2], "rb")), sys.argv[3]
u0, u1, v0, v1 = map(float, sys.argv[4:8]); h0, h1 = (map(float, sys.argv[8:10]) if len(sys.argv) > 9 else (0.0, 2.6))
glb = seg / "模型" / "scene.glb"
cache = Path.home() / ".cache" / "scan-game" / f"{seg.name}-{int(glb.stat().st_mtime)}.npz"  # 每段只取樣一次（取樣一次要 2 GB 記憶體）；模型重建就重取
cache.parent.mkdir(parents=True, exist_ok=True)
if cache.exists():
    z = np.load(cache); pts, cols = z["pts"].astype(float), z["cols"].astype(float)
else:
    m = trimesh.load(glb, force="mesh")
    pts, fi = trimesh.sample.sample_surface_even(m, 4_000_000, seed=0)
    cols = np.asarray((m.visual.to_color() if hasattr(m.visual, "to_color") else m.visual).vertex_colors, float)[:, :3][m.faces[fi]].mean(1)
    del m
    tmp = cache.with_suffix(f".{np.random.randint(1e9)}.npz")
    np.savez(tmp, pts=pts.astype(np.float32), cols=cols.astype(np.uint8)); tmp.rename(cache)
uv = to_room(pts[:, [0, 2]], L.yaw_deg); h = pts[:, 1] - L.floor_y
sel = (uv[:, 0] > u0) & (uv[:, 0] < u1) & (uv[:, 1] > v0) & (uv[:, 1] < v1) & (h > h0) & (h < h1)
P, H, C = uv[sel], h[sel], cols[sel]
print(f"點數 {sel.sum()}")
if sel.sum() == 0: sys.exit()
for name, x in (("u", P[:, 0]), ("v", P[:, 1]), ("高度", H)):
    print(f"{name}: {x.min():.3f} ~ {x.max():.3f}；百分位 2/50/98 = {np.percentile(x, [2, 50, 98]).round(3).tolist()}")
r = cv2.minAreaRect((P * 100).astype(np.float32))
print(f"俯視最小外接矩形：中心 ({r[0][0]/100:.3f}, {r[0][1]/100:.3f})、{r[1][0]/100:.3f}×{r[1][1]/100:.3f} m、角度 {r[2]:.1f}°")
hist, e = np.histogram(H, bins=np.arange(h0, h1 + 0.05, 0.05))
print("高度分布（每 5 cm 點數）：" + " ".join(f"{e[i]:.2f}:{c}" for i, c in enumerate(hist) if c))
def img(a, b, ra, rb, col, name, xlabel, ylabel, flip):
    W, Hh = int((ra[1] - ra[0]) * 100) + 1, int((rb[1] - rb[0]) * 100) + 1
    im = np.full((Hh, W, 3), 255, np.uint8)
    x = ((a - ra[0]) * 100).astype(int); y = ((b - rb[0]) * 100).astype(int)
    if flip: y = Hh - 1 - y
    ok = (x >= 0) & (x < W) & (y >= 0) & (y < Hh)
    im[y[ok], x[ok]] = col[ok]
    for k in np.arange(np.ceil(ra[0] * 10) / 10, ra[1], 0.1):
        xx = int((k - ra[0]) * 100); im[:, xx] = im[:, xx] * 0.8 if abs(k - round(k)) > 1e-6 else im[:, xx] * 0.4
        if abs(k * 2 - round(k * 2)) < 1e-6: cv2.putText(im, f"{k:.1f}", (xx + 2, 12), 0, 0.35, (0, 0, 200), 1)
    for k in np.arange(np.ceil(rb[0] * 10) / 10, rb[1], 0.1):
        yy = int((k - rb[0]) * 100); yy = Hh - 1 - yy if flip else yy
        im[yy, :] = im[yy, :] * 0.8 if abs(k - round(k)) > 1e-6 else im[yy, :] * 0.4
        if abs(k * 2 - round(k * 2)) < 1e-6: cv2.putText(im, f"{k:.1f}", (2, yy - 2), 0, 0.35, (0, 0, 200), 1)
    cv2.putText(im, f"x={xlabel} y={ylabel}", (2, Hh - 4), 0, 0.4, (200, 0, 0), 1)
    cv2.imwrite(f"{out}_{name}.png", im)
hc = cv2.applyColorMap(((H - h0) / (h1 - h0) * 255).astype(np.uint8).reshape(-1, 1), cv2.COLORMAP_JET).reshape(-1, 3)
o = np.argsort(H)
img(P[o, 0], P[o, 1], (u0, u1), (v0, v1), hc[o], "top", "u", "v（往下增加）", False)
bgr = C[:, ::-1].astype(np.uint8)
img(P[:, 0], H, (u0, u1), (h0, h1), bgr, "front", "u", "高度", True)
img(P[:, 1], H, (v0, v1), (h0, h1), bgr, "side", "v", "高度", True)
