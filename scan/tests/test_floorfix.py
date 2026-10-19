import numpy as np
import pytest

from scan.floorfix import apply, correction, floor_height, write

K = np.array([[300.0, 0, 320], [0, 300.0, 180], [0, 0, 1]])


def _looking_down(cam_z: float) -> np.ndarray:
    """相機（光學 z 朝前）在 (0, 0, cam_z) 正朝下看：光學 z → 地圖 −z。"""
    T = np.eye(4)
    T[:3, :3] = [[1, 0, 0], [0, -1, 0], [0, 0, -1]]
    T[2, 3] = cam_z
    return T


def test_floor_height_picks_floor_not_table_top():
    cam_z, floor_z = 0.3, -1.1
    depth = np.full((360, 640), cam_z - floor_z)  # 地板
    depth[:, :400] = cam_z - (floor_z + 0.75)  # 左邊大半是桌面（離地 0.75 m）：比地板多，但比較高
    assert floor_height(K, depth, _looking_down(cam_z)) == pytest.approx(floor_z, abs=0.02)


def test_floor_height_nan_when_floor_not_visible():
    depth = np.full((360, 640), 0.5)  # 只看到很近的東西（牆、桌面）
    assert np.isnan(floor_height(K, depth, _looking_down(0.3)))


def test_correction_pulls_drift_back_and_ignores_outliers():
    n = 200
    floor = np.full(n, -1.1)
    floor[100:] += np.linspace(0, 0.5, 100)  # 後半慢慢飄高 0.5 m
    floor[[40, 140]] = -0.3  # 偶爾把桌面當地板
    floor[[60, 61, 62]] = np.nan  # 沒看到地板
    dz = correction(floor)
    assert np.abs(dz[:90]).max() < 0.01
    assert dz[-1] == pytest.approx(-0.5, abs=0.03)
    assert abs(dz[40]) < 0.01 and np.all(np.isfinite(dz))


def test_correction_needs_enough_samples():
    assert np.all(correction(np.full(10, np.nan)) == 0)


def test_apply_interpolates_by_stamp(tmp_path):
    write(tmp_path / "f.json", np.array([0.0, 10.0]), np.array([0.0, -0.4]))
    poses = [(5.0, np.eye(4)), (20.0, np.eye(4))]
    out = apply(tmp_path / "f.json", poses)
    assert out[0][1][2, 3] == pytest.approx(-0.2) and out[1][1][2, 3] == pytest.approx(-0.4)
    assert poses[0][1][2, 3] == 0  # 不改原本的
    assert apply(tmp_path / "none.json", poses) is poses
