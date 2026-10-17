"""假相機：把 TUM 序列當成 Gemini 336L 的串流播放（color 編成 JPEG、depth 轉毫米）。"""

from __future__ import annotations

import time
from pathlib import Path

import cv2
import numpy as np

from scan.calib import Calib, CameraCalib, Distortion, Extrinsic
from scan.frames import CameraError, DeviceInfo, FrameBundle, ImuSample, Stamp
from scan.tum import DEPTH_FACTOR, TumSequence


class FakeCamera:
    def __init__(self, root: Path, speed: float = 1.0, jpeg_quality: int = 90):
        self.seq = TumSequence(root)
        self.speed = speed
        self.jpeg_quality = jpeg_quality
        self.finished = False
        self._i = 0
        self._accel_i = 0
        self._play_t = float("-inf")
        self._t0_wall = 0.0

    def open(self) -> tuple[Calib, DeviceInfo, dict]:
        cam = CameraCalib(self.seq.intrinsics, Distortion())
        calib = Calib(cam, cam, Extrinsic.identity(), Extrinsic.identity(), Extrinsic.identity())
        info = DeviceInfo("FakeCamera(TUM)", self.seq.root.name, "-", "file", "-")
        self._t0_wall = time.monotonic()
        return calib, info, {"source": "tum", "path": str(self.seq.root), "speed": self.speed}

    def read(self, timeout_ms: int) -> FrameBundle | None:
        if self._i >= len(self.seq.frames):
            self.finished = True
            time.sleep(min(timeout_ms, 20) / 1000)  # 避免呼叫端忙等
            return None
        f = self.seq.frames[self._i]
        due = self._t0_wall + (f.t - self.seq.frames[0].t) / self.speed
        wait = due - time.monotonic()
        if wait * 1000 > timeout_ms:
            time.sleep(timeout_ms / 1000)
            return None
        if wait > 0:
            time.sleep(wait)
        bgr = cv2.imread(str(f.rgb), cv2.IMREAD_COLOR)
        raw = cv2.imread(str(f.depth), cv2.IMREAD_UNCHANGED)
        if bgr is None or raw is None:
            raise CameraError(f"讀不到 {f.rgb} 或 {f.depth}")
        ok, jpg = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality])
        if not ok:
            raise CameraError(f"JPEG 編碼失敗：{f.rgb}")
        depth_mm = np.round(raw.astype(np.float32) * (1000.0 / DEPTH_FACTOR)).astype(np.uint16)
        us = int(round(f.t * 1e6))
        stamp = Stamp(us, us, int(time.time() * 1e6))
        self._play_t = f.t
        self._i += 1
        return FrameBundle(self._i - 1, jpg.tobytes(), depth_mm, stamp, stamp)

    def drain_imu(self) -> tuple[list[ImuSample], list[ImuSample]]:
        out = []
        while self._accel_i < len(self.seq.accel) and self.seq.accel[self._accel_i][0] <= self._play_t:
            t, x, y, z = self.seq.accel[self._accel_i]
            us = int(round(t * 1e6))
            out.append(ImuSample(us, us, x, y, z))
            self._accel_i += 1
        return out, []

    def close(self) -> None:
        pass
