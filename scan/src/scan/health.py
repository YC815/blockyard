"""錄影健康指標與警告：幀率、掉幀、積壓、轉速、模糊、深度有效比例、沒收到影像、磁碟、溫度、電量。"""

from __future__ import annotations

import logging
import math
import re
import shutil
import subprocess
import threading
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np

from scan.frames import ImuSample


@dataclass(frozen=True)
class Warn:
    key: str
    text: str


class RateCounter:
    """最近 window 秒內的事件量 ÷ window（w=1 時就是 Hz；w=位元組數時是 B/s）。"""

    def __init__(self, window_s: float = 1.0):
        self.window = window_s
        self._items: deque[tuple[float, float]] = deque()
        self._sum = 0.0

    def add(self, t: float, w: float = 1.0) -> None:
        self._items.append((t, w))
        self._sum += w
        self._trim(t)

    def rate(self, t: float) -> float:
        self._trim(t)
        return self._sum / self.window

    def _trim(self, t: float) -> None:
        while self._items and self._items[0][0] <= t - self.window:
            self._sum -= self._items.popleft()[1]


def blur_score(bgr: np.ndarray) -> float:
    """Laplacian 變異數；越小越糊。先縮到 320×180，不同解析度的數字才能比。"""
    small = cv2.resize(bgr, (320, 180), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def depth_valid_ratio(depth_mm: np.ndarray, near_mm: int = 250, far_mm: int = 6000) -> float:
    ok = (depth_mm >= near_mm) & (depth_mm <= far_mm)
    return float(np.count_nonzero(ok)) / depth_mm.size


def gyro_dps(samples: Sequence[ImuSample]) -> float:
    if not samples:
        return 0.0
    w = np.array([(s.x, s.y, s.z) for s in samples], dtype=np.float64)
    return float(np.degrees(np.linalg.norm(w, axis=1).mean()))


def parse_pmset_batt(text: str) -> str | None:
    m = re.search(r"(\d+)%", text)
    if not m:
        return None
    source = "接電源" if "AC Power" in text else "用電池"
    return f"{m.group(1)}%（{source}）"


def parse_pmset_therm(text: str) -> str | None:
    m = re.search(r"CPU_Speed_Limit\s*=\s*(\d+)", text)
    if m and int(m.group(1)) < 100:
        return f"降頻：CPU 速度上限 {m.group(1)}%"
    m = re.search(r"[Tt]hermal warning level set to (\d+)", text)
    if m:
        return f"溫度警告（level {m.group(1)}）"
    return None


@dataclass
class HealthConfig:
    max_gyro_dps: float = 60.0
    min_blur: float = 50.0
    min_depth_ratio: float = 0.3
    min_disk_gb: float = 20.0
    backlog_warn: float = 0.5
    drop_warn_s: float = 5.0
    no_frame_s: float = 2.0  # 超過這麼久沒收到影像就警告


GYRO_WINDOW_S = 0.5  # 轉速取最近這段時間內的陀螺儀樣本平均


class Health:
    def __init__(self, cfg: HealthConfig | None = None, capacity: int = 300):
        self.cfg = cfg or HealthConfig()
        self.capacity = capacity
        self.lock = threading.Lock()
        self.color = RateCounter()
        self.accel = RateCounter()
        self.gyro = RateCounter()
        self.written = RateCounter(2.0)
        self.drops = 0
        self.sdk_gaps = 0
        self.recorded = 0
        self.backlog = 0
        self.blur: float | None = None
        self.depth_ratio: float | None = None
        self.disk_free_gb: float | None = None
        self.battery: str | None = None
        self.thermal: str | None = None
        self._gyro_window: deque[tuple[float, float]] = deque()  # (t, 角速度大小 rad/s)，只保留最近 GYRO_WINDOW_S 秒
        self._last_index: int | None = None
        self._last_drop_t = float("-inf")
        self.last_frame_t: float | None = None  # 最後一幀影像到的時間
        self._open_t: float | None = None  # 相機開好的時間：還沒收過任何一幀時，沒收到影像要從這裡開始算

    def on_open(self, t: float) -> None:
        with self.lock:
            self._open_t = t

    def on_frame(self, t: float, index: int) -> None:
        with self.lock:
            self.color.add(t)
            self.last_frame_t = t
            if self._last_index is not None and index > self._last_index + 1:
                self.sdk_gaps += index - self._last_index - 1
            self._last_index = index

    def on_imu(self, t: float, accel: Sequence[ImuSample], gyro: Sequence[ImuSample]) -> None:
        with self.lock:
            if accel:
                self.accel.add(t, len(accel))
            if gyro:
                self.gyro.add(t, len(gyro))
                self._gyro_window.extend((t, math.sqrt(s.x * s.x + s.y * s.y + s.z * s.z)) for s in gyro)
            self._trim_gyro(t)

    def on_preview(self, bgr: np.ndarray, depth_mm: np.ndarray) -> None:
        blur, ratio = blur_score(bgr), depth_valid_ratio(depth_mm)
        with self.lock:
            self.blur, self.depth_ratio = blur, ratio

    def on_written(self, t: float, nbytes: int) -> None:
        with self.lock:
            self.written.add(t, nbytes)
            self.recorded += 1

    def on_drop(self, t: float) -> None:
        with self.lock:
            self.drops += 1
            self._last_drop_t = t

    def _trim_gyro(self, t: float) -> None:
        while self._gyro_window and self._gyro_window[0][0] < t - GYRO_WINDOW_S:
            self._gyro_window.popleft()

    def _check_stall(self, t: float) -> float | None:
        """呼叫端須持有 self.lock。超過 no_frame_s 秒沒收到影像就回傳已經多久，否則回傳 None。
        還沒開相機、也沒收過影像時沒有「該有影像」的基準，不算斷流。
        斷流時順便把清晰度與有效深度清掉：預覽停在最後一幀，上一幀量到的數字不是現況，不能還顯示成正常。"""
        since = self.last_frame_t if self.last_frame_t is not None else self._open_t
        if since is None or t - since <= self.cfg.no_frame_s:
            return None
        self.blur = self.depth_ratio = None
        return t - since

    def _gyro_dps(self, t: float) -> float:
        """呼叫端須持有 self.lock。"""
        self._trim_gyro(t)
        if not self._gyro_window:
            return 0.0
        return math.degrees(sum(norm for _, norm in self._gyro_window) / len(self._gyro_window))

    def warnings(self, t: float, no_frame_note: str | None = None) -> list[Warn]:
        """no_frame_note：相機最近跳過幀的原因（例如格式不對）；有斷流警告時接在後面。"""
        c = self.cfg
        out = []
        with self.lock:
            stalled = self._check_stall(t)
            if stalled is not None:
                text = f"{int(stalled)} 秒沒收到影像"
                out.append(Warn("noframe", f"{text}：{no_frame_note}" if no_frame_note else text))
            rate = self._gyro_dps(t)
            if rate > c.max_gyro_dps:
                out.append(Warn("fast", f"轉太快（{rate:.0f}°/s），放慢"))
            if self.blur is not None and self.blur < c.min_blur:
                out.append(Warn("blur", "畫面太糊：走慢一點或開燈"))
            if self.depth_ratio is not None and self.depth_ratio < c.min_depth_ratio:
                out.append(Warn("depth", f"深度太少（{self.depth_ratio:.0%}）：太近、太空曠或對著玻璃"))
            if t - self._last_drop_t < c.drop_warn_s:
                out.append(Warn("drop", f"掉幀了（累計 {self.drops}）"))
            if self.backlog > c.backlog_warn * self.capacity:
                out.append(Warn("backlog", f"寫檔來不及（積壓 {self.backlog}/{self.capacity}）"))
            if self.disk_free_gb is not None and self.disk_free_gb < c.min_disk_gb:
                out.append(Warn("disk", f"磁碟只剩 {self.disk_free_gb:.0f} GB"))
            if self.thermal:
                out.append(Warn("thermal", self.thermal))
        return out

    def status_lines(self, t: float) -> list[str]:
        with self.lock:
            self._check_stall(t)
            mbps = self.written.rate(t) / 1e6
            disk = "?" if self.disk_free_gb is None else f"{self.disk_free_gb:.0f} GB"
            minutes = "?" if not mbps or self.disk_free_gb is None else f"{self.disk_free_gb * 1000 / mbps / 60:.0f} 分鐘"
            blur = "?" if self.blur is None else f"{self.blur:.0f}"
            ratio = "?" if self.depth_ratio is None else f"{self.depth_ratio:.0%}"
            return [
                f"影像 {self.color.rate(t):.0f} Hz　IMU {self.accel.rate(t):.0f}/{self.gyro.rate(t):.0f} Hz　轉速 {self._gyro_dps(t):.0f}°/s",
                f"已寫 {self.recorded} 幀　掉幀 {self.drops}　相機缺號 {self.sdk_gaps}　積壓 {self.backlog}/{self.capacity}　寫入 {mbps:.1f} MB/s",
                f"磁碟 {disk}（約可錄 {minutes}）　電量 {self.battery or '?'}　清晰度 {blur}　有效深度 {ratio}　溫度 {self.thermal or '正常'}",
            ]


def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


@dataclass
class SystemPoller:
    """每 interval_s 秒查一次磁碟、電量、溫度，寫回 health。"""

    health: Health
    data_dir: Path
    interval_s: float = 15.0
    _stop: threading.Event = field(default_factory=threading.Event)
    _thread: threading.Thread | None = None

    def start(self) -> None:
        self.poll_once()
        self._thread = threading.Thread(target=self._loop, name="system-poller", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_s):
            try:
                self.poll_once()
            except Exception:
                logging.getLogger(__name__).exception("系統狀態查詢失敗")

    def _disk_free_gb(self) -> float:
        path = Path(self.data_dir)
        while not path.exists() and path != path.parent:
            path = path.parent
        return shutil.disk_usage(path).free / 1e9

    def poll_once(self) -> None:
        try:
            free: float | None = self._disk_free_gb()
        except Exception:
            logging.getLogger(__name__).exception("磁碟查詢失敗")
            free = None
        battery = parse_pmset_batt(_run(["pmset", "-g", "batt"]))
        thermal = parse_pmset_therm(_run(["pmset", "-g", "therm"]))
        with self.health.lock:
            self.health.disk_free_gb = free
            self.health.battery = battery
            self.health.thermal = thermal
