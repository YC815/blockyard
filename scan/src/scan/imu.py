"""用錄影的加速度計（靜止時量到朝上的反作用力）處理「上」：地板校正、軌跡有沒有轉歪、RTAB-Map 的重力連線。

座標：加速度計先用 calib.json 的 accel_to_color 轉到彩色相機光學座標（x 右、y 下、z 前）；
RTAB-Map 的 base_link 是 x 前、y 左、z 上。
"""

from __future__ import annotations

import numpy as np

from scan.rawfmt import SegmentReader

MIN_SAMPLES = 10


def optical_to_base(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, float)
    return np.stack([v[..., 2], -v[..., 0], -v[..., 1]], -1)


def ups_optical(seg: SegmentReader, stamps_s, window_s: float = 1.0) -> np.ndarray:
    """每個時間點前後 window_s 秒的平均加速度方向（光學座標的「上」）。N×3，樣本不夠的列是 NaN。
    stamps_s 和 frames.csv 同一個時鐘（有全域時間戳就用全域）。走路時的加速度會讓單點偏幾度，所以取 1 秒平均。"""
    acc = seg.imu("accel")
    out = np.full((len(stamps_s), 3), np.nan)
    if not len(acc):
        return out
    t = acc[:, 1] if acc[0, 1] > 0 else acc[:, 0]
    order = np.argsort(t, kind="stable")
    t, acc = t[order], acc[order]
    ext = seg.calib.accel_to_color
    R = ext.R if ext is not None else np.eye(3)
    for i, st in enumerate(stamps_s):
        lo, hi = np.searchsorted(t, [st * 1e6 - window_s * 5e5, st * 1e6 + window_s * 5e5])
        if hi - lo >= MIN_SAMPLES:
            a = acc[lo:hi, 2:5].mean(0)
            out[i] = R @ (a / np.linalg.norm(a))
    return out


def _median_dir(U: np.ndarray) -> np.ndarray:
    ok = ~np.isnan(U[:, 0])
    if not ok.any():
        raise ValueError("位姿的時間和 IMU 對不上（沒有任何位姿附近有加速度資料）")
    ref = np.median(U[ok], 0)
    return ref / np.linalg.norm(ref)


def map_up(seg: SegmentReader, stamps_s, base_rotations) -> np.ndarray:
    """地圖座標的上方：每個位姿當下 IMU 量到的上方（base_link）轉到地圖座標，取中位數。
    base_rotations：base_link → 地圖的 3×3（rtabmap-export --poses 的旋轉）。"""
    U = optical_to_base(ups_optical(seg, stamps_s))
    return _median_dir(np.einsum("nij,nj->ni", np.asarray(base_rotations, float).reshape(-1, 3, 3), U))


def ups_optical_any(segs, stamps_s) -> np.ndarray:
    """多段錄影（合併過的地圖）：每個時間點用對得上的那一段的 IMU。"""
    out = np.full((len(stamps_s), 3), np.nan)
    for seg in segs if isinstance(segs, (list, tuple)) else [segs]:
        u = ups_optical(seg, stamps_s)
        fill = np.isnan(out[:, 0]) & ~np.isnan(u[:, 0])
        out[fill] = u[fill]
    return out


def gravity_errors(segs, stamps_s, camera_rotations) -> np.ndarray:
    """每個位姿：IMU 量到的上方轉到地圖座標後，和全部的中位方向差幾度。軌跡沒轉歪時每一幀都很接近。
    segs：一段或多段錄影；camera_rotations：相機（光學座標）→ 地圖的 3×3。對不上 IMU 的位姿回 0。"""
    U = np.einsum("nij,nj->ni", np.asarray(camera_rotations, float).reshape(-1, 3, 3), ups_optical_any(segs, stamps_s))
    ref = _median_dir(U)
    err = np.degrees(np.arccos(np.clip(U @ ref, -1, 1)))
    return np.nan_to_num(err, nan=0.0)


def gravity_rotation(up_base: np.ndarray) -> np.ndarray:
    """RTAB-Map 重力連線的姿態：base_link 在「z 朝上」世界裡的旋轉 R_wb（偏航任意，取 base 的 x 投影到水平面）。
    R_wb 的第三列就是世界的 z 軸在 base 座標下的方向，也就是 IMU 量到的上方。"""
    z = np.asarray(up_base, float) / np.linalg.norm(up_base)
    x = np.array([1.0, 0, 0]) - z[0] * z
    if np.linalg.norm(x) < 1e-6:  # 鏡頭正對天花板或地板：改用 y 投影
        x = np.array([0, 1.0, 0]) - z[1] * z
        x = np.cross(x / np.linalg.norm(x), z)
    x /= np.linalg.norm(x)
    return np.vstack([x, np.cross(z, x), z])


def gyro_rotation(seg: SegmentReader, t0_s: float, t1_s: float, gyro: np.ndarray | None = None) -> np.ndarray | None:
    """t0_s → t1_s 之間陀螺儀積分出的轉動（base_link）：R 使「t1 的姿態 = t0 的姿態 @ R」。這段沒有陀螺儀資料回 None。
    gyro：seg.imu("gyro") 先讀好傳進來，避免每次重讀 CSV。"""
    from scipy.spatial.transform import Rotation

    g = seg.imu("gyro") if gyro is None else gyro
    if not len(g):
        return None
    t = (g[:, 1] if g[0, 1] > 0 else g[:, 0]) / 1e6
    lo, hi = np.searchsorted(t, [t0_s, t1_s])
    if hi - lo < 2:
        return None
    ext = seg.calib.gyro_to_color
    R_gc = ext.R if ext is not None else np.eye(3)
    edges = np.clip(np.concatenate([[t0_s], (t[lo:hi - 1] + t[lo + 1:hi]) / 2, [t1_s]]), t0_s, t1_s)
    w = optical_to_base(g[lo:hi, 2:5] @ R_gc.T)  # 光學座標 → base_link
    R = np.eye(3)
    for rv in w * np.diff(edges)[:, None]:
        R = R @ Rotation.from_rotvec(rv).as_matrix()
    return R
