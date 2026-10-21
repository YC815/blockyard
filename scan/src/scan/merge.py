"""兩段錄影各自的地圖 → 同一套座標：找拍到同一處的關鍵幀，用深度＋PnP 算相對位置，多組結果投票。

RTAB-Map 合併 db 時的跨段閉環不穩定：跨域＋跨域小空間同樣參數跑三次只接上一次（重疊剛好卡在門檻邊）。
這裡每段都已補過重力連線、地圖 z 軸對準重力，所以兩段之間只差偏航（繞 z）與位移：
每組配對的結果投影成偏航＋位移再投票，傾斜量拿來檢查（應該接近 0）。結果每次都一樣。
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from scan.d2c import undistort
from scan.fuse import FUSE_SIZE

KEYFRAME_STEP = 15  # 每 15 幀（15 fps 約 1 秒）挑最清楚的一張
MIN_MATCHES = 30  # 特徵配對少於這個數不做 PnP
MIN_INLIERS = 25  # PnP 內點少於這個數不採用
AGREE_M, AGREE_DEG = 0.10, 3.0  # 投票：位移差 10 cm、偏航差 3° 內算同意
MIN_VOTES = 3  # 至少幾組同意才相信
SAMPLE = 4  # 對齊先每幾張關鍵幀抽 1 張比
MAX_TILT_DEG = 5.0  # 兩段都對準重力，對齊結果的傾斜超過這個代表配錯


@dataclass
class Keyframe:
    K: np.ndarray  # FUSE_SIZE 的內參
    T_wc: np.ndarray  # 相機→自己那段的地圖
    pts: np.ndarray  # n×2 特徵點像素座標
    desc: np.ndarray  # n×32 ORB 描述子
    xyz: np.ndarray  # n×3 特徵點在相機座標的 3D（深度量不到的是 NaN）


_orb = None


def _features(gray: np.ndarray, depth_m: np.ndarray, K: np.ndarray):
    global _orb
    if _orb is None:
        _orb = cv2.ORB_create(800)
    kps, desc = _orb.detectAndCompute(gray, None)
    if desc is None:
        return np.zeros((0, 2)), np.zeros((0, 32), np.uint8), np.zeros((0, 3))
    pts = np.array([k.pt for k in kps], float)
    u, v = pts[:, 0].astype(int), pts[:, 1].astype(int)
    z = depth_m[v.clip(0, depth_m.shape[0] - 1), u.clip(0, depth_m.shape[1] - 1)]
    z = np.where(z > 0, z, np.nan)
    xyz = np.stack([(pts[:, 0] - K[0, 2]) * z / K[0, 0], (pts[:, 1] - K[1, 2]) * z / K[1, 1], z], 1)
    return pts, desc, xyz


def keyframes(frames, step: int = KEYFRAME_STEP) -> list[Keyframe]:
    """frames：fuse.match_frames 的結果。每 step 幀挑最清楚的一張算特徵。"""
    out = []
    for i in range(0, len(frames), step):
        best = None
        for s, row, T in frames[i : i + step]:
            g = cv2.cvtColor(cv2.resize(undistort(s.reader.color(row.idx), s.maps), FUSE_SIZE, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
            sharp = cv2.Laplacian(g, cv2.CV_64F).var()
            if best is None or sharp > best[0]:
                best = (sharp, s, row, T, g)
        _, s, row, T, g = best
        K = s.small.matrix()
        pts, desc, xyz = _features(g, s.aligner(s.reader.depth(row.idx)) / 1000.0, K)
        out.append(Keyframe(K, T, pts, desc, xyz))
    return out


def relative_pose(a: Keyframe, b: Keyframe, matcher=None) -> tuple[np.ndarray, int] | None:
    """a 的特徵 3D 點（a 的地圖）＋ b 的像素 → b 相機在 a 地圖的位姿；回傳 (b 地圖 → a 地圖 的 4×4, 內點數)。"""
    if len(a.desc) < MIN_MATCHES or len(b.desc) < MIN_MATCHES:
        return None
    matcher = matcher or cv2.BFMatcher(cv2.NORM_HAMMING)
    pairs = [m for m, n in (p for p in matcher.knnMatch(a.desc, b.desc, k=2) if len(p) == 2) if m.distance < 0.8 * n.distance]
    pairs = [m for m in pairs if not np.isnan(a.xyz[m.queryIdx, 2])]
    if len(pairs) < MIN_MATCHES:
        return None
    obj = a.xyz[[m.queryIdx for m in pairs]] @ a.T_wc[:3, :3].T + a.T_wc[:3, 3]  # a 地圖座標
    img = b.pts[[m.trainIdx for m in pairs]]
    ok, rvec, tvec, inl = cv2.solvePnPRansac(obj, img, b.K, None, reprojectionError=3.0, iterationsCount=200, flags=cv2.SOLVEPNP_EPNP)
    if not ok or inl is None or len(inl) < MIN_INLIERS:
        return None
    T_cw = np.eye(4)
    T_cw[:3, :3] = cv2.Rodrigues(rvec)[0]
    T_cw[:3, 3] = tvec.ravel()
    return np.linalg.inv(T_cw) @ np.linalg.inv(b.T_wc), len(inl)  # (a 地圖←b 相機) · (b 相機←b 地圖)


def _yaw_tilt(T: np.ndarray) -> tuple[float, float]:
    R = T[:3, :3]
    return float(np.arctan2(R[1, 0], R[0, 0])), float(np.degrees(np.arccos(np.clip(R[2, 2], -1, 1))))


def vote(candidates: list[tuple[np.ndarray, int]]) -> tuple[np.ndarray, int] | None:
    """多組 (b→a 的 4×4, 內點數) 投票：位移與偏航都接近的算同一群，取最大群（同票數取內點多）。
    傾斜超過 MAX_TILT_DEG 的先丟掉。回傳 (只含偏航＋位移的 4×4, 同意的組數)，不到 MIN_VOTES 回 None。"""
    cands = [(T, n) for T, n in candidates if _yaw_tilt(T)[1] <= MAX_TILT_DEG]
    if not cands:
        return None
    yaw = np.array([_yaw_tilt(T)[0] for T, _ in cands])
    t = np.array([T[:3, 3] for T, _ in cands])
    w = np.array([n for _, n in cands], float)
    dyaw = np.degrees(np.abs((yaw[:, None] - yaw[None, :] + np.pi) % (2 * np.pi) - np.pi))
    agree = (np.linalg.norm(t[:, None] - t[None, :], axis=2) <= AGREE_M) & (dyaw <= AGREE_DEG)
    score = agree.sum(1) + w / (w.max() + 1)  # 票數為主，內點數只拿來破同票
    members = agree[int(np.argmax(score))]
    if members.sum() < MIN_VOTES:
        return None
    ww = w[members]
    ref = yaw[members][0]
    y = ref + np.average((yaw[members] - ref + np.pi) % (2 * np.pi) - np.pi, weights=ww)
    out = np.eye(4)
    out[:3, :3] = [[np.cos(y), -np.sin(y), 0], [np.sin(y), np.cos(y), 0], [0, 0, 1]]
    out[:3, 3] = np.average(t[members], axis=0, weights=ww)
    return out, int(members.sum())


def align(ref: list[Keyframe], other: list[Keyframe], progress=print) -> tuple[np.ndarray, int]:
    """other 的地圖 → ref 的地圖。找不到足夠一致的重疊丟 ValueError。"""
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
    for sub in (other[::SAMPLE], other):  # 暴力比對很慢（1000×500 張要 20 分鐘）：先每 SAMPLE 張抽 1 張，票不夠再全比
        cands = []
        for i, b in enumerate(sub):
            for a in ref:
                r = relative_pose(a, b, matcher)
                if r is not None:
                    cands.append(r)
            if (i + 1) % 50 == 0:
                progress(f"對齊：比對 {i + 1}/{len(sub)} 張關鍵幀，找到 {len(cands)} 組重疊")
        res = vote(cands)
        if res is not None:
            break
    if res is None:
        raise ValueError(f"兩段找不到足夠一致的重疊（候選 {len(cands)} 組，至少要 {MIN_VOTES} 組一致）：錄的時候要從上一段拍過的地方開始或結束")
    T, n = res
    yaw = np.degrees(_yaw_tilt(T)[0])
    progress(f"對齊：{len(cands)} 組候選、{n} 組一致；偏航 {yaw:+.1f}°、位移 {np.round(T[:3, 3], 2).tolist()} m")
    return T, n


def chain(names: list[str], kfs: list[list[Keyframe]], align_fn, progress=print, known: dict[int, np.ndarray] | None = None) -> list[np.ndarray]:
    """第一段是原點；其他段不管參數順序，每輪挑一段接得上「已接好的全部關鍵幀」的接進來（會把它的 T_wc 改成原點座標）。
    回傳每段（參數順序）→ 原點的 4×4。某段接不上就先試下一段，全部都接不上才丟 ValueError。
    錄影順序不一定等於拍到彼此的順序：自主教室 → 小舞台 頭尾沒拍到同一處，小舞台 → 走廊 → 自主教室 才接得上。
    known：{段索引: 已知的 → 原點 4×4}，當作已經接好。"""
    Ts: list[np.ndarray | None] = [np.eye(4)] + [None] * (len(kfs) - 1)
    ref = list(kfs[0])
    pending = list(range(1, len(kfs)))
    for i, T in (known or {}).items():  # 以前合併過的段直接用舊的對齊，不重比
        for k in kfs[i]:
            k.T_wc = T @ k.T_wc
        ref += kfs[i]
        Ts[i] = T
        pending.remove(i)
        progress(f"{names[i]} 沿用以前的對齊")
    while pending:
        for i in pending:
            try:
                T, _ = align_fn(ref, kfs[i])
            except ValueError:
                progress(f"{names[i]} 這輪接不上，先試其他段")
                continue
            for k in kfs[i]:
                k.T_wc = T @ k.T_wc
            ref += kfs[i]
            Ts[i] = T
            pending.remove(i)
            progress(f"{names[i]} 接上了")
            break
        else:
            raise ValueError(f"{'、'.join(names[i] for i in pending)} 跟其他段找不到足夠一致的重疊：錄的時候要從別段拍過的地方開始或結束")
    return Ts


def level(poses: list[tuple[float, np.ndarray]], seg) -> list[tuple[float, np.ndarray]]:
    """用這段的 IMU 把地圖轉到 z 嚴格朝上（每段各自最佳化完不一定對準重力：跨域小空間差 13.9°）。"""
    from scan.fuse import R_BASE_OPTICAL
    from scan.imu import map_up
    from scan.meshops import rotation_between

    up = map_up(seg.reader, [st for st, _ in poses], [T[:3, :3] @ R_BASE_OPTICAL.T for _, T in poses])
    L = np.eye(4)
    L[:3, :3] = rotation_between(up, np.array([0.0, 0, 1]))
    return [(st, L @ T) for st, T in poses]


def add_parser(sub) -> None:
    p = sub.add_parser("merge", help="幾段（段資料夾，有 map.db 與 raw/）自動對齊成同一套座標，一起 TSDF 融合")
    p.add_argument("segments", type=Path, nargs="+", help="段資料夾；第一個是座標原點")
    p.add_argument("--name", required=True, help="新場景名")
    p.add_argument("--out", type=Path, required=True, help="輸出資料夾（網格原檔與軌跡）")
    p.add_argument("--preview", action="store_true", help="快速融合：3 cm 格子、每 3 幀融合 1 幀、不烘貼圖（遊戲版只拿合併網格量格局）")
    p.set_defaults(run=run)


def known_transforms(seg_dirs: list[Path], segs_poses: list[list[tuple[float, np.ndarray]]]) -> dict[int, np.ndarray]:
    """同專案以前合併過、原點相同的場景裡已經有的段 → 它們接到原點的 4×4（從那個場景的位姿檔反推）。挑共用段最多的場景；推不出來的段照常對齊。"""
    from scan.fuse import R_BASE_OPTICAL
    from scan.meshio import find_mesh, find_poses, load_poses

    names = [d.name for d in seg_dirs]
    best = None
    for meta in sorted((seg_dirs[0].parent.parent / "場景").glob("*/場景.json")):
        try:
            segs = json.loads(meta.read_text())["segments"]
            poses = find_poses(find_mesh(meta.parent / "模型" / "export"))
        except (OSError, ValueError, KeyError):
            continue
        shared = [n for n in segs if n in names[1:]]
        if segs[0] == names[0] and poses and shared and (best is None or len(shared) > len(best[1])):
            best = (poses, shared, meta.parent.name)
    if best is None:
        return {}
    poses_path, shared, scene = best
    stamps = [line.split()[0] for line in poses_path.read_text().splitlines() if line.strip() and not line.startswith("#")]
    by_stamp = dict(zip(stamps, load_poses(poses_path)))
    out = {}
    for name in shared:
        i = names.index(name)
        A = []
        for st, P in segs_poses[i]:
            if f"{st:.6f}" in by_stamp:
                B = P.copy()
                B[:3, :3] = P[:3, :3] @ R_BASE_OPTICAL.T  # 位姿檔存的是 base_link
                A.append(by_stamp[f"{st:.6f}"] @ np.linalg.inv(B))
        if not A:
            continue
        Am = A[len(A) // 2]
        if max(np.linalg.norm(a[:3, 3] - Am[:3, 3]) for a in A) > 0.01:  # map.db 重算過，舊對齊不能用
            continue
        out[i] = Am
    if out:
        print(f"沿用場景 {scene} 的對齊：{'、'.join(names[i] for i in out)}", flush=True)
    return out


def run(args) -> int:
    from scan.fuse import FULL, PREVIEW, fuse, match_frames, open_segs, write_base_poses
    from scan.rtab import camera_poses

    out = args.out
    if out.exists() and any(out.iterdir()):
        print(f"{out} 已存在且不是空的")
        return 2
    tmp = out.with_name(out.name + ".partial")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        names, segs_poses, segs_frames = [], [], []
        for seg_dir in args.segments:
            name = seg_dir.name
            db, raw = seg_dir / "map.db", seg_dir / "raw"
            if not db.exists() or not raw.exists():
                raise ValueError(f"{name} 少了 map.db 或 raw/：要先生成正式模型")
            (seg,) = open_segs([raw])
            poses = level(camera_poses(db), seg)
            frames = match_frames([seg], poses)
            print(f"{name}：{len(frames)} 幀", flush=True)
            names.append(name)
            segs_poses.append(poses)
            segs_frames.append(frames)
        known = known_transforms(args.segments, segs_poses)
        # 全部都沿用舊對齊就不用挑關鍵幀（四段要 10 分鐘）
        segs_kfs = [[] for _ in names] if len(known) == len(names) - 1 else [keyframes(f) for f in segs_frames]
        Ts = chain(names, segs_kfs, lambda ref, kfs: align(ref, kfs, progress=lambda m: print(m, flush=True)),
                   progress=lambda m: print(m, flush=True), known=known)
        all_frames, all_poses = [], []
        for T, poses, frames in zip(Ts, segs_poses, segs_frames):  # 照參數順序寫出，跟以前一樣
            all_poses += [(st, T @ P) for st, P in poses]
            all_frames += [(s, row, T @ P) for s, row, P in frames]
        fuse(all_frames, tmp, args.name, PREVIEW if args.preview else FULL, progress=lambda m: print(m, flush=True))
        write_base_poses(tmp / f"{args.name}_poses.txt", all_poses)
        if out.exists():
            out.rmdir()
        tmp.rename(out)
    except BaseException as e:
        shutil.rmtree(tmp, ignore_errors=True)
        if isinstance(e, (OSError, ValueError, RuntimeError)):
            print(f"合併失敗：{e}")
            return 2
        raise
    return 0
