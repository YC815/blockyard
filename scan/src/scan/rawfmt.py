"""備援錄影的原始資料格式：一段一個資料夾，逐幀寫檔、CSV 逐行 flush。"""

from __future__ import annotations

import csv
import json
import os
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
    def __init__(self, root: Path, name: str, calib: Calib, meta: dict, now: datetime | None = None, subdir: str = ""):
        """root/<時間>_<段名>/ 底下寫錄影；subdir＝"raw" 時寫進 root/<時間>_<段名>/raw/（專案結構，見 docs/資料結構.md）。"""
        now = now or datetime.now()
        self.path = Path(root) / segment_dirname(name, now)
        if subdir:
            if self.path.exists():  # 同一秒又開一段：段資料夾已經在了，不能沿用
                raise FileExistsError(f"{self.path} 已存在")
            self.path = self.path / subdir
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
        try:
            self.meta["summary"] = summary
            self._write_meta()
        finally:  # meta 寫失敗（磁碟滿）也要把 CSV 關掉
            for a in (self.frames, self.accel, self.gyro, self.events):
                a.close()

    def _write_meta(self) -> None:
        """先寫暫存檔再換名：寫到一半磁碟滿，舊的 meta.json 還在，不會變成空檔。"""
        tmp = self.path / "meta.json.tmp"
        tmp.write_text(json.dumps(self.meta, indent=2, ensure_ascii=False))
        os.replace(tmp, self.path / "meta.json")


def _load_calib(path: Path) -> Calib:
    try:
        return Calib.load(path)
    except KeyError as e:
        raise ValueError(f"{path} 格式錯誤：缺欄位 {e.args[0]}") from e
    except (TypeError, ValueError) as e:
        raise ValueError(f"{path} 格式錯誤：{e}") from e


def _read_meta(path: Path) -> dict:
    """meta 只是說明資料：不存在或壞掉就當空的，不能讓整段讀不了。"""
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def _frame_row(cells: list[str]) -> FrameRow:
    return FrameRow(*map(int, cells))


def _imu_row(cells: list[str]) -> tuple[float, ...]:
    return tuple(map(float, cells))


def _parse_row(cells: list[str], width: int, parse):
    """欄位數對、每欄都轉得動才回傳，否則 None。斷電留下的半行就是這種列。"""
    if len(cells) != width:
        return None
    try:
        return parse(cells)
    except ValueError:
        return None


def _read_csv(path: Path, width: int, parse) -> tuple[list, int]:
    """讀 CSV（跳過表頭），回傳 (合格的列, 略過的列數)。"""
    with path.open(newline="") as f:
        cells = list(csv.reader(f))[1:]
    parsed = [_parse_row(c, width, parse) for c in cells]
    rows = [p for p in parsed if p is not None]
    return rows, len(parsed) - len(rows)


class SegmentReader:
    def __init__(self, path: Path):
        self.path = Path(path)
        for name in ("calib.json", FRAMES_CSV):
            if not (self.path / name).exists():
                raise FileNotFoundError(f"{self.path} 不是錄影段：缺 {name}")
        self.calib = _load_calib(self.path / "calib.json")
        self.meta = _read_meta(self.path / "meta.json")
        rows, self.skipped = _read_csv(self.path / FRAMES_CSV, len(FRAMES_HEADER), _frame_row)
        self.frames = sorted(rows, key=lambda r: r.idx)

    def color_bytes(self, idx: int) -> bytes:
        return (self.path / "color" / f"{idx:06d}.jpg").read_bytes()

    def color(self, idx: int) -> np.ndarray:
        data = self.color_bytes(idx)
        if not data:  # cv2.imdecode 對空 buffer 會丟 cv2.error，不是 ValueError
            raise ValueError(f"color 幀 {idx} 是空檔")
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"color 幀 {idx} 解碼失敗")
        return img

    def depth(self, idx: int) -> np.ndarray:
        img = cv2.imread(str(self.path / "depth" / f"{idx:06d}.png"), cv2.IMREAD_UNCHANGED)
        if img is None or img.dtype != np.uint16:
            raise ValueError(f"depth 幀 {idx} 讀取失敗或不是 16-bit")
        return img

    def imu(self, kind: str) -> np.ndarray:
        """N×5：t_dev_us, t_global_us, x, y, z，依 t_dev_us 排序。壞掉的列略過。"""
        path = self.path / (ACCEL_CSV if kind == "accel" else GYRO_CSV)
        rows, _ = _read_csv(path, len(IMU_HEADER), _imu_row)
        arr = np.array(rows, dtype=np.float64).reshape(-1, 5)
        return arr[np.argsort(arr[:, 0], kind="stable")]
