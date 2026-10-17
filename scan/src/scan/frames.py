"""相機來源之間共用的資料型別。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np

from scan.calib import Calib


class CameraError(RuntimeError):
    pass


@dataclass(frozen=True)
class Stamp:
    dev_us: int  # 裝置硬體時鐘（336L 的 color、depth、IMU 共用）
    global_us: int  # SDK 換算到主機時鐘的時間；不支援時為 0
    sys_us: int  # 主機收到的時間


@dataclass
class FrameBundle:
    index: int  # SDK 的 color 幀序號，用來偵測相機端掉幀
    color_jpeg: bytes
    depth_mm: np.ndarray  # uint16 HxW，0 = 無效
    color: Stamp
    depth: Stamp


@dataclass(frozen=True)
class ImuSample:
    t_dev_us: int
    t_global_us: int
    x: float
    y: float
    z: float


@dataclass(frozen=True)
class DeviceInfo:
    name: str
    serial: str
    firmware: str
    connection: str
    sdk: str


class Camera(Protocol):
    finished: bool  # 假相機播完為 True；真相機永遠 False

    def open(self) -> tuple[Calib, DeviceInfo, dict]: ...

    def read(self, timeout_ms: int) -> FrameBundle | None: ...

    def drain_imu(self) -> tuple[list[ImuSample], list[ImuSample]]: ...

    def close(self) -> None: ...
