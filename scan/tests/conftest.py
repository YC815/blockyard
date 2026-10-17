"""共用 fixture：迷你 TUM 序列、迷你校正資料。"""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from scan.calib import Calib, CameraCalib, Distortion, Extrinsic, Intrinsics


@pytest.fixture
def small_calib() -> Calib:
    cam = CameraCalib(Intrinsics(64, 48, 50.0, 50.0, 31.5, 23.5), Distortion())
    return Calib(cam, cam, Extrinsic.identity(), Extrinsic.identity(), Extrinsic.identity())


@pytest.fixture
def tiny_tum(tmp_path):
    """3 幀 64x48 的 TUM 格式序列：深度全是 2 m（PNG 值 10000），加速度計 10 筆（每 10 ms）。"""
    root = tmp_path / "tum"
    (root / "rgb").mkdir(parents=True)
    (root / "depth").mkdir()
    rgb_lines, depth_lines = ["# rgb"], ["# depth"]
    for k in range(3):
        t = 100.0 + k * 0.033
        cv2.imwrite(str(root / "rgb" / f"{t:.6f}.png"), np.full((48, 64, 3), 40 * k, np.uint8))
        td = t + 0.004
        cv2.imwrite(str(root / "depth" / f"{td:.6f}.png"), np.full((48, 64), 10000, np.uint16))
        rgb_lines.append(f"{t:.6f} rgb/{t:.6f}.png")
        depth_lines.append(f"{td:.6f} depth/{td:.6f}.png")
    (root / "rgb.txt").write_text("\n".join(rgb_lines) + "\n")
    (root / "depth.txt").write_text("\n".join(depth_lines) + "\n")
    accel = "".join(f"{100.0 + k * 0.01:.6f} 0.1 -9.8 0.2\n" for k in range(10))
    (root / "accelerometer.txt").write_text("# accel\n" + accel)
    return root
