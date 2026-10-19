"""同一層樓的地板應該一樣高：每隔一段取一幀，量相機下方地板在地圖裡的高度，把高度漂移（只有 z）修回來。

走廊：貼著書櫃近拍一直跟丟，每次用陀螺儀接回（位移當 0），走一走地板就飄高 0.5 m，模型地板變兩層、合併也對錯。
只修 z：牆、家具的水平位置不動。有真的高台、台階、斜坡的段不能用（會被壓平），所以只在 段.json 標了 "flat_floor": true 才跑。
結果寫在 map.db 旁的 floor_fix.json，rtab.camera_poses 讀位姿時套用；scripts/build-raw.sh 每次重建先刪掉再視需要重算。
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy.ndimage import median_filter

from scan.convert import stamp_name

FIX_FILE = "floor_fix.json"
SAMPLE_STEP = 15  # 每幾幀量一次（15 fps 約 1 秒）
BELOW_M = 0.7  # 只看相機下方這麼多以下的點（桌面通常在拿著的相機下方 0.5 m 內）
LAYER_SHARE = 0.3  # 從低往高第一個點數到最多那層這個比例的 2 cm 層，當地板（桌面、椅面在地板上面）
MIN_POINTS = 300
SMOOTH = 15  # 取樣點的滾動中位數視窗
OUTLIER_M = 0.08
REF_SAMPLES = 30  # 開頭這麼多個量得到地板的取樣當基準高度（地圖原點附近）


def floor_height(K: np.ndarray, depth_m: np.ndarray, T: np.ndarray) -> float:
    """一幀的地板在地圖裡的高度（z）；看不到地板回 nan。T：相機（光學）→ 地圖（z 朝上）。"""
    v, u = np.nonzero((depth_m > 0.3) & (depth_m < 3.0))
    if len(u) == 0:
        return np.nan
    sel = slice(None, None, 7)
    u, v = u[sel], v[sel]
    z = depth_m[v, u]
    P = np.c_[(u - K[0, 2]) * z / K[0, 0], (v - K[1, 2]) * z / K[1, 1], z] @ T[:3, :3].T + T[:3, 3]
    low = P[P[:, 2] < T[2, 3] - BELOW_M, 2]
    if len(low) < MIN_POINTS:
        return np.nan
    h, e = np.histogram(low, bins=np.arange(low.min(), low.max() + 0.04, 0.02))
    k = int(np.argmax(h >= LAYER_SHARE * h.max()))
    return float(e[k] + 0.01)


def correction(floor: np.ndarray) -> np.ndarray:
    """每個取樣的 z 修正量（加到相機位姿上）：量到的地板高度平滑後拉回開頭的基準高度；量不到的取樣用前後內插。"""
    ok = np.isfinite(floor)
    if ok.sum() < REF_SAMPLES:
        return np.zeros(len(floor))
    idx = np.flatnonzero(ok)
    f = floor[ok]
    med = median_filter(f, SMOOTH, mode="nearest")
    keep = np.abs(f - med) < OUTLIER_M  # 偶爾把桌面、長椅當地板的取樣丟掉
    idx, f = idx[keep], median_filter(f[keep], SMOOTH, mode="nearest")
    dz = np.median(f[:REF_SAMPLES]) - f
    return np.interp(np.arange(len(floor)), idx, dz)


def compute(seg, poses: list[tuple[float, np.ndarray]], step: int = SAMPLE_STEP) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(取樣時間戳記, 量到的地板高度, z 修正量)。seg：fuse.open_segs 的段；poses：未修正的 camera_poses。"""
    from scan.fuse import match_frames

    by_stamp = {f"{st:.6f}": st for st, _ in poses}
    frames = match_frames([seg], poses)[::step]
    K = seg.small.matrix()
    stamps = np.array([by_stamp[stamp_name(row)] for _, row, _ in frames])
    floor = np.array([floor_height(K, s.aligner(s.reader.depth(row.idx)) / 1000.0, T) for s, row, T in frames])
    return stamps, floor, correction(floor)


def write(path: Path, stamps: np.ndarray, dz: np.ndarray) -> None:
    path.write_text(json.dumps({"stamps": np.round(stamps, 6).tolist(), "dz": np.round(dz, 4).tolist()}))


def apply(path: Path, poses: list[tuple[float, np.ndarray]]) -> list[tuple[float, np.ndarray]]:
    """有 floor_fix.json 就照時間戳記內插 z 修正量，加到每個位姿上；沒有原樣回傳。"""
    if not path.exists():
        return poses
    fix = json.loads(path.read_text())
    dz = np.interp([st for st, _ in poses], fix["stamps"], fix["dz"])
    out = []
    for (st, T), d in zip(poses, dz):
        T = T.copy()
        T[2, 3] += d
        out.append((st, T))
    return out
