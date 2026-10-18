import numpy as np
import pytest

from scan.meshops import (
    ROS_TO_GLTF,
    UP,
    estimate_up,
    find_up,
    flat_fraction,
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


def _planes(*tilts_deg):
    """每塊 16 m² 的平面，繞同一條軸（Z）傾斜到指定角度，法向量 (sin, cos, 0)，彼此隔 10 m。"""
    vs, fs = [], []
    for k, deg in enumerate(tilts_deg):
        v, f = _quad(0, 0, 4)
        a = np.radians(deg)
        m = np.eye(4)
        m[:3, :3] = rotation_between(UP, np.array([np.sin(a), np.cos(a), 0]))
        vs.append(transform_points(v, m) + [10.0 * k, 0, 0])
        fs.append(f + 4 * k)
    return np.vstack(vs), np.vstack(fs)


def _angle(a, b):
    return np.degrees(np.arccos(np.clip(a @ b / np.linalg.norm(a) / np.linalg.norm(b), -1, 1)))


def _normal(deg):
    return np.array([np.sin(np.radians(deg)), np.cos(np.radians(deg)), 0])


def test_find_up_is_not_pulled_back_by_the_cone_edge():
    """20° 與 30° 兩塊等面積平面：30° 那塊在 25° 錐外，單次估計只看得到 20° 那塊（偏向初始軸）；
    迭代把錐移到新的中心後兩塊都在錐內，取平均方向 25°。"""
    v, f = _planes(20, 30)
    assert _angle(estimate_up(v, f), _normal(20)) < 0.1
    assert _angle(find_up(v, f), _normal(25)) < 0.2


def test_find_up_converges_to_a_stable_answer():
    v, f = _planes(22, 34)
    up = find_up(v, f)
    assert _angle(up, _normal(28)) < 0.1
    leveled = transform_points(v, level_matrix(up))
    assert _angle(find_up(leveled, f), UP) < 0.1  # 校正完再估一次，不會再被拉走


def test_find_up_equals_estimate_up_when_everything_is_inside_the_cone():
    v, f = _planes(3)
    np.testing.assert_allclose(find_up(v, f), estimate_up(v, f), atol=1e-12)


def test_find_up_with_one_iteration_is_the_single_pass():
    v, f = _planes(22, 34)
    np.testing.assert_allclose(find_up(v, f, max_iter=1), estimate_up(v, f), atol=1e-12)


def test_find_up_gives_up_quietly_when_nothing_is_in_the_cone():
    v, f = _planes(35)  # 傾斜超過 25°：錐內一個面都沒有
    np.testing.assert_allclose(find_up(v, f), UP)


def test_flat_fraction():
    floor_v, floor_f = _quad(0, 0, 4)  # 16 m² 水平，2 個三角形
    # 16 m² 垂直牆（法向量 ±Z）切成 8 個小三角形：面數比例 = 2/10，面積比例 = 1/2，分得出是不是按面積加權
    wall_v = np.array([[x, y, 0] for y in (0, 2, 4) for x in (0, 2, 4)], float) + [20, 0, 0]
    wall_f = np.array([t for j in (0, 1) for i in (0, 1) for a in [3 * j + i] for t in ([a, a + 1, a + 4], [a, a + 4, a + 3])])
    v = np.vstack([floor_v, wall_v])
    f = np.vstack([floor_f, wall_f + 4])
    assert flat_fraction(v, f, UP) == pytest.approx(0.5)
    assert flat_fraction(v, f[:, ::-1], UP) == pytest.approx(0.5)  # 朝下的水平面（天花板）也算
    assert flat_fraction(v, f, _normal(30)) == pytest.approx(0.0)  # 以傾斜 30° 當「上」，水平面在 25° 錐外
    assert flat_fraction(v, f, _normal(20)) == pytest.approx(0.5)
