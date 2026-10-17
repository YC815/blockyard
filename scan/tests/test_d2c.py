import cv2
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


def test_rotation_follows_p_dst_equals_R_p_src():
    cam = _cam()
    th = np.radians(10)
    R = np.array([[np.cos(th), 0, np.sin(th)], [0, 1, 0], [-np.sin(th), 0, np.cos(th)]])
    depth = np.zeros((48, 64), np.uint16)
    depth[24, 32] = 2000
    p = R @ np.array([(32 - 31.5) / 50 * 2, (24 - 23.5) / 50 * 2, 2.0])
    u, v = round(50 * p[0] / p[2] + 31.5), round(50 * p[1] / p[2] + 23.5)
    out = DepthAligner(cam, Extrinsic(tuple(R.ravel()), (0.0, 0.0, 0.0)), cam.intrinsics)(depth)
    assert out[v, u] == round(p[2] * 1000)
    assert np.count_nonzero(out) == 1


@pytest.mark.parametrize("tx, ty", [(0.7, 0.0), (-0.7, 0.0), (0.0, 0.7), (0.0, -0.7)])
def test_points_outside_frame_are_dropped_not_wrapped(tx, ty):
    cam = _cam()
    depth = np.zeros((48, 64), np.uint16)
    depth[24, 32] = 1000  # 平移後 u 落在 67 或 −3，或 v 落在 59 或 −11，都在畫面外
    out = DepthAligner(cam, Extrinsic((1, 0, 0, 0, 1, 0, 0, 0, 1), (tx, ty, 0.0)), cam.intrinsics)(depth)
    assert np.count_nonzero(out) == 0


def test_nearest_wins_regardless_of_raster_order():
    cam = _cam()
    depth = np.full((48, 64), 3000, np.uint16)
    depth[31, 39] = 1000  # 同一個 8x8 區塊裡「最後」一個樣本
    out = DepthAligner(cam, Extrinsic.identity(), cam.intrinsics.scaled(8, 6))(depth)
    assert (out == 1000).sum() == 1


@pytest.mark.parametrize(
    "dist",
    [
        Distortion("brown_conrady", (-0.2, 0.1, 0.001, -0.001, 0, 0, 0, 0)),
        Distortion("kannala_brandt4", (0.1, -0.05, 0.02, -0.005)),
    ],
)
def test_color_undistort_and_depth_align_agree(dist):
    intr = Intrinsics(64, 48, 50.0, 50.0, 31.5, 23.5)
    maps = undistort_maps(intr, dist)
    src = np.stack(cv2.convertMaps(maps[0], maps[1], cv2.CV_32FC1), -1)  # 每個去畸變像素取樣的原圖位置
    for v, u in [(6, 10), (40, 56), (24, 58), (4, 32)]:
        depth = np.zeros((48, 64), np.uint16)
        depth[v, u] = 2000
        out = DepthAligner(CameraCalib(intr, dist), Extrinsic.identity(), intr)(depth)
        vo, uo = np.argwhere(out)[0]
        assert np.hypot(*(src[vo, uo] - (u, v))) < 1.0
        img = np.zeros((48, 64), np.float32)
        img[v, u] = 1.0
        ys, xs = np.nonzero(undistort(img, maps) > 0.05)
        assert abs(xs.mean() - uo) < 1.0 and abs(ys.mean() - vo) < 1.0
