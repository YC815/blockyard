"""TUM RGB-D 資料集：讀檔、時間配對。只拿來在沒有相機時模擬錄影、測試整條管線。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from scan.calib import Intrinsics

FR3 = Intrinsics(640, 480, 535.4, 539.2, 320.1, 247.6)  # freiburg3 已去畸變
DEPTH_FACTOR = 5000.0  # 深度 PNG 的 5000 = 1 公尺


def read_list(path: Path) -> list[tuple[float, str]]:
    out = []
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        out.append((float(parts[0]), " ".join(parts[1:])))
    return out


def associate(a, b, max_dt: float = 0.02) -> list[tuple[float, str, float, str]]:
    """照 TUM associate.py：候選對依 |Δt| 由小到大貪婪配對，每個元素只用一次，結果依時間排序。"""
    b = sorted(b, key=lambda p: p[0])  # searchsorted 要求 tb 有序；輸入不保證有序
    tb = np.array([t for t, _ in b])
    cands = []
    for i, (ta, _) in enumerate(a):
        k = int(np.searchsorted(tb, ta))
        for j in (k - 1, k):
            if 0 <= j < len(b) and abs(ta - tb[j]) < max_dt:
                cands.append((abs(ta - tb[j]), i, j))
    cands.sort()
    used_a, used_b, pairs = set(), set(), []
    for _, i, j in cands:
        if i in used_a or j in used_b:
            continue
        used_a.add(i)
        used_b.add(j)
        pairs.append((a[i][0], a[i][1], b[j][0], b[j][1]))
    pairs.sort()
    return pairs


@dataclass(frozen=True)
class TumFrame:
    t: float
    rgb: Path
    depth: Path


class TumSequence:
    def __init__(self, root: Path):
        self.root = Path(root)
        pairs = associate(read_list(self.root / "rgb.txt"), read_list(self.root / "depth.txt"))
        if not pairs:
            raise ValueError(f"{self.root} 沒有可配對的 rgb/depth")
        self.frames = [TumFrame(ta, self.root / fa, self.root / fb) for ta, fa, _, fb in pairs]
        acc = self.root / "accelerometer.txt"
        self.accel = [tuple(map(float, line.split()[:4])) for _, line in _data_lines(acc)] if acc.exists() else []
        first = cv2.imread(str(self.frames[0].rgb), cv2.IMREAD_COLOR)
        if first is None:
            raise ValueError(f"讀不到 {self.frames[0].rgb}")
        h, w = first.shape[:2]
        self.intrinsics = FR3 if (w, h) == (FR3.width, FR3.height) else FR3.scaled(w, h)


def _data_lines(path: Path):
    for n, line in enumerate(Path(path).read_text().splitlines()):
        line = line.strip()
        if line and not line.startswith("#"):
            yield n, line
