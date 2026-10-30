"""從原始照片做材質：水平面（地板、桌面）正射截圖做成可平鋪貼圖；布料、皮革、牆取多張照片的中位顏色。
frames：[(SegmentReader 的段, frames.csv 列, 相機（光學）→ 世界（scene.glb 座標）4×4)]。"""

from __future__ import annotations

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter

from scan.d2c import undistort


def _project(K, T_wc, P):
    T_cw = np.linalg.inv(T_wc)
    pc = P @ T_cw[:3, :3].T + T_cw[:3, 3]
    z = pc[..., 2]
    u = K[0, 0] * pc[..., 0] / np.maximum(z, 1e-6) + K[0, 2]
    v = K[1, 1] * pc[..., 1] / np.maximum(z, 1e-6) + K[1, 2]
    return u, v, z


def plane_patch(frames, center, e1, e2, size: float, px: int = 512, max_dist: float = 2.6, top: int = 40, size_v: float | None = None, px_v: int | None = None,
                tol: float | None = None, min_front: float = 0.3):
    """平面上以 center 為中心、沿 e1（影像右）size 公尺、e2（影像下）size_v 公尺（預設同 size）的長方形，正射截成 px_v×px（BGR）。
    平面的正面是 e1 × e2 的反方向（相機要從那一側看）。挑：整塊在畫面內、距離 max_dist 內、九個點沒被擋住（量得到的深度要吻合，量不到的黑色亮面不算）、
    越正對越好、越清楚越好。tol：深度吻合的容許（公尺），預設依距離。回傳 (影像, 分數)；找不到回 (None, 0)。"""
    e1, e2 = np.asarray(e1, float), np.asarray(e2, float)
    size_v = size if size_v is None else size_v
    px_v = px if px_v is None else px_v
    gu, gv = np.meshgrid((np.arange(px) + 0.5) / px * size - size / 2, (np.arange(px_v) + 0.5) / px_v * size_v - size_v / 2)
    P = np.asarray(center, float) + gu[..., None] * e1 + gv[..., None] * e2
    face = -np.cross(e1, e2)  # 朝相機那一側
    corners = P[[0, 0, -1, -1], [0, -1, 0, -1]]
    cands = []
    for i, (seg, row, T) in enumerate(frames):
        K = seg.color.matrix()
        u, v, z = _project(K, T, corners)
        W, H = seg.color.width, seg.color.height
        if (z <= 0.3).any() or (z > max_dist).any() or (u < 5).any() or (u > W - 5).any() or (v < 5).any() or (v > H - 5).any():
            continue
        look = T[:3, :3] @ np.array([0, 0, 1.0])
        if min_front < 0.3:  # 斜拍：鏡頭本身可能沒朝著平面，改看平面中心的視線
            look = np.asarray(center, float) - T[:3, 3]
            look /= np.linalg.norm(look)
        frontal = float(-look @ face)
        if frontal > min_front:
            cands.append((frontal, i))
    if not cands:
        return None, 0.0
    best, best_score = None, 0.0
    check = P[[0, 0, 0, px_v // 2, px_v // 2, px_v // 2, -1, -1, -1], [0, px // 2, -1, 0, px // 2, -1, 0, px // 2, -1]]  # 九個點
    for frontal, i in sorted(cands, reverse=True)[:top]:
        seg, row, T = frames[i]
        # 遮擋檢查：九個點在深度圖上量到的距離要跟平面的距離一致，前面沒有東西擋著
        u, v, z = _project(seg.small.matrix(), T, check)
        depth = seg.aligner(seg.reader.depth(row.idx)) / 1000.0
        dh, dw = depth.shape
        d = depth[np.clip(v.astype(int), 0, dh - 1), np.clip(u.astype(int), 0, dw - 1)]
        t = 0.05 + 0.02 * z if tol is None else tol  # tol：書櫃這種東西在平面前面凸出一截的放寬
        if np.any((d > 0) & (d < z - t)) or (d > 0).sum() < 3:  # 有量得到、而且比平面近的東西＝被擋住；黑色亮面量不到深度（0）不算擋，但至少要有 3 點量得到
            continue
        if not np.all((d == 0) | (np.abs(d - z) < t)):
            continue
        img = undistort(seg.reader.color(row.idx), seg.maps)
        sharp = cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
        score = frontal * np.sqrt(sharp)
        if score > best_score:
            u, v, _ = _project(seg.color.matrix(), T, P)
            best = cv2.remap(img, u.astype(np.float32), v.astype(np.float32), cv2.INTER_LINEAR)
            best_score = score
    return best, best_score


def horizontal_patch(frames, center_xz, y: float, size: float, yaw_deg: float, **kw):
    """y 高度的水平面（從上往下看），跟房間主方向對齊的正方形。見 plane_patch。"""
    c, s = np.cos(np.radians(yaw_deg)), np.sin(np.radians(yaw_deg))
    return plane_patch(frames, [center_xz[0], y, center_xz[1]], [c, 0, s], [-s, 0, c], size, **kw)


def shrinking_patch(frames, center_xz, y: float, size: float, yaw_deg: float, min_size: float = 0.4):
    """horizontal_patch，找不到就縮小再找（size、×0.75、×0.5…到 min_size）：很少往下拍的錄影，一張照片裝不下大塊地板
    （公民素養坊：相機平均俯 15°，0.8 m 見方整段找不到，0.6 m 找得到）。回傳 (影像, 分數, 用的邊長)；都找不到回 (None, 0, size)。"""
    s = size
    while s >= min_size - 1e-9:
        img, score = horizontal_patch(frames, center_xz, y, s, yaw_deg)
        if img is not None:
            return img, score, s
        s = round(s * 0.75, 2)
    return None, 0.0, size


def tileable(img: np.ndarray) -> np.ndarray:
    """錯開半張、用中間高四周低的權重跟原圖混合：結果左右、上下接得起來（接縫處完全是另一張的中間）。"""
    h, w = img.shape[:2]
    wy = np.sin(np.linspace(0, np.pi, h))[:, None] ** 2
    wx = np.sin(np.linspace(0, np.pi, w))[None, :] ** 2
    a = (wy * wx)[..., None]
    shifted = np.roll(np.roll(img, h // 2, 0), w // 2, 1)
    b = np.roll(np.roll(a, h // 2, 0), w // 2, 1)
    out = (img.astype(float) * a + shifted.astype(float) * b) / np.maximum(a + b, 1e-6)
    return np.clip(out, 0, 255).astype(np.uint8)


def _wrap_noise(rng, h: int, w: int, sx: float, sy: float) -> np.ndarray:
    """左右、上下接得起來的平滑雜訊，縮放到 -1～1。"""
    n = gaussian_filter(rng.standard_normal((h, w)), (sy, sx), mode="wrap")
    return n / max(np.abs(n).max(), 1e-6)


def draw_planks(srgb, width: float = 0.15, length: float = 1.5, tile: float = 4.8, px: int = 2048, tone: float = 0.035, seed: int = 0) -> np.ndarray:
    """程式畫木地板（BGR、可平鋪），木板順影像橫向：鏡頭很少朝下、截不到地板照片時用。一張 tile 公尺；每片木板有自己的色差和木紋，平均色＝srgb（0–1）。"""
    rng = np.random.default_rng(seed)
    rows = max(1, round(tile / width))
    cols = max(1, round(tile / length))
    ppm = px / tile
    edge_y = np.round(np.arange(rows + 1) * px / rows).astype(int)
    warp = _wrap_noise(rng, px, px, 0.5 * ppm, 0.08 * ppm)  # 山形紋：等高線被低頻雜訊推彎
    fine = _wrap_noise(rng, px, px, 0.25 * ppm, 0.004 * ppm)  # 順著木板的細纖維
    yy = np.arange(px)[:, None] / ppm
    rings = np.sin(2 * np.pi * (yy / 0.06 + 7 * warp))
    gray = np.ones((px, px))
    for r in range(rows):
        y0, y1 = edge_y[r], edge_y[r + 1]
        start = rng.integers(px)
        cuts = (start + np.arange(cols) * px // cols) % px
        cols_x = np.sort(cuts)
        for i, x0 in enumerate(cols_x):
            x1 = cols_x[(i + 1) % cols] + (px if i == cols - 1 else 0)
            dy, dx = rng.integers(px, size=2)  # 每片拿不同位置的木紋
            xs = np.arange(x0, x1) % px
            ys = np.arange(y0, y1)
            g = 0.5 * np.roll(np.roll(rings, dy, 0), dx, 1)[np.ix_(ys, xs)] + 0.8 * np.roll(np.roll(fine, dy, 0), dx, 1)[np.ix_(ys, xs)]
            gray[np.ix_(ys, xs)] = 1 + rng.normal(0, tone) + 0.09 * g
            gray[np.ix_(ys, xs[:2])] *= 0.8  # 接縫
        gray[y0:y0 + 2] *= 0.8
    gray = gray / gray.mean()
    return np.clip(gray[..., None] * np.asarray(srgb, float)[::-1] * 255, 0, 255).astype(np.uint8)


def draw_speckle(srgb, tile: float = 1.6, px: int = 1024, amount: float = 0.1, seed: int = 0) -> np.ndarray:
    """程式畫地毯、塑膠地板（BGR、可平鋪）：細顆粒＋大片深淺。"""
    rng = np.random.default_rng(seed)
    ppm = px / tile
    gray = 1 + amount * (0.7 * _wrap_noise(rng, px, px, 0.004 * ppm, 0.004 * ppm) + 0.5 * _wrap_noise(rng, px, px, 0.15 * ppm, 0.15 * ppm))
    return np.clip(gray[..., None] * np.asarray(srgb, float)[::-1] * 255, 0, 255).astype(np.uint8)


def median_color(frames, points: np.ndarray, max_dist: float = 3.0, step: int = 5, q: float = 50) -> np.ndarray:
    """世界座標的幾個點，在看得到它們的照片裡取顏色，回傳 q 百分位（RGB 0–1，sRGB；亮度排序，取那個顏色）。
    不做遮擋檢查，靠百分位去掉被擋住的。布料常在陰影裡，取 70 比較接近底色（網頁會自己打光）。"""
    cols = []
    for seg, row, T in frames[::step]:
        K = seg.color.matrix()
        u, v, z = _project(K, T, points)
        ok = (z > 0.3) & (z < max_dist) & (u > 2) & (u < seg.color.width - 2) & (v > 2) & (v < seg.color.height - 2)
        if not ok.any():
            continue
        img = seg.reader.color(row.idx)  # 不去畸變：只取顏色，偏幾個像素沒關係
        cols += [img[int(vv), int(uu)] for uu, vv in zip(u[ok], v[ok])]
    if not cols:
        return np.array([0.7, 0.7, 0.7])
    cols = np.array(cols, float)
    lum = cols @ [0.114, 0.587, 0.299]  # BGR
    order = np.argsort(lum)
    k = order[min(int(len(order) * q / 100), len(order) - 1)]
    near = order[max(0, int(len(order) * q / 100) - len(order) // 20): int(len(order) * q / 100) + len(order) // 20 + 1]  # 那個亮度附近 ±5% 取平均，少一點雜訊
    return cols[near].mean(0)[::-1] / 255 if len(near) else cols[k][::-1] / 255


def srgb_to_linear(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
