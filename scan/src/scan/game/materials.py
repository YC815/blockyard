"""從原始照片做材質：水平面（地板、桌面）正射截圖做成可平鋪貼圖；布料、皮革、牆取多張照片的中位顏色。
frames：[(SegmentReader 的段, frames.csv 列, 相機（光學）→ 世界（scene.glb 座標）4×4)]。"""

from __future__ import annotations

import cv2
import numpy as np

from scan.d2c import undistort


def _project(K, T_wc, P):
    T_cw = np.linalg.inv(T_wc)
    pc = P @ T_cw[:3, :3].T + T_cw[:3, 3]
    z = pc[..., 2]
    u = K[0, 0] * pc[..., 0] / np.maximum(z, 1e-6) + K[0, 2]
    v = K[1, 1] * pc[..., 1] / np.maximum(z, 1e-6) + K[1, 2]
    return u, v, z


def horizontal_patch(frames, center_xz, y: float, size: float, yaw_deg: float, px: int = 512, max_dist: float = 2.6, top: int = 40):
    """y 高度的水平面上，以 center_xz 為中心、邊長 size 公尺、跟房間主方向對齊的正方形，正射截成 px×px 的照片（BGR）。
    挑：整塊都在畫面內、距離 max_dist 內、越接近正上方往下看越好、越清楚越好。回傳 (影像, 分數)；找不到回 (None, 0)。"""
    c, s = np.cos(np.radians(yaw_deg)), np.sin(np.radians(yaw_deg))
    g = (np.arange(px) + 0.5) / px * size - size / 2
    gu, gv = np.meshgrid(g, g)
    X = center_xz[0] + c * gu - s * gv
    Z = center_xz[1] + s * gu + c * gv
    P = np.stack([X, np.full_like(X, y), Z], -1)
    corners = P[[0, 0, -1, -1], [0, -1, 0, -1]]
    cands = []
    for i, (seg, row, T) in enumerate(frames):
        K = seg.color.matrix()
        u, v, z = _project(K, T, corners)
        W, H = seg.color.width, seg.color.height
        if (z <= 0.3).any() or (z > max_dist).any() or (u < 5).any() or (u > W - 5).any() or (v < 5).any() or (v > H - 5).any():
            continue
        look = T[:3, :3] @ np.array([0, 0, 1.0])
        cands.append((-look[1], i))  # 往下看的程度（1＝正下方）
    if not cands:
        return None, 0.0
    best, best_score = None, 0.0
    check = P[[0, 0, 0, px // 2, px // 2, px // 2, -1, -1, -1], [0, px // 2, -1, 0, px // 2, -1, 0, px // 2, -1]]  # 九個點
    for down, i in sorted(cands, reverse=True)[:top]:
        seg, row, T = frames[i]
        # 遮擋檢查：九個點在深度圖上量到的距離要跟平面的距離一致，前面沒有東西擋著
        Ks = seg.small.matrix()
        u, v, z = _project(Ks, T, check)
        depth = seg.aligner(seg.reader.depth(row.idx)) / 1000.0
        dh, dw = depth.shape
        ui, vi = np.clip(u.astype(int), 0, dw - 1), np.clip(v.astype(int), 0, dh - 1)
        d = depth[vi, ui]
        if not np.all((d > 0) & (np.abs(d - z) < 0.05 + 0.02 * z)):
            continue
        img = undistort(seg.reader.color(row.idx), seg.maps)
        sharp = cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
        score = down * np.sqrt(sharp)
        if score > best_score:
            u, v, _ = _project(seg.color.matrix(), T, P)
            best = cv2.remap(img, u.astype(np.float32), v.astype(np.float32), cv2.INTER_LINEAR)
            best_score = score
    return best, best_score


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


def median_color(frames, points: np.ndarray, max_dist: float = 3.0, step: int = 5) -> np.ndarray:
    """世界座標的幾個點，在看得到它們的照片裡取顏色，回傳中位數（RGB 0–1，sRGB）。不做遮擋檢查，靠中位數去掉被擋住的。"""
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
    return np.median(np.array(cols, float), 0)[::-1] / 255


def srgb_to_linear(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
