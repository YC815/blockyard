import numpy as np
import pytest

from scan.meshops import (
    ROS_TO_GLTF,
    estimate_up,
    keep_large_components,
    level_matrix,
    merge_positions,
    rotation_between,
    simplify,
    submesh,
    tile_groups,
    transform_points,
)


def _quad(x0, z0, size, y=0.0):
    """Y 上座標的水平正方形（法向量朝 +Y）。"""
    v = np.array([[x0, y, z0], [x0, y, z0 + size], [x0 + size, y, z0 + size], [x0 + size, y, z0]], float)
    f = np.array([[0, 1, 2], [0, 2, 3]])
    return v, f


def test_ros_to_gltf():
    np.testing.assert_allclose(transform_points(np.array([[1.0, 2.0, 3.0]]), ROS_TO_GLTF), [[1.0, 3.0, -2.0]])


def test_rotation_between():
    r = rotation_between(np.array([0, 0, 1.0]), np.array([0, 1.0, 0]))
    np.testing.assert_allclose(r @ [0, 0, 1.0], [0, 1.0, 0], atol=1e-12)
    flip = rotation_between(np.array([0, 1.0, 0]), np.array([0, -1.0, 0]))
    np.testing.assert_allclose(flip @ [0, 1.0, 0], [0, -1.0, 0], atol=1e-12)
    np.testing.assert_allclose(rotation_between(np.array([0, 1.0, 0]), np.array([0, 1.0, 0])), np.eye(3))


def test_estimate_up_and_level_tilted_floor():
    v, f = _quad(0, 0, 4)
    tilt = np.eye(4)
    tilt[:3, :3] = rotation_between(np.array([0, 1.0, 0]), np.array([np.sin(np.radians(3)), np.cos(np.radians(3)), 0]))
    v = transform_points(v, tilt)
    up = estimate_up(v, f)
    assert np.degrees(np.arccos(up @ [0, 1.0, 0])) == pytest.approx(3.0, abs=1e-6)
    leveled = transform_points(v, level_matrix(up))
    assert np.ptp(leveled[:, 1]) < 1e-9


def test_level_matrix_ignores_tiny_tilt():
    up = np.array([np.sin(np.radians(0.2)), np.cos(np.radians(0.2)), 0.0])
    np.testing.assert_allclose(level_matrix(up), np.eye(4))


def test_ceiling_counts_as_up():
    v, f = _quad(0, 0, 4, y=2.5)
    up = estimate_up(v, f[:, ::-1])  # 天花板法向量朝下
    np.testing.assert_allclose(up, [0, 1.0, 0], atol=1e-9)


def test_merge_and_components():
    big_v, big_f = _quad(0, 0, 2)
    tiny_v, tiny_f = _quad(5, 5, 0.05)
    v = np.vstack([big_v, big_v[[0, 2]], tiny_v])  # 重複的頂點要被合併
    f = np.vstack([big_f, [[4, 1, 5]], tiny_f + 6])
    mv, mf = merge_positions(v, f)
    assert len(mv) == 8
    keep = keep_large_components(mv, mf, min_area=0.25)
    assert keep.tolist() == [True, True, True, False, False]


def test_tile_groups_and_submesh():
    v1, f1 = _quad(0, 0, 2)
    v2, f2 = _quad(12, -3, 2)
    v = np.vstack([v1, v2])
    f = np.vstack([f1, f2 + 4])
    uv = np.arange(16, dtype=float).reshape(8, 2)
    groups = tile_groups(v, f, 10.0)
    assert sorted(groups) == [(0, 0), (1, -1)]
    sv, sf, suv, none = submesh(v, f, groups[(1, -1)], uv, None)
    assert len(sv) == 4 and sf.max() == 3 and none is None
    np.testing.assert_allclose(suv, uv[4:])


def test_simplify_reaches_target():
    xs = np.linspace(0, 10, 41)
    X, Z = np.meshgrid(xs, xs)
    v = np.stack([X.ravel(), np.sin(X.ravel()) * 0.1, Z.ravel()], 1)
    f = []
    for j in range(40):
        for i in range(40):
            a = j * 41 + i
            f += [[a, a + 41, a + 42], [a, a + 42, a + 1]]
    f = np.array(f)
    sv, sf = simplify(v, f, 300)
    assert len(sf) <= 330
    same_v, same_f = simplify(v, f, 10_000)
    assert len(same_f) == len(f)
