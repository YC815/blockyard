from types import SimpleNamespace

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from scan.calib import Extrinsic
from scan.imu import gravity_errors, gravity_rotation, gyro_rotation, map_up, optical_to_base, ups_optical


def _seg(accel_fn, seconds=10.0, ext=None):
    """加速度每 5 ms 一筆，accel_fn(t 秒) → 光學座標（或加速度計座標）的 xyz；時間戳記從 0 秒起。"""
    t = np.arange(0, seconds, 0.005)
    xyz = np.array([accel_fn(x) for x in t], float)
    acc = np.column_stack([t * 1e6, t * 1e6, xyz])
    return SimpleNamespace(path="seg", imu=lambda kind: acc, calib=SimpleNamespace(accel_to_color=ext, gyro_to_color=ext))


LEVEL = [0, -9.8, 0]  # 光學座標 y 朝下：相機水平時加速度計量到 −y 方向


def test_level_camera_up_is_base_z():
    up = optical_to_base(ups_optical(_seg(lambda t: LEVEL), [5.0]))[0]
    assert up == pytest.approx([0, 0, 1], abs=1e-9)


def test_accel_to_color_rotation_is_applied():
    # 加速度計繞相機 z 軸轉 90°：它的 x 軸是彩色相機的 y 軸
    ext = Extrinsic((0, -1, 0, 1, 0, 0, 0, 0, 1), (0, 0, 0))
    up = ups_optical(_seg(lambda t: [-9.8, 0, 0], ext=ext), [5.0])[0]
    assert up == pytest.approx([0, -1, 0], abs=1e-9)


def test_stamp_without_imu_is_nan():
    assert np.isnan(ups_optical(_seg(lambda t: LEVEL, seconds=2), [50.0])[0]).all()


def test_map_up_from_tilted_trajectory():
    # 相機往下看 30°；位姿（base→地圖）記錄的正是這個傾斜，所以地圖的上方是 z
    a = np.radians(30)
    seg = _seg(lambda t: [0, -9.8 * np.cos(a), -9.8 * np.sin(a)])
    R = Rotation.from_euler("y", 30, degrees=True).as_matrix()  # base 繞 y 軸低頭 30°
    up = map_up(seg, [2.0, 5.0, 8.0], [R, R, R])
    assert up == pytest.approx([0, 0, 1], abs=1e-6)


def test_gravity_errors_flag_the_bent_part():
    seg = _seg(lambda t: LEVEL)
    bent = Rotation.from_euler("x", 20, degrees=True).as_matrix()
    rots = [np.eye(3)] * 6 + [bent] * 3  # 光學→地圖：後 3 個位姿多轉了 20°
    err = gravity_errors(seg, np.linspace(1, 9, 9), rots)
    assert err[:6] == pytest.approx(0, abs=1e-6)
    assert err[6:] == pytest.approx(20, abs=1e-6)


@pytest.mark.parametrize("up", [[0, 0, 1], [-0.44, 0, 0.9], [0.1, 0.3, 0.95], [0.99, 0, 0.1], [1, 0, 0]])
def test_gravity_rotation_third_row_is_up(up):
    R = gravity_rotation(np.array(up))
    assert R @ R.T == pytest.approx(np.eye(3), abs=1e-9)
    assert np.linalg.det(R) == pytest.approx(1)
    assert R[2] == pytest.approx(np.array(up) / np.linalg.norm(up))


def test_gyro_rotation_integrates_in_base_frame():
    # 光學 z（鏡頭前方）每秒轉 1 弧度 = base 的 x 軸；0.5 秒轉 0.5 弧度
    seg = _seg(lambda t: [0, 0, 1.0])
    R = gyro_rotation(seg, 2.0, 2.5, seg.imu("gyro"))
    assert Rotation.from_matrix(R).as_rotvec() == pytest.approx([0.5, 0, 0], abs=1e-3)
    assert gyro_rotation(seg, 20.0, 21.0) is None  # 沒有資料
