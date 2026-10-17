import numpy as np
import pytest

from scan.calib import Calib, CameraCalib, Distortion, Extrinsic, Intrinsics


def test_scaled_half_resolution():
    i = Intrinsics(1280, 720, 690.0, 690.0, 640.5, 360.5).scaled(640, 360)
    assert (i.width, i.height) == (640, 360)
    assert i.fx == pytest.approx(345.0)
    assert i.cx == pytest.approx((640.5 + 0.5) * 0.5 - 0.5)
    assert i.cy == pytest.approx((360.5 + 0.5) * 0.5 - 0.5)


def test_matrix():
    m = Intrinsics(64, 48, 50.0, 51.0, 31.5, 23.5).matrix()
    np.testing.assert_allclose(m, [[50, 0, 31.5], [0, 51, 23.5], [0, 0, 1]])


def test_extrinsic_apply_rotates_then_translates():
    e = Extrinsic((0, -1, 0, 1, 0, 0, 0, 0, 1), (0.1, 0.0, 0.0))  # 繞 z 轉 90°
    np.testing.assert_allclose(e.apply(np.array([[1.0, 0.0, 0.0]])), [[0.1, 1.0, 0.0]])


def test_identity():
    np.testing.assert_allclose(Extrinsic.identity().R, np.eye(3))
    np.testing.assert_allclose(Extrinsic.identity().t, np.zeros(3))


def test_calib_roundtrip(tmp_path):
    calib = Calib(
        color=CameraCalib(
            Intrinsics(1280, 720, 690.0, 691.0, 640.0, 360.0),
            Distortion("brown_conrady", (0.1, -0.2, 0.001, 0.002, 0.03, 0.0, 0.0, 0.0)),
        ),
        depth=CameraCalib(Intrinsics(848, 480, 420.0, 420.0, 424.0, 240.0), Distortion()),
        depth_to_color=Extrinsic((1, 0, 0, 0, 1, 0, 0, 0, 1), (-0.015, 0.0, 0.0)),
        accel_to_color=Extrinsic.identity(),
    )
    calib.save(tmp_path / "calib.json")
    assert Calib.load(tmp_path / "calib.json") == calib


def test_distortion_zero_and_unknown_model():
    assert Distortion().is_zero()
    assert Distortion("brown_conrady", (0.0,) * 8).is_zero()
    assert not Distortion("brown_conrady", (0.1,) + (0.0,) * 7).is_zero()
    with pytest.raises(ValueError):
        Distortion("fisheye624", ())


def test_kannala_zero_coeffs_is_not_zero():
    # 等距投影的 KB 係數全 0 仍然不是針孔
    assert not Distortion("kannala_brandt4", (0.0,) * 4).is_zero()
