"""軌跡誤差（ATE RMSE）：估計軌跡與 ground truth 依時間配對、剛體對齊後算位置誤差。用來驗證整條管線。"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from scan.tum import associate


def read_trajectory(path: Path) -> list[tuple[float, np.ndarray]]:
    out = []
    for n, line in enumerate(Path(path).read_text().splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            vals = [float(x) for x in line.split()]
        except ValueError:
            raise ValueError(f"{path} 第 {n} 行不是數字：{line[:60]}") from None
        if len(vals) >= 8:
            out.append((vals[0], np.array(vals[1:4])))
    return out


def align_rigid(src: np.ndarray, dst: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Kabsch：找 R、t 使 dst ≈ src @ R.T + t。"""
    cs, cd = src.mean(0), dst.mean(0)
    u, _, vt = np.linalg.svd((src - cs).T @ (dst - cd))
    d = np.sign(np.linalg.det(vt.T @ u.T))
    r = vt.T @ np.diag([1.0, 1.0, d]) @ u.T
    return r, cd - cs @ r.T


def ate_rmse(estimate, groundtruth, max_dt: float = 0.02) -> tuple[float, int]:
    pairs = associate([(t, i) for i, (t, _) in enumerate(estimate)], [(t, i) for i, (t, _) in enumerate(groundtruth)], max_dt)
    if len(pairs) < 3:
        raise ValueError(f"時間能配對的點只有 {len(pairs)} 個，無法比較")
    src = np.array([estimate[i][1] for _, i, _, _ in pairs])
    dst = np.array([groundtruth[j][1] for _, _, _, j in pairs])
    r, t = align_rigid(src, dst)
    err = np.linalg.norm(src @ r.T + t - dst, axis=1)
    return float(np.sqrt((err**2).mean())), len(pairs)
