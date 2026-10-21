import numpy as np
import pytest

from scan.merge import MIN_VOTES, Keyframe, _yaw_tilt, chain, relative_pose, vote

K = np.array([[300.0, 0, 320], [0, 300.0, 180], [0, 0, 1]])


def _T(yaw_deg=0.0, t=(0, 0, 0), tilt_deg=0.0):
    y, x = np.radians(yaw_deg), np.radians(tilt_deg)
    Rz = np.array([[np.cos(y), -np.sin(y), 0], [np.sin(y), np.cos(y), 0], [0, 0, 1]])
    Rx = np.array([[1, 0, 0], [0, np.cos(x), -np.sin(x)], [0, np.sin(x), np.cos(x)]])
    T = np.eye(4)
    T[:3, :3] = Rz @ Rx
    T[:3, 3] = t
    return T


def test_vote_picks_the_consistent_group():
    good = [(_T(30 + d, (1 + e, 2, 0)), 80) for d, e in [(0, 0), (0.5, 0.02), (-0.7, -0.03), (0.2, 0.05)]]
    bad = [(_T(-80, (5, 5, 0)), 200), (_T(10, (0, 0, 0)), 150), (_T(30, (1, 2, 0), tilt_deg=20), 300)]  # 配錯、傾斜的
    T, n = vote(good + bad)
    assert n == 4
    assert np.degrees(_yaw_tilt(T)[0]) == pytest.approx(30, abs=0.5)
    assert T[:3, 3] == pytest.approx([1.01, 2, 0], abs=0.03)
    assert _yaw_tilt(T)[1] == pytest.approx(0)  # 結果只有偏航


def test_vote_needs_enough_agreement():
    assert vote([(_T(30, (1, 2, 0)), 80)] * (MIN_VOTES - 1) + [(_T(-80, (5, 5, 0)), 80)]) is None
    assert vote([]) is None


def test_vote_handles_yaw_wraparound():
    T, n = vote([(_T(179.5, (0, 0, 0)), 50), (_T(-179.5, (0, 0, 0)), 50), (_T(180, (0.01, 0, 0)), 50)])
    assert n == 3 and abs(np.degrees(_yaw_tilt(T)[0])) == pytest.approx(180, abs=0.5)


def _kf(T_wc, pts_w, rng, with_depth):
    """世界點 pts_w 在相機 T_wc 下的像素與相機座標 3D；描述子用點的索引編碼，保證配得起來。"""
    T_cw = np.linalg.inv(T_wc)
    pc = pts_w @ T_cw[:3, :3].T + T_cw[:3, 3]
    uv = np.stack([K[0, 0] * pc[:, 0] / pc[:, 2] + K[0, 2], K[1, 1] * pc[:, 1] / pc[:, 2] + K[1, 2]], 1)
    desc = rng.integers(0, 256, (len(pts_w), 32), dtype=np.uint8)
    return Keyframe(K, T_wc, uv, desc, pc if with_depth else np.full_like(pc, np.nan))


def test_relative_pose_recovers_map_offset():
    rng = np.random.default_rng(0)
    pts_a = np.column_stack([rng.uniform(-1, 1, 200), rng.uniform(-0.5, 0.5, 200), rng.uniform(2, 3, 200)])  # a 地圖的點
    true = _T(25, (0.4, -0.3, 0.1))  # b 地圖 → a 地圖
    a = _kf(np.eye(4), pts_a, rng, True)
    cam_b_in_a = _T(10, (0.2, 0, 0))  # b 相機在 a 地圖的位姿
    b = _kf(np.linalg.inv(true) @ cam_b_in_a, pts_a @ np.linalg.inv(true)[:3, :3].T + np.linalg.inv(true)[:3, 3], rng, False)
    b.desc = a.desc.copy()  # 同一批點：描述子一致
    b.pts = _kf(cam_b_in_a, pts_a, rng, False).pts  # b 相機在 a 地圖看到的像素（與 b 自己地圖的位姿一致）
    T, inl = relative_pose(a, b)
    assert inl >= 150
    assert T == pytest.approx(true, abs=1e-3)


def test_relative_pose_without_depth_returns_none():
    rng = np.random.default_rng(1)
    pts = np.column_stack([rng.uniform(-1, 1, 100), rng.uniform(-0.5, 0.5, 100), rng.uniform(2, 3, 100)])
    a = _kf(np.eye(4), pts, rng, False)
    b = _kf(np.eye(4), pts, rng, False)
    b.desc = a.desc.copy()
    assert relative_pose(a, b) is None


def _fake_seg(tag):
    return [Keyframe(K, np.eye(4), np.zeros((0, 2)), np.zeros((0, 32), np.uint8), np.array([[tag, 0.0, 0.0]]))]


def test_chain_does_not_depend_on_argument_order():
    # A 跟 C 有重疊、C 跟 B 有重疊，A 跟 B 沒有：參數 A、B、C 也要接得起來
    overlap = {("A", "C"): _T(90, (1, 0, 0)), ("C", "B"): _T(0, (0, 2, 0))}
    tag = {0.0: "A", 1.0: "B", 2.0: "C"}

    def align_fn(ref, kfs):
        have = {tag[k.xyz[0, 0]] for k in ref}
        new = tag[kfs[0].xyz[0, 0]]
        for (a, b), T in overlap.items():
            if b == new and a in have:
                return T, 5
        raise ValueError("沒重疊")

    Ts = chain(["A", "B", "C"], [_fake_seg(0.0), _fake_seg(1.0), _fake_seg(2.0)], align_fn, progress=lambda m: None)
    assert Ts[0] == pytest.approx(np.eye(4))
    assert Ts[2] == pytest.approx(overlap[("A", "C")])
    assert Ts[1] == pytest.approx(overlap[("C", "B")])  # 假的 align 直接回傳 B→參考座標


def test_chain_reports_segments_that_never_connect():
    with pytest.raises(ValueError, match="B"):
        chain(["A", "B"], [_fake_seg(0.0), _fake_seg(1.0)], lambda ref, kfs: (_ for _ in ()).throw(ValueError("x")), progress=lambda m: None)


def test_chain_skips_known_segments_and_aligns_the_rest_against_them():
    # B 以前合併過（known），C 只跟 B 有重疊：B 不重比，C 要能接上 B
    known_B = _T(30, (1, 2, 0))
    calls = []

    def align_fn(ref, kfs):
        calls.append(kfs[0].xyz[0, 0])
        if any(k.xyz[0, 0] == 1.0 for k in ref):
            return _T(0, (0, 1, 0)), 5
        raise ValueError("沒重疊")

    Ts = chain(["A", "B", "C"], [_fake_seg(0.0), _fake_seg(1.0), _fake_seg(2.0)], align_fn, progress=lambda m: None, known={1: known_B})
    assert calls == [2.0]
    assert Ts[1] == pytest.approx(known_B)
    assert Ts[2] == pytest.approx(_T(0, (0, 1, 0)))
