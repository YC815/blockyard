import numpy as np
import pytest

from scan.calib import CameraCalib, Distortion, Extrinsic, Intrinsics
from scan.d2c import DepthAligner, undistort, undistort_maps


def _cam(w=64, h=48, f=50.0) -> CameraCalib:
    return CameraCalib(Intrinsics(w, h, f, f, (w - 1) / 2, (h - 1) / 2), Distortion())


def test_identity_alignment_preserves_depth():
    cam = _cam()
    depth = np.full((48, 64), 2000, np.uint16)
    depth[10, 20] = 0
    out = DepthAligner(cam, Extrinsic.identity(), cam.intrinsics)(depth)
    np.testing.assert_array_equal(out, depth)


def test_translation_shifts_pixel():
    cam = _cam()
    depth = np.zeros((48, 64), np.uint16)
    depth[24, 32] = 2000
    # depth 座標的點平移 +8 cm 到 color 座標：x = (32 − 31.5) / 50 × 2 = 0.02 → 0.10，u = 50 × 0.10 / 2 + 31.5 = 34
    ext = Extrinsic((1, 0, 0, 0, 1, 0, 0, 0, 1), (0.08, 0.0, 0.0))
    out = DepthAligner(cam, ext, cam.intrinsics)(depth)
    assert out[24, 34] == 2000
    assert np.count_nonzero(out) == 1


def test_nearest_depth_wins_when_downscaling():
    cam = _cam()
    depth = np.full((48, 64), 3000, np.uint16)
    depth[24, 32] = 1000
    out = DepthAligner(cam, Extrinsic.identity(), cam.intrinsics.scaled(8, 6))(depth)
    assert out.shape == (6, 8)
    assert (out == 1000).sum() == 1
    assert (out == 3000).sum() == 8 * 6 - 1


def test_points_behind_or_outside_are_dropped():
    cam = _cam()
    depth = np.full((48, 64), 2000, np.uint16)
    ext = Extrinsic((1, 0, 0, 0, 1, 0, 0, 0, 1), (0.0, 0.0, -3.0))  # 整面牆跑到相機後面
    out = DepthAligner(cam, ext, cam.intrinsics)(depth)
    assert np.count_nonzero(out) == 0


def test_wrong_input_shape_raises():
    cam = _cam()
    with pytest.raises(ValueError):
        DepthAligner(cam, Extrinsic.identity(), cam.intrinsics)(np.zeros((10, 10), np.uint16))


def test_undistort_maps():
    intr = Intrinsics(64, 48, 50.0, 50.0, 31.5, 23.5)
    assert undistort_maps(intr, Distortion()) is None
    img = np.zeros((48, 64, 3), np.uint8)
    assert undistort(img, None) is img
    maps = undistort_maps(intr, Distortion("brown_conrady", (0.1, 0, 0, 0, 0, 0, 0, 0)))
    assert undistort(img, maps).shape == img.shape
    fisheye = undistort_maps(intr, Distortion("kannala_brandt4", (0.01, 0.0, 0.0, 0.0)))
    assert undistort(img, fisheye).shape == img.shape
