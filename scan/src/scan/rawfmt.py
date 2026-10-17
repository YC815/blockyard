"""備援錄影的原始資料格式：一段一個資料夾，逐幀寫檔、CSV 逐行 flush。"""

from __future__ import annotations

import csv
import json
import re
import threading
from dataclasses import astuple, dataclass, fields
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from scan.calib import Calib

FRAMES_CSV = "frames.csv"
ACCEL_CSV = "accel.csv"
GYRO_CSV = "gyro.csv"
EVENTS_CSV = "events.csv"
IMU_HEADER = ("t_dev_us", "t_global_us", "x", "y", "z")
EVENTS_HEADER = ("t_sys_us", "event", "detail")


@dataclass(frozen=True)
class FrameRow:
    idx: int
    color_dev_us: int
    depth_dev_us: int
    color_global_us: int
    depth_global_us: int
    color_sys_us: int


FRAMES_HEADER = tuple(f.name for f in fields(FrameRow))


class CsvAppender:
    """逐行寫入並立刻 flush：程式被強制中斷也只少最後一行。可跨執行緒呼叫。"""

    def __init__(self, path: Path, header: tuple[str, ...]):
        new = not path.exists()
        self._f = path.open("a", newline="")
        self._w = csv.writer(self._f)
        self._lock = threading.Lock()
        if new:
            self._w.writerow(header)
            self._f.flush()

    def write(self, row) -> None:
        with self._lock:
            self._w.writerow(row)
            self._f.flush()

    def write_many(self, rows) -> None:
        with self._lock:
            self._w.writerows(rows)
            self._f.flush()

    def close(self) -> None:
        with self._lock:
            self._f.close()


def segment_dirname(name: str, now: datetime | None = None) -> str:
    safe = re.sub(r"[^\w\-]+", "-", name.strip()).strip("-") or "seg"
    return f"{(now or datetime.now()).strftime('%Y%m%d-%H%M%S')}_{safe}"


class SegmentWriter:
    def __init__(self, root: Path, name: str, calib: Calib, meta: dict, now: datetime | None = None):
        now = now or datetime.now()
        self.path = Path(root) / segment_dirname(name, now)
        (self.path / "color").mkdir(parents=True, exist_ok=False)
        (self.path / "depth").mkdir()
        calib.save(self.path / "calib.json")
        self.meta = dict(meta, name=name, started=now.isoformat(timespec="seconds"))
        self._write_meta()
        self.frames = CsvAppender(self.path / FRAMES_CSV, FRAMES_HEADER)
        self.accel = CsvAppender(self.path / ACCEL_CSV, IMU_HEADER)
        self.gyro = CsvAppender(self.path / GYRO_CSV, IMU_HEADER)
        self.events = CsvAppender(self.path / EVENTS_CSV, EVENTS_HEADER)

    def color_path(self, idx: int) -> Path:
        return self.path / "color" / f"{idx:06d}.jpg"

    def depth_path(self, idx: int) -> Path:
        return self.path / "depth" / f"{idx:06d}.png"

    def write_frame(self, row: FrameRow, color_jpeg: bytes, depth_mm: np.ndarray) -> int:
        """寫兩個影像檔，成功後才追加 frames.csv 那一行。回傳寫入的位元組數。"""
        if depth_mm.dtype != np.uint16 or depth_mm.ndim != 2:
            raise ValueError(f"depth 必須是 2 維 uint16（毫米），拿到 {depth_mm.dtype}、{depth_mm.ndim} 維：幀 {row.idx}")
        self.color_path(row.idx).write_bytes(color_jpeg)
        ok, png = cv2.imencode(".png", depth_mm, [cv2.IMWRITE_PNG_COMPRESSION, 1])
        if not ok:
            raise OSError(f"depth PNG 編碼失敗：幀 {row.idx}")
        self.depth_path(row.idx).write_bytes(png.tobytes())
        self.frames.write(astuple(row))
        return len(color_jpeg) + int(png.size)

    def write_imu(self, kind: str, samples) -> None:
        rows = [(s.t_dev_us, s.t_global_us, s.x, s.y, s.z) for s in samples]
        if rows:
            (self.accel if kind == "accel" else self.gyro).write_many(rows)

    def event(self, t_sys_us: int, name: str, detail: str = "") -> None:
        self.events.write((t_sys_us, name, detail))

    def close(self, summary: dict) -> None:
        self.meta["summary"] = summary
        self._write_meta()
        for a in (self.frames, self.accel, self.gyro, self.events):
            a.close()

    def _write_meta(self) -> None:
        (self.path / "meta.json").write_text(json.dumps(self.meta, indent=2, ensure_ascii=False))


class SegmentReader:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.calib = Calib.load(self.path / "calib.json")
        self.meta = json.loads((self.path / "meta.json").read_text())
        with (self.path / FRAMES_CSV).open(newline="") as f:
            rows = [FrameRow(*map(int, r)) for r in list(csv.reader(f))[1:] if r]
        self.frames = sorted(rows, key=lambda r: r.idx)

    def color_bytes(self, idx: int) -> bytes:
        return (self.path / "color" / f"{idx:06d}.jpg").read_bytes()

    def color(self, idx: int) -> np.ndarray:
        img = cv2.imdecode(np.frombuffer(self.color_bytes(idx), np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"color 幀 {idx} 解碼失敗")
        return img

    def depth(self, idx: int) -> np.ndarray:
        img = cv2.imread(str(self.path / "depth" / f"{idx:06d}.png"), cv2.IMREAD_UNCHANGED)
        if img is None or img.dtype != np.uint16:
            raise ValueError(f"depth 幀 {idx} 讀取失敗或不是 16-bit")
        return img

    def imu(self, kind: str) -> np.ndarray:
        """N×5：t_dev_us, t_global_us, x, y, z，依 t_dev_us 排序。"""
        path = self.path / (ACCEL_CSV if kind == "accel" else GYRO_CSV)
        with path.open(newline="") as f:
            rows = [tuple(map(float, r)) for r in list(csv.reader(f))[1:] if r]
        arr = np.array(rows, dtype=np.float64).reshape(-1, 5)
        return arr[np.argsort(arr[:, 0], kind="stable")]
