"""家具偵測：某高度帶的水平面分塊，量每塊的位置、大小、朝向（房間座標的最小外接矩形）。"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from scan.game.layout import to_room, to_world

PX = 0.02


@dataclass
class Blob:
    center: np.ndarray  # 世界 XZ
    size: tuple[float, float]  # (長, 寬)，公尺
    yaw_deg: float  # 長邊方向，世界座標（繞 Y，從 +X 往 +Z 量）
    height: float  # 離地（中位數）
    area: float  # 實際覆蓋面積
    pts: np.ndarray  # 這塊的點（世界）

    @property
    def fill(self) -> float:
        return self.area / max(self.size[0] * self.size[1], 1e-9)


def blobs(pts, nrm, floor_y: float, yaw_deg: float, lo: float, hi: float, min_area: float = 0.05, close_px: int = 5) -> list[Blob]:
    """離地 lo–hi 的朝上面，在房間座標的平面圖上分塊。"""
    h = pts[:, 1] - floor_y
    sel = (nrm[:, 1] > 0.9) & (h > lo) & (h < hi)
    P = pts[sel]
    uv = to_room(P[:, [0, 2]], yaw_deg)
    if not len(uv):
        return []
    o = uv.min(0) - 0.1
    ij = ((uv - o) / PX).astype(int)
    W, H = ij.max(0) + 3
    img = np.zeros((H, W), np.uint8)
    img[ij[:, 1], ij[:, 0]] = 255
    img = cv2.morphologyEx(img, cv2.MORPH_CLOSE, np.ones((close_px, close_px), np.uint8))
    k, lab = cv2.connectedComponents(img)
    out = []
    for i in range(1, k):
        ys, xs = np.nonzero(lab == i)
        area = len(xs) * PX * PX
        if area < min_area:
            continue
        (cx, cy), (w, d), ang = cv2.minAreaRect(np.c_[xs, ys].astype(np.float32))
        if w < d:
            w, d, ang = d, w, ang + 90
        mine = lab[ij[:, 1], ij[:, 0]] == i
        center = to_world(np.array([cx, cy]) * PX + o, yaw_deg)
        out.append(Blob(center, (w * PX, d * PX), (ang + yaw_deg) % 180, float(np.median(h[sel][mine])), area, P[mine]))
    return out
