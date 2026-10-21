"""幾何閉環：軌跡每 CHUNK_S 秒切一塊各自 TSDF 融合，依序用 ICP 對齊到前面的塊；偏得明顯又對得上的，加一條閉環連線讓最佳化修。

影像閉環（RTAB-Map、detectMoreLoopClosures）要兩邊畫面像才接得上。自主教室 240–315 秒蹲低掃地板、鏡頭又甩一次，
之後 2 分鐘整塊偏 35 cm（左右牆都掃成兩份），影像閉環接不起來；牆、地板、桌子的形狀用 ICP 對得上。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import cv2
import numpy as np

from scan.convert import stamp_name
from scan.d2c import undistort
from scan.fuse import FUSE_SIZE, R_BASE_OPTICAL, integrate, match_frames, open_segs
from scan.rtab import camera_poses

CHUNK_S = 30.0
VOXEL = 0.03
TRUNC = 2.5
SAMPLES = 60_000
MIN_FITNESS = 0.35  # 塊裡至少這麼多點在 5 cm 內找得到前面的表面
MAX_RMSE = 0.035  # 3 cm 格子融合，對得好的塊也有 2.2–2.9 cm
MIN_SHIFT, MAX_SHIFT = 0.05, 1.0  # 公尺：小於這個不用修；大於這個不信（可能對錯）
MAX_TURN_DEG = 15.0
MIN_NORMAL_SHARE = 0.03  # 法向量的散佈矩陣最小特徵值：三個方向都要有面卡住，否則（長走廊）ICP 沿空的方向滑也對得上
ICP_LINK = 4  # 跟 detectMoreLoopClosures 一樣當使用者閉環
SIGMA_T, SIGMA_R = 0.02, np.radians(1.0)
LINKS_PER_CHUNK = 3  # 一塊在 1/4、1/2、3/4 處各接一條：一條拉不動（自主教室 31 cm 只修到 7 cm），也約束不了轉角
MARK_TABLE = "ScanIcpLink"  # 記下自己加的連線，重跑時先刪掉（RTAB-Map 不讀這張表）


def _chunk_clouds(seg, frames, progress):
    import open3d as o3d

    st = np.array([float(stamp_name(r)) for _, r, _ in frames])
    t = st - st[0]
    out = []
    for a in np.arange(0, t[-1], CHUNK_S):
        idx = np.flatnonzero((t >= a) & (t < a + CHUNK_S))
        sel = [frames[i] for i in idx[::3]]

        def gen():
            for s, row, T in sel:
                bgr = undistort(s.reader.color(row.idx), s.maps)
                rgb = cv2.cvtColor(cv2.resize(bgr, FUSE_SIZE, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
                yield rgb, s.aligner(s.reader.depth(row.idx)), s.small.matrix(), T

        mesh = integrate(gen(), VOXEL, TRUNC, progress=lambda _: None)
        if len(mesh.triangles) < 1000:
            out.append((idx, None))
            continue
        mesh.compute_triangle_normals()
        pc = mesh.sample_points_uniformly(SAMPLES)
        pc.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=0.1, max_nn=30))
        out.append((idx, pc))
        progress(f"幾何閉環：融合第 {a:.0f}–{a + CHUNK_S:.0f} 秒")
    return out


def constrained(pc) -> float:
    """點雲法向量 n 的 E[n nᵀ] 最小特徵值：平移在每個方向被多少面卡住（1/3 最均勻，0 表示有一個方向完全沒卡住）。"""
    N = np.asarray(pc.normals)
    return float(np.linalg.eigvalsh(N.T @ N / max(len(N), 1))[0])


def _icp(src, ref):
    import open3d as o3d

    reg = o3d.pipelines.registration
    r = reg.registration_icp(src, ref, 0.15, np.eye(4), reg.TransformationEstimationPointToPlane())
    r = reg.registration_icp(src, ref, 0.05, r.transformation, reg.TransformationEstimationPointToPlane())
    return r.transformation, r.fitness, r.inlier_rmse


def residuals(db: Path, raw: Path, progress=print) -> list[tuple[float, float, float, float]]:
    """只檢查不改：用目前的位姿，每塊對齊到前面的聯集，回傳 [(開始秒, 位移公尺, 轉角度, 重疊)]。整段一致時位移都很小。"""
    (seg,) = open_segs([raw])
    frames = match_frames([seg], camera_poses(db))
    out = []
    ref = None
    for ci, (idx, pc) in enumerate(_chunk_clouds(seg, frames, progress)):
        if pc is None:
            continue
        if ref is not None:
            T, fit, rmse = _icp(pc, ref)
            turn = np.degrees(np.arccos(np.clip((np.trace(T[:3, :3]) - 1) / 2, -1, 1)))
            out.append((ci * CHUNK_S, float(np.linalg.norm(T[:3, 3])), float(turn), float(fit)))
            ref += pc
            ref = ref.voxel_down_sample(VOXEL)
        else:
            ref = pc
    return out


def add_icp_loops(db: Path, raw: Path, progress=print) -> int:
    """回傳補了幾條（一條算一對）。先刪掉上次自己加的，再用最佳化後的位姿重算：第一塊當參考，之後每塊對齊到前面所有塊（已修正的）的聯集。"""
    import open3d as o3d

    (seg,) = open_segs([raw])
    poses = camera_poses(db, floor_fix=False)  # 連線加在圖上，用圖本身的位姿（db 旁可能還留著上次的地板修正，等一下才重算）
    frames = match_frames([seg], poses)
    con = sqlite3.connect(db)
    try:
        con.execute(f"CREATE TABLE IF NOT EXISTS {MARK_TABLE} (from_id INTEGER, to_id INTEGER)")
        con.execute(f"DELETE FROM Link WHERE rowid IN (SELECT l.rowid FROM Link l JOIN {MARK_TABLE} m ON l.from_id = m.from_id AND l.to_id = m.to_id AND l.type = {ICP_LINK})")
        con.execute(f"DELETE FROM {MARK_TABLE}")
        con.commit()
        linked = {(a, b) for a, b in con.execute("SELECT from_id, to_id FROM Link")}
        nodes = {round(st, 4): nid for nid, st in con.execute("SELECT id, stamp FROM Node WHERE weight <> -1")}
        chunks = _chunk_clouds(seg, frames, progress)
        ref = o3d.geometry.PointCloud()
        ref_keys = []  # (節點 id, 修正後的 base 位姿)
        n = 0
        for ci, (idx, pc) in enumerate(chunks):
            keys = [(nodes[round(float(stamp_name(frames[i][1])), 4)], frames[i][2]) for i in idx if round(float(stamp_name(frames[i][1])), 4) in nodes]
            if pc is None or not keys:
                continue
            C = np.eye(4)
            if len(ref.points):
                T, fit, rmse = _icp(pc, ref)
                shift = np.linalg.norm(T[:3, 3])
                turn = np.degrees(np.arccos(np.clip((np.trace(T[:3, :3]) - 1) / 2, -1, 1)))
                lam = constrained(pc)
                ok = fit >= MIN_FITNESS and rmse <= MAX_RMSE and MIN_SHIFT <= shift <= MAX_SHIFT and turn <= MAX_TURN_DEG and lam >= MIN_NORMAL_SHARE
                progress(f"幾何閉環：第 {ci * CHUNK_S:.0f} 秒起那塊 對齊 重疊 {fit:.2f}、誤差 {rmse * 100:.1f} cm、位移 {shift * 100:.0f} cm、轉 {turn:.1f}°、卡住度 {lam:.3f}" + ("，加連線" if ok else ""))
                if ok:
                    C = T
                    B = np.eye(4)
                    B[:3, :3] = R_BASE_OPTICAL.T  # 相機（光學）位姿 → base_link 位姿：T_base = T_cam @ B
                    info = np.diag([SIGMA_T**-2] * 3 + [SIGMA_R**-2] * 3).astype(np.float64).tobytes()
                    for q in np.linspace(0, 1, LINKS_PER_CHUNK + 2)[1:-1]:
                        nid, Tc = keys[int(q * (len(keys) - 1))]
                        Tc_fixed = C @ Tc
                        rid, Tr = min(ref_keys, key=lambda k: np.linalg.norm(k[1][:3, 3] - Tc_fixed[:3, 3]))  # 參考裡位置最近的關鍵幀
                        rel = np.linalg.inv(Tr @ B) @ (Tc_fixed @ B)
                        for f, t, M in ((rid, nid, rel), (nid, rid, np.linalg.inv(rel))):
                            if (f, t) in linked:
                                continue
                            con.execute(
                                "INSERT INTO Link (from_id, to_id, type, information_matrix, transform) VALUES (?, ?, ?, ?, ?)",
                                (f, t, ICP_LINK, info, M[:3].astype(np.float32).tobytes()),
                            )
                            con.execute(f"INSERT INTO {MARK_TABLE} VALUES (?, ?)", (f, t))
                            linked.add((f, t))
                        n += 1
            pc.transform(C)
            ref += pc
            ref = ref.voxel_down_sample(VOXEL)
            ref_keys += [(k, C @ T) for k, T in keys]
        con.commit()
        return n
    finally:
        con.close()
