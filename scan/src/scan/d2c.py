"""彩色去畸變，以及把深度投影到（去畸變後的）彩色相機：軟體 D2C。"""

from __future__ import annotations

import cv2
import numpy as np

from scan.calib import CameraCalib, Distortion, Extrinsic, Intrinsics

# cv2.undistortPoints 預設只迭代 5 次，大畸變時殘差可到 0.3 px
_UNDISTORT_CRITERIA = (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 40, 1e-10)


def undistort_maps(intr: Intrinsics, dist: Distortion):
    """cv2.remap 用的 (map1, map2)；沒有畸變回 None。新相機矩陣沿用原本的 K。"""
    if dist.is_zero():
        return None
    K = intr.matrix()
    size = (intr.width, intr.height)
    if dist.model == "kannala_brandt4":
        D = np.array(dist.coeffs[:4], dtype=np.float64).reshape(4, 1)
        return cv2.fisheye.initUndistortRectifyMap(K, D, np.eye(3), K, size, cv2.CV_16SC2)
    D = np.array(dist.coeffs, dtype=np.float64)
    return cv2.initUndistortRectifyMap(K, D, None, K, size, cv2.CV_16SC2)


def undistort(img: np.ndarray, maps) -> np.ndarray:
    return img if maps is None else cv2.remap(img, maps[0], maps[1], cv2.INTER_LINEAR)


class DepthAligner:
    """depth（毫米、depth 相機座標）→ 去畸變 color 相機在 color_out 解析度的深度（毫米）。"""

    def __init__(self, depth: CameraCalib, depth_to_color: Extrinsic, color_out: Intrinsics):
        i = depth.intrinsics
        u, v = np.meshgrid(np.arange(i.width, dtype=np.float64), np.arange(i.height, dtype=np.float64))
        if depth.distortion.is_zero():
            xn, yn = (u - i.cx) / i.fx, (v - i.cy) / i.fy
        else:
            pts = np.stack([u.ravel(), v.ravel()], 1).reshape(-1, 1, 2)
            coeffs = np.array(depth.distortion.coeffs, dtype=np.float64)
            if depth.distortion.model == "kannala_brandt4":
                und = cv2.fisheye.undistortPoints(pts, i.matrix(), coeffs[:4].reshape(4, 1))
            else:
                und = cv2.undistortPoints(pts, i.matrix(), coeffs, None, None, None, _UNDISTORT_CRITERIA)
            xn = und[:, 0, 0].reshape(i.height, i.width)
            yn = und[:, 0, 1].reshape(i.height, i.width)
        self._rays = np.stack([xn.ravel(), yn.ravel(), np.ones(xn.size)], 0)  # 3×N
        self._shape = (i.height, i.width)
        self._R = depth_to_color.R
        self._t = depth_to_color.t
        self.out = color_out

    def __call__(self, depth_mm: np.ndarray) -> np.ndarray:
        if depth_mm.shape != self._shape:
            raise ValueError(f"depth 形狀 {depth_mm.shape} 跟校正的 {self._shape} 不一致")
        if depth_mm.dtype != np.uint16:
            raise ValueError(f"depth 必須是 uint16 毫米，拿到 {depth_mm.dtype}")
        o = self.out
        out = np.zeros(o.height * o.width, np.uint16)
        flat = depth_mm.ravel()
        valid = np.flatnonzero(flat)
        if valid.size == 0:
            return out.reshape(o.height, o.width)
        z = flat[valid].astype(np.float64) / 1000.0
        pc = self._R @ (self._rays[:, valid] * z) + self._t[:, None]
        zc = pc[2]
        front = zc > 0.01
        u = np.round(o.fx * pc[0, front] / zc[front] + o.cx).astype(np.int64)
        v = np.round(o.fy * pc[1, front] / zc[front] + o.cy).astype(np.int64)
        zmm = np.round(zc[front] * 1000.0)
        inside = (u >= 0) & (u < o.width) & (v >= 0) & (v < o.height) & (zmm >= 1) & (zmm <= 65535)
        lin = v[inside] * o.width + u[inside]
        zz = zmm[inside].astype(np.uint16)
        order = np.lexsort((zz, lin))  # 先依像素、再依深度
        lin, zz = lin[order], zz[order]
        first = np.ones(lin.size, bool)
        first[1:] = lin[1:] != lin[:-1]
        out[lin[first]] = zz[first]  # 每個像素留最近的
        return out.reshape(o.height, o.width)
