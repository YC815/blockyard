"""相機校正：內參、畸變、外參。存成 calib.json；長度單位一律公尺。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

DISTORTION_MODELS = ("none", "brown_conrady", "kannala_brandt4")


@dataclass(frozen=True)
class Intrinsics:
    width: int
    height: int
    fx: float
    fy: float
    cx: float
    cy: float

    def scaled(self, width: int, height: int) -> Intrinsics:
        """換解析度。像素中心在整數座標（OpenCV 慣例）：c' = (c + 0.5)·s − 0.5。"""
        sx, sy = width / self.width, height / self.height
        return Intrinsics(
            width, height, self.fx * sx, self.fy * sy, (self.cx + 0.5) * sx - 0.5, (self.cy + 0.5) * sy - 0.5
        )

    def matrix(self) -> np.ndarray:
        return np.array([[self.fx, 0.0, self.cx], [0.0, self.fy, self.cy], [0.0, 0.0, 1.0]])


@dataclass(frozen=True)
class Distortion:
    """coeffs 用 OpenCV 順序：brown_conrady 為 [k1, k2, p1, p2, k3, k4, k5, k6]；kannala_brandt4 為 [k1, k2, k3, k4]。"""

    model: str = "none"
    coeffs: tuple[float, ...] = ()

    def __post_init__(self) -> None:
        if self.model not in DISTORTION_MODELS:
            raise ValueError(f"未知的畸變模型：{self.model}")

    def is_zero(self) -> bool:
        # kannala_brandt4 即使係數全 0 也是等距投影，不能當針孔
        return self.model == "none" or (self.model == "brown_conrady" and all(c == 0 for c in self.coeffs))


@dataclass(frozen=True)
class Extrinsic:
    """p_dst = R @ p_src + t。rotation 為 row-major 9 個數，translation 單位公尺。"""

    rotation: tuple[float, ...]
    translation: tuple[float, float, float]

    @staticmethod
    def identity() -> Extrinsic:
        return Extrinsic((1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0))

    @property
    def R(self) -> np.ndarray:
        return np.array(self.rotation, dtype=np.float64).reshape(3, 3)

    @property
    def t(self) -> np.ndarray:
        return np.array(self.translation, dtype=np.float64)

    def apply(self, points: np.ndarray) -> np.ndarray:
        """points: Nx3 → Nx3。"""
        return points @ self.R.T + self.t


@dataclass(frozen=True)
class CameraCalib:
    intrinsics: Intrinsics
    distortion: Distortion


@dataclass(frozen=True)
class Calib:
    color: CameraCalib
    depth: CameraCalib
    depth_to_color: Extrinsic
    accel_to_color: Extrinsic | None = None
    gyro_to_color: Extrinsic | None = None

    def to_dict(self) -> dict:
        return {
            "color": _cam_to_dict(self.color),
            "depth": _cam_to_dict(self.depth),
            "depth_to_color": _ext_to_dict(self.depth_to_color),
            "accel_to_color": _ext_to_dict(self.accel_to_color),
            "gyro_to_color": _ext_to_dict(self.gyro_to_color),
        }

    @staticmethod
    def from_dict(d: dict) -> Calib:
        return Calib(
            color=_cam_from_dict(d["color"]),
            depth=_cam_from_dict(d["depth"]),
            depth_to_color=_ext_from_dict(d["depth_to_color"]),
            accel_to_color=_ext_from_dict(d.get("accel_to_color")),
            gyro_to_color=_ext_from_dict(d.get("gyro_to_color")),
        )

    def save(self, path: Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2))

    @staticmethod
    def load(path: Path) -> Calib:
        return Calib.from_dict(json.loads(Path(path).read_text()))


def _cam_to_dict(c: CameraCalib) -> dict:
    i = c.intrinsics
    return {
        "intrinsics": {"width": i.width, "height": i.height, "fx": i.fx, "fy": i.fy, "cx": i.cx, "cy": i.cy},
        "distortion": {"model": c.distortion.model, "coeffs": list(c.distortion.coeffs)},
    }


def _cam_from_dict(d: dict) -> CameraCalib:
    return CameraCalib(
        Intrinsics(**d["intrinsics"]),
        Distortion(d["distortion"]["model"], tuple(d["distortion"]["coeffs"])),
    )


def _ext_to_dict(e: Extrinsic | None) -> dict | None:
    return None if e is None else {"rotation": list(e.rotation), "translation": list(e.translation)}


def _ext_from_dict(d: dict | None) -> Extrinsic | None:
    return None if d is None else Extrinsic(tuple(d["rotation"]), tuple(d["translation"]))
