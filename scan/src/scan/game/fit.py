"""用掃描點微調家具：每件家具的表面點跟附近的掃描點做 2D（平移＋繞 Y 轉）ICP，並量貼合誤差與掃描的覆蓋率。"""

from __future__ import annotations

import numpy as np
import trimesh
from scipy.spatial import cKDTree

MAX_SHIFT = 0.40  # 公尺
MAX_TURN = np.radians(30)
TRIM = 0.7  # 每輪只用最近的 70% 配對（旁邊的家具、牆不要拉走它）
SAMPLES = 3000


def _kabsch2d(a, b):
    """找 R、t 讓 R a + t ≈ b（2D）。"""
    ca, cb = a.mean(0), b.mean(0)
    H = (a - ca).T @ (b - cb)
    U, _, Vt = np.linalg.svd(H)
    R = Vt.T @ U.T
    if np.linalg.det(R) < 0:
        Vt[-1] *= -1
        R = Vt.T @ U.T
    return R, cb - R @ ca


def neighborhood(scan_pts, mesh: trimesh.Trimesh, floor_y: float, pad: float = 0.4):
    lo, hi = mesh.bounds
    sel = (scan_pts[:, 0] > lo[0] - pad) & (scan_pts[:, 0] < hi[0] + pad) & (scan_pts[:, 2] > lo[2] - pad) & (scan_pts[:, 2] < hi[2] + pad)
    sel &= (scan_pts[:, 1] > floor_y + 0.05) & (scan_pts[:, 1] < hi[1] + 0.1)  # 不要地板
    return scan_pts[sel]


OWN_M = 0.20  # 離家具表面這麼近的掃描點算「這件家具的」，反方向也要對得上


def _sym(S, N, own=OWN_M):
    """雙向距離：家具點到掃描點、這件家具附近的掃描點到家具點，各取中位數再平均。只看單向的話，桌面沿平面滑開幾公分也量不出來。"""
    d1 = cKDTree(N).query(S)[0]
    d2 = cKDTree(S).query(N)[0]
    d2 = d2[d2 < own]
    return float((np.median(d1) + (np.median(d2) if len(d2) else own)) / 2)


def presence(mesh: trimesh.Trimesh, scan_pts, floor_y: float) -> float:
    """家具表面點到最近掃描點的中位距離（單向）：那裡有沒有東西。雙向的會被旁邊的家具拉高，小東西（高腳椅）不準。"""
    S = trimesh.sample.sample_surface_even(mesh, SAMPLES, seed=0)[0]
    N = neighborhood(scan_pts, mesh, floor_y)
    return float(np.median(cKDTree(N).query(S)[0])) if len(N) else np.inf


def fit_item(mesh: trimesh.Trimesh, scan_pts, floor_y: float, iters: int = 50, both_ways: bool = True):
    """回傳 (dx, dz, dθ 繞家具中心, 之前的距離, 之後的距離)；dθ 是 (x, z) 平面的逆時針弧度。
    both_ways：雙向（家具→掃描＋附近掃描→家具，大件家具沿平面滑開也量得出來）；否則只看家具→掃描（小東西旁邊點多，雙向會被拉住）。"""
    S = trimesh.sample.sample_surface_even(mesh, SAMPLES, seed=0)[0]
    N = neighborhood(scan_pts, mesh, floor_y)
    if len(N) < 200:
        return 0.0, 0.0, 0.0, np.nan, np.nan
    tree_n = cKDTree(N)

    def score(P):
        return _sym(P, N) if both_ways else float(np.median(tree_n.query(P)[0]))

    before = score(S)
    c = S[:, [0, 2]].mean(0)
    R, t = np.eye(2), np.zeros(2)

    def moved(R, t):
        P = (S[:, [0, 2]] - c) @ R.T + c + t
        return np.c_[P[:, 0], S[:, 1], P[:, 1]]

    for k in range(iters):
        M = moved(R, t)
        d1, j1 = tree_n.query(M)  # 家具 → 掃描
        keep1 = d1 <= np.quantile(d1, TRIM)
        d2, j2 = cKDTree(M).query(N)  # 掃描 → 家具（只算這件的）
        keep2 = (d2 < OWN_M) & both_ways
        a = np.vstack([M[keep1][:, [0, 2]], M[j2[keep2]][:, [0, 2]]])
        b = np.vstack([N[j1[keep1]][:, [0, 2]], N[keep2][:, [0, 2]]])
        dR, dt = _kabsch2d(a, b)
        R = dR @ R
        t = dR @ (t + c) + dt - c
    ang = np.arctan2(R[1, 0], R[0, 0])
    if np.linalg.norm(t) > MAX_SHIFT or abs(ang) > MAX_TURN:
        return 0.0, 0.0, 0.0, before, before
    after = score(moved(R, t))
    if after >= before:
        return 0.0, 0.0, 0.0, before, before
    return float(t[0]), float(t[1]), float(ang), before, after


def coverage(scan_pts, game: trimesh.Trimesh, floor_y: float, outline_xz, wall_gap: float = 0.15):
    """掃描裡的家具點（離地 0.1–1.6 m、離牆 wall_gap 以上）有多少在遊戲版表面 5 cm、10 cm 內；回傳 (比例 5 cm, 比例 10 cm, 沒蓋到的點)。"""
    from shapely.geometry import Point, Polygon

    room = Polygon(outline_xz).buffer(-wall_gap)
    h = scan_pts[:, 1] - floor_y
    P = scan_pts[(h > 0.1) & (h < 1.6)]
    inside = np.array([room.contains(Point(x, z)) for x, z in P[:, [0, 2]]])
    P = P[inside]
    G = trimesh.sample.sample_surface_even(game, 400_000, seed=0)[0]
    d = cKDTree(G).query(P)[0]
    return float(np.mean(d < 0.05)), float(np.mean(d < 0.10)), P[d >= 0.10]
