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


def test_non_uint16_depth_raises():
    cam = _cam()
    with pytest.raises(ValueError, match="uint16"):
        DepthAligner(cam, Extrinsic.identity(), cam.intrinsics)(np.zeros((48, 64), np.float32))


def test_kannala_zero_coeffs_is_equidistant_not_pinhole():
    intr = Intrinsics(64, 48, 50.0, 50.0, 31.5, 23.5)
    zero_kb = Distortion("kannala_brandt4", (0.0, 0.0, 0.0, 0.0))
    assert undistort_maps(intr, zero_kb) is not None
    depth = np.zeros((48, 64), np.uint16)
    depth[8, 44] = 2000
    out = DepthAligner(CameraCalib(intr, zero_kb), Extrinsic.identity(), intr)(depth)
    # 等距投影：r_d = θ = atan(r_u)，故 r_u = tan(r_d)；像素 (44, 8) 應被推到 (45, 7)，針孔則不動
    x, y = (44 - 31.5) / 50, (8 - 23.5) / 50
    s = np.tan(np.hypot(x, y)) / np.hypot(x, y)
    assert np.argwhere(out).tolist() == [[round(50 * y * s + 23.5), round(50 * x * s + 31.5)]]


def test_depth_undistortion_is_subpixel_at_wide_angle():
    # cv2.undistortPoints 預設只迭代 5 次，廣角角落的殘差約 0.3 px；正向再畸變回去應在 0.15 px 內
    k1 = 0.2
    cam = CameraCalib(Intrinsics(64, 48, 25.0, 25.0, 31.5, 23.5), Distortion("brown_conrady", (k1,) + (0.0,) * 7))
    out_intr = cam.intrinsics.scaled(1024, 768)
    for u, v in [(0, 0), (63, 0), (0, 47), (63, 47)]:
        depth = np.zeros((48, 64), np.uint16)
        depth[v, u] = 2000
        vo, uo = np.argwhere(DepthAligner(cam, Extrinsic.identity(), out_intr)(depth))[0]
        x, y = (uo - out_intr.cx) / out_intr.fx, (vo - out_intr.cy) / out_intr.fy
        s = 1 + k1 * (x * x + y * y)  # brown_conrady 正向模型（只有 k1）
        dx = cam.intrinsics.fx * x * s + cam.intrinsics.cx - u
        dy = cam.intrinsics.fy * y * s + cam.intrinsics.cy - v
        assert np.hypot(dx, dy) < 0.15
