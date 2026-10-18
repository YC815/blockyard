import numpy as np
import pytest

from scan.ate import align_rigid, ate_rmse, read_trajectory


def _write(path, rows, extra_col=False):
    lines = ["# t x y z qx qy qz qw" + (" id" if extra_col else "")]
    for i, (t, p) in enumerate(rows):
        lines.append(f"{t:.6f} {p[0]} {p[1]} {p[2]} 0 0 0 1" + (f" {i + 1}" if extra_col else ""))
    path.write_text("\n".join(lines) + "\n")


def test_read_trajectory_tum_and_rtabmap(tmp_path):
    _write(tmp_path / "a.txt", [(1.0, (1, 2, 3))])
    _write(tmp_path / "b.txt", [(1.0, (1, 2, 3))], extra_col=True)
    for name in ("a.txt", "b.txt"):
        traj = read_trajectory(tmp_path / name)
        assert traj[0][0] == 1.0
        np.testing.assert_allclose(traj[0][1], [1, 2, 3])


def test_read_trajectory_names_file_and_line_of_bad_number(tmp_path):
    path = tmp_path / "est.txt"
    path.write_text("# t x y z qx qy qz qw\n1.0 0 0 0 0 0 0 1\n2.0 oops 0 0 0 0 0 1\n")
    with pytest.raises(ValueError, match="est.txt 第 3 行"):
        read_trajectory(path)


def test_align_rigid_recovers_transform():
    rng = np.random.default_rng(0)
    src = rng.normal(size=(50, 3))
    a = np.radians(30)
    r = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    dst = src @ r.T + [1.0, -2.0, 0.5]
    rr, t = align_rigid(src, dst)
    np.testing.assert_allclose(rr, r, atol=1e-9)
    np.testing.assert_allclose(t, [1.0, -2.0, 0.5], atol=1e-9)


def test_align_rigid_never_returns_a_reflection():
    rng = np.random.default_rng(2)
    src = rng.normal(size=(30, 3))
    mirrored = src * [-1.0, 1.0, 1.0]  # 鏡射不是剛體運動：最接近的剛體變換仍要是 det = +1 的旋轉
    r, _ = align_rigid(src, mirrored)
    assert np.linalg.det(r) == pytest.approx(1.0)


def test_ate_zero_for_rigidly_moved_copy(tmp_path):
    rng = np.random.default_rng(1)
    pts = np.cumsum(rng.normal(scale=0.05, size=(100, 3)), axis=0)
    gt = [(100.0 + i * 0.033, p) for i, p in enumerate(pts)]
    est = [(t + 0.005, p @ np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]]).T + [3, 0, 0]) for t, p in gt]
    _write(tmp_path / "gt.txt", gt)
    _write(tmp_path / "est.txt", est, extra_col=True)
    rmse, n = ate_rmse(read_trajectory(tmp_path / "est.txt"), read_trajectory(tmp_path / "gt.txt"))
    assert n == 100
    assert rmse == pytest.approx(0.0, abs=1e-9)


def test_ate_needs_overlap():
    with pytest.raises(ValueError):
        ate_rmse([(1.0, np.zeros(3))], [(9.0, np.zeros(3))])


def test_ate_rejects_two_pairs():
    # 兩個點永遠能剛體對齊到誤差 0，那種「完美」沒有意義，所以至少要 3 對
    est = [(1.0, np.array([0.0, 0.0, 0.0])), (2.0, np.array([1.0, 0.0, 0.0]))]
    gt = [(1.0, np.array([5.0, 5.0, 0.0])), (2.0, np.array([5.0, 6.0, 0.0]))]
    with pytest.raises(ValueError):
        ate_rmse(est, gt)
