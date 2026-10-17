# 校園 3D 掃描 v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 抱著筆電、手持 Orbbec Gemini 336L 掃學校室內，產出全域一致的 3D 模型，轉成遊戲可用的 GLB，並用網頁第一人稱漫遊驗收。

**Architecture:** 現場主路線用 RTAB-Map（macOS dmg、sudo）邊走邊建圖；備援是自寫的 `scan record`（pyorbbecsdk2）錄原始資料、`scan convert` 做軟體 D2C 轉成 RTAB-Map 輸入。離線用 RTAB-Map 命令列工具重算、合併、匯出貼圖網格；`scan build` 轉成 Y 軸朝上、切塊、帶碰撞網格的 GLB；`viewer/`（Vite＋Three.js＋three-mesh-bvh）第一人稱漫遊。各階段只靠檔案交接。

**Tech Stack:** Python 3.12（uv）、pyorbbecsdk2 2.1.2、numpy、opencv-python、Pillow、trimesh、scipy、fast-simplification、pytest；RTAB-Map 0.23.8；TypeScript、Vite、three、three-mesh-bvh、Vitest（pnpm）。

設計文件：`docs/superpowers/specs/2026-10-17-campus-scan-design.md`。

## Global Constraints

- Python 一律 `uv`（`uv add`、`uv run`）；JS 一律 `pnpm`。不用 pip/npm/yarn。
- Python 專案在 `scan/`，`requires-python = ">=3.12"`，CLI 入口 `scan = "scan.cli:main"`。
- 需要相機的指令在 macOS 要 root：用 `sudo scan/.venv/bin/scan …`，**絕不 `sudo uv run`**（uv cache 會變 root 擁有）。
- 同一時間只有一個程式能開相機。
- 長度單位一律公尺（深度影像是 uint16 毫米，0 = 無效）。RTAB-Map 座標：x 前、y 左、z 上；glTF/Three.js：Y 上。轉換 `(x, y, z) → (x, z, −y)`。
- 所有 `data/` 底下的東西不進 git。
- 使用者看得到的文字（CLI 訊息、預覽畫面、HUD、文件）用繁體中文；程式識別字用英文。
- 驗證指令必須會結束：`uv run pytest`、`pnpm test`、`pnpm build`、`pnpm exec tsc --noEmit`。不要在前景跑 dev server。
- 不要用 playwright 或截圖工具。
- 每個 task 結束時 commit，訊息用 `feat:`／`fix:`／`test:`／`docs:`／`chore:` 前綴、中文描述，結尾加 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。只 `git add` 自己這個 task 的檔案。

## File Structure

```
scaner_school/
├── .gitignore
├── README.md                         Task 12
├── start.command                     Task 9（Finder 雙擊 → scripts/start.sh）
├── scripts/
│   ├── start.sh                      Task 9（sudo 啟動 RTAB-Map）
│   └── e2e-tum.sh                    Task 12（TUM 端到端）
├── rtabmap/
│   ├── params.toml                   Task 9（RTAB-Map 參數單一來源）
│   └── README.md                     Task 9
├── docs/
│   ├── 現場SOP.md                     Task 12
│   ├── 週一測試清單.md                 Task 12
│   └── superpowers/{specs,plans}/
├── scan/
│   ├── pyproject.toml
│   ├── src/scan/
│   │   ├── __init__.py
│   │   ├── cli.py          Task 1：子指令總表
│   │   ├── paths.py        Task 1：repo、data 路徑
│   │   ├── calib.py        Task 1：內參、畸變、外參、calib.json
│   │   ├── frames.py       Task 1：Stamp、FrameBundle、ImuSample、DeviceInfo、Camera 協定、CameraError
│   │   ├── rawfmt.py       Task 1：原始資料段的寫入／讀取
│   │   ├── tum.py          Task 2：TUM 資料集讀取與時間配對
│   │   ├── fakecam.py      Task 2：假相機（播放 TUM）
│   │   ├── d2c.py          Task 3：去畸變、深度對齊到彩色
│   │   ├── health.py       Task 4：健康指標、警告、系統狀態輪詢
│   │   ├── preview.py      Task 5：預覽畫面
│   │   ├── record.py       Task 6：scan record
│   │   ├── orbbec.py       Task 7：真相機（pyorbbecsdk2）
│   │   ├── doctor.py       Task 7：scan doctor
│   │   ├── camset.py       Task 7：scan camset
│   │   ├── convert.py      Task 8：scan convert
│   │   ├── rtab.py         Task 9：scan rtab（RTAB-Map 命令列包裝）
│   │   ├── meshio.py       Task 10：讀 RTAB-Map 匯出的網格與軌跡
│   │   ├── meshops.py      Task 10：座標轉換、地板校正、碎片清理、切塊、減面
│   │   └── build.py        Task 10：scan build
│   └── tests/              各 task 的 pytest
└── viewer/                 Task 11
    ├── package.json, tsconfig.json, vite.config.ts, index.html
    ├── scenes-middleware.ts
    ├── src/{main.ts, player.ts, loader.ts, input.ts, hud.ts, types.ts, style.css}
    └── tests/{player.test.ts, types.test.ts, middleware.test.ts}
```

依賴：Task 1 → 2、3、4 → 5 → 6；Task 1、2、3 → 7、8；Task 9 在 Task 8 之後；Task 10、11 只依賴 spec 的 `scene.json` 契約，可與 1–9 平行；Task 12 最後。

---

### Task 1: CLI 骨架、路徑、校正資料、共用型別、原始資料格式

**Files:**
- Modify: `scan/pyproject.toml`
- Create: `scan/src/scan/__init__.py`（覆蓋 uv 產生的內容）、`cli.py`、`paths.py`、`calib.py`、`frames.py`、`rawfmt.py`
- Create stubs: `scan/src/scan/{doctor,camset,record,convert,rtab,build}.py`
- Test: `scan/tests/test_cli.py`、`scan/tests/test_calib.py`、`scan/tests/test_rawfmt.py`、`scan/tests/conftest.py`

**Interfaces:**
- Produces:
  - `scan.cli.MODULES: tuple[str, ...]`、`build_parser() -> argparse.ArgumentParser`、`main(argv=None) -> int`。每個子指令模組提供 `add_parser(sub) -> None`（要 `p.set_defaults(run=run)`）與 `run(args) -> int`。
  - `scan.paths.REPO: Path`、`scan.paths.DATA: Path`（環境變數 `SCAN_DATA_DIR` 可覆蓋）。
  - `scan.calib.Intrinsics(width, height, fx, fy, cx, cy)`、`.scaled(width, height)`、`.matrix()`；`Distortion(model="none", coeffs=())`、`.is_zero()`；`Extrinsic(rotation: 9-tuple, translation: 3-tuple)`、`.identity()`、`.R`、`.t`、`.apply(points Nx3)`；`CameraCalib(intrinsics, distortion)`；`Calib(color, depth, depth_to_color, accel_to_color=None, gyro_to_color=None)`、`.save(path)`、`Calib.load(path)`。
  - `scan.frames.Stamp(dev_us, global_us, sys_us)`、`FrameBundle(index, color_jpeg: bytes, depth_mm: np.ndarray, color: Stamp, depth: Stamp)`、`ImuSample(t_dev_us, t_global_us, x, y, z)`、`DeviceInfo(name, serial, firmware, connection, sdk)`、`CameraError`、`Camera`（Protocol：`open() -> tuple[Calib, DeviceInfo, dict]`、`read(timeout_ms) -> FrameBundle | None`、`drain_imu() -> tuple[list[ImuSample], list[ImuSample]]`、`close()`、`finished: bool`）。
  - `scan.rawfmt.FrameRow(idx, color_dev_us, depth_dev_us, color_global_us, depth_global_us, color_sys_us)`、`segment_dirname(name, now=None) -> str`、`SegmentWriter(root, name, calib, meta, now=None)`（`.path`、`.write_frame(row, color_jpeg, depth_mm) -> int`、`.write_imu(kind, samples)`、`.event(t_sys_us, name, detail="")`、`.close(summary)`）、`SegmentReader(path)`（`.calib`、`.meta`、`.frames`、`.color(idx)`、`.color_bytes(idx)`、`.depth(idx)`、`.imu(kind) -> np.ndarray Nx5`）。

- [ ] **Step 1: 改 `scan/pyproject.toml`**

把 `description` 和 `[project.scripts]` 改成下面這樣，並加 pytest 設定（dependencies 保留 uv 已經加好的）：

```toml
description = "校園 3D 掃描：Orbbec Gemini 336L 錄影、轉檔、RTAB-Map 包裝、遊戲資產輸出"

[project.scripts]
scan = "scan.cli:main"

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **Step 2: 寫失敗的測試**

`scan/tests/conftest.py`：

```python
"""共用 fixture：迷你 TUM 序列、迷你校正資料。"""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from scan.calib import Calib, CameraCalib, Distortion, Extrinsic, Intrinsics


@pytest.fixture
def small_calib() -> Calib:
    cam = CameraCalib(Intrinsics(64, 48, 50.0, 50.0, 31.5, 23.5), Distortion())
    return Calib(cam, cam, Extrinsic.identity(), Extrinsic.identity(), Extrinsic.identity())


@pytest.fixture
def tiny_tum(tmp_path):
    """3 幀 64x48 的 TUM 格式序列：深度全是 2 m（PNG 值 10000），加速度計 10 筆（每 10 ms）。"""
    root = tmp_path / "tum"
    (root / "rgb").mkdir(parents=True)
    (root / "depth").mkdir()
    rgb_lines, depth_lines = ["# rgb"], ["# depth"]
    for k in range(3):
        t = 100.0 + k * 0.033
        cv2.imwrite(str(root / "rgb" / f"{t:.6f}.png"), np.full((48, 64, 3), 40 * k, np.uint8))
        td = t + 0.004
        cv2.imwrite(str(root / "depth" / f"{td:.6f}.png"), np.full((48, 64), 10000, np.uint16))
        rgb_lines.append(f"{t:.6f} rgb/{t:.6f}.png")
        depth_lines.append(f"{td:.6f} depth/{td:.6f}.png")
    (root / "rgb.txt").write_text("\n".join(rgb_lines) + "\n")
    (root / "depth.txt").write_text("\n".join(depth_lines) + "\n")
    accel = "".join(f"{100.0 + k * 0.01:.6f} 0.1 -9.8 0.2\n" for k in range(10))
    (root / "accelerometer.txt").write_text("# accel\n" + accel)
    return root
```

`scan/tests/test_cli.py`：

```python
import argparse

import pytest

from scan.cli import MODULES, build_parser, main


def test_all_subcommands_registered():
    parser = build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    assert set(sub.choices) == set(MODULES)


def test_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--help"])
    assert e.value.code == 0
    assert "校園 3D 掃描工具" in capsys.readouterr().out
```

`scan/tests/test_calib.py`：

```python
import numpy as np
import pytest

from scan.calib import Calib, CameraCalib, Distortion, Extrinsic, Intrinsics


def test_scaled_half_resolution():
    i = Intrinsics(1280, 720, 690.0, 690.0, 640.5, 360.5).scaled(640, 360)
    assert (i.width, i.height) == (640, 360)
    assert i.fx == pytest.approx(345.0)
    assert i.cx == pytest.approx((640.5 + 0.5) * 0.5 - 0.5)
    assert i.cy == pytest.approx((360.5 + 0.5) * 0.5 - 0.5)


def test_matrix():
    m = Intrinsics(64, 48, 50.0, 51.0, 31.5, 23.5).matrix()
    np.testing.assert_allclose(m, [[50, 0, 31.5], [0, 51, 23.5], [0, 0, 1]])


def test_extrinsic_apply_rotates_then_translates():
    e = Extrinsic((0, -1, 0, 1, 0, 0, 0, 0, 1), (0.1, 0.0, 0.0))  # 繞 z 轉 90°
    np.testing.assert_allclose(e.apply(np.array([[1.0, 0.0, 0.0]])), [[0.1, 1.0, 0.0]])


def test_identity():
    np.testing.assert_allclose(Extrinsic.identity().R, np.eye(3))
    np.testing.assert_allclose(Extrinsic.identity().t, np.zeros(3))


def test_calib_roundtrip(tmp_path):
    calib = Calib(
        color=CameraCalib(
            Intrinsics(1280, 720, 690.0, 691.0, 640.0, 360.0),
            Distortion("brown_conrady", (0.1, -0.2, 0.001, 0.002, 0.03, 0.0, 0.0, 0.0)),
        ),
        depth=CameraCalib(Intrinsics(848, 480, 420.0, 420.0, 424.0, 240.0), Distortion()),
        depth_to_color=Extrinsic((1, 0, 0, 0, 1, 0, 0, 0, 1), (-0.015, 0.0, 0.0)),
        accel_to_color=Extrinsic.identity(),
    )
    calib.save(tmp_path / "calib.json")
    assert Calib.load(tmp_path / "calib.json") == calib


def test_distortion_zero_and_unknown_model():
    assert Distortion().is_zero()
    assert Distortion("brown_conrady", (0.0,) * 8).is_zero()
    assert not Distortion("brown_conrady", (0.1,) + (0.0,) * 7).is_zero()
    with pytest.raises(ValueError):
        Distortion("fisheye624", ())
```

`scan/tests/test_rawfmt.py`：

```python
from datetime import datetime

import cv2
import numpy as np

from scan.frames import ImuSample
from scan.rawfmt import FrameRow, SegmentReader, SegmentWriter, segment_dirname


def test_segment_dirname_sanitizes():
    assert segment_dirname("2F 東側/走廊", datetime(2026, 10, 19, 9, 5, 7)) == "20261019-090507_2F-東側-走廊"
    assert segment_dirname("  ", datetime(2026, 10, 19, 9, 5, 7)) == "20261019-090507_seg"


def test_writer_reader_roundtrip(tmp_path, small_calib):
    w = SegmentWriter(tmp_path, "test", small_calib, {"device": "fake"}, now=datetime(2026, 10, 19, 9, 0, 0))
    rng = np.random.default_rng(0)
    depths = []
    for i in range(3):
        ok, jpg = cv2.imencode(".jpg", rng.integers(0, 255, (48, 64, 3), dtype=np.uint8))
        assert ok
        depth = rng.integers(0, 6000, (48, 64), dtype=np.uint16)
        depths.append(depth)
        n = w.write_frame(FrameRow(i, 1000 * i, 1000 * i + 5, 2000 * i, 2000 * i + 5, 3000 * i), jpg.tobytes(), depth)
        assert n > 0
    w.write_imu("accel", [ImuSample(10, 20, 0.1, 9.8, 0.2), ImuSample(5, 15, 0.0, 9.7, 0.1)])
    w.event(123, "begin", "test")
    w.close({"frames": 3})

    r = SegmentReader(w.path)
    assert w.path.name == "20261019-090000_test"
    assert [f.idx for f in r.frames] == [0, 1, 2]
    assert r.frames[1] == FrameRow(1, 1000, 1005, 2000, 2005, 3000)
    np.testing.assert_array_equal(r.depth(2), depths[2])
    assert r.color(0).shape == (48, 64, 3)
    accel = r.imu("accel")
    assert accel.shape == (2, 5)
    assert accel[0, 0] == 5  # 依 t_dev_us 排序
    assert r.imu("gyro").shape == (0, 5)
    assert r.meta["summary"] == {"frames": 3}
    assert r.meta["device"] == "fake"
    assert r.meta["name"] == "test"
    assert r.calib == small_calib


def test_frame_row_visible_before_close(tmp_path, small_calib):
    w = SegmentWriter(tmp_path, "live", small_calib, {})
    ok, jpg = cv2.imencode(".jpg", np.zeros((48, 64, 3), np.uint8))
    w.write_frame(FrameRow(0, 1, 2, 3, 4, 5), jpg.tobytes(), np.zeros((48, 64), np.uint16))
    lines = (w.path / "frames.csv").read_text().splitlines()
    assert lines == [
        "idx,color_dev_us,depth_dev_us,color_global_us,depth_global_us,color_sys_us",
        "0,1,2,3,4,5",
    ]
```

- [ ] **Step 3: 跑測試，確認失敗**

Run: `cd scan && uv run pytest -q`
Expected: FAIL（`ModuleNotFoundError: No module named 'scan.cli'` 之類）

- [ ] **Step 4: 實作**

`scan/src/scan/__init__.py`：

```python
"""校園 3D 掃描工具：Orbbec Gemini 336L 錄影、轉檔、RTAB-Map 包裝、遊戲資產輸出。"""
```

`scan/src/scan/cli.py`：

```python
"""scan 命令列入口。每個子指令一個模組，模組提供 add_parser(sub) 與 run(args)。"""

from __future__ import annotations

import argparse
import importlib

MODULES = ("doctor", "camset", "record", "convert", "rtab", "build")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="scan", description="校園 3D 掃描工具")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in MODULES:
        importlib.import_module(f"scan.{name}").add_parser(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.run(args) or 0)
```

`scan/src/scan/paths.py`：

```python
"""repo 與 data 資料夾位置。data/ 不進 git；SCAN_DATA_DIR 可以換到別的地方。"""

from __future__ import annotations

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DATA = Path(os.environ.get("SCAN_DATA_DIR", REPO / "data"))
```

`scan/src/scan/calib.py`：

```python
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
        return self.model == "none" or all(c == 0 for c in self.coeffs)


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
```

`scan/src/scan/frames.py`：

```python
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
```

`scan/src/scan/rawfmt.py`：

```python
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
```

六個子指令的 stub（`doctor.py`、`camset.py`、`record.py`、`convert.py`、`rtab.py`、`build.py`），內容相同、只換名稱與說明。以 `doctor.py` 為例：

```python
"""scan doctor：相機自檢（Task 7 實作）。"""


def add_parser(sub) -> None:
    p = sub.add_parser("doctor", help="相機自檢")
    p.set_defaults(run=run)


def run(args) -> int:
    raise SystemExit("scan doctor 尚未實作")
```

其餘五個的 help：camset「設定相機曝光上限與 depth preset」、record「備援錄影」、convert「備援資料轉成 RTAB-Map 輸入」、rtab「RTAB-Map 命令列包裝」、build「RTAB-Map 匯出 → 遊戲資產」。

- [ ] **Step 5: 跑測試，確認通過**

Run: `cd scan && uv run pytest -q`
Expected: 全部 PASS

- [ ] **Step 6: Commit**

```bash
git add .gitignore scan/pyproject.toml scan/uv.lock scan/.python-version scan/src scan/tests
git commit -m "feat(scan): CLI 骨架、校正資料、原始資料段格式"
```

---
### Task 2: TUM 讀取與假相機

**Files:**
- Create: `scan/src/scan/tum.py`、`scan/src/scan/fakecam.py`
- Test: `scan/tests/test_tum.py`、`scan/tests/test_fakecam.py`

**Interfaces:**
- Consumes: Task 1 的 `Intrinsics`、`Calib`、`CameraCalib`、`Distortion`、`Extrinsic`、`Stamp`、`FrameBundle`、`ImuSample`、`DeviceInfo`、`CameraError`；fixture `tiny_tum`。
- Produces:
  - `scan.tum.FR3: Intrinsics`、`DEPTH_FACTOR = 5000.0`、`read_list(path) -> list[tuple[float, str]]`、`associate(a, b, max_dt=0.02) -> list[tuple[float, str, float, str]]`、`TumFrame(t, rgb, depth)`、`TumSequence(root)`（`.root`、`.frames`、`.accel: list[tuple[t, x, y, z]]`、`.intrinsics`）。
  - `scan.fakecam.FakeCamera(root, speed=1.0, jpeg_quality=90)`：實作 `Camera` 協定。`read()` 依 TUM 時間戳以 `speed` 倍速即時播放；播完 `finished=True`、`read()` 回 `None`。depth 換成毫米（TUM 值 ÷ 5）。時間戳：`dev_us = global_us = round(t × 1e6)`。IMU：只有加速度（TUM 的 accelerometer.txt），陀螺儀是空的。

- [ ] **Step 1: 寫失敗的測試**

`scan/tests/test_tum.py`：

```python
import pytest

from scan.tum import FR3, TumSequence, associate, read_list


def test_read_list_skips_comments(tmp_path):
    p = tmp_path / "rgb.txt"
    p.write_text("# comment\n1.0 rgb/1.png\n\n2.5 rgb/2.png\n")
    assert read_list(p) == [(1.0, "rgb/1.png"), (2.5, "rgb/2.png")]


def test_associate_pairs_nearest_and_each_once():
    a = [(1.00, "a1"), (1.10, "a2"), (1.50, "a3")]
    b = [(1.005, "b1"), (1.20, "b2"), (1.104, "b3")]
    assert associate(a, b) == [(1.00, "a1", 1.005, "b1"), (1.10, "a2", 1.104, "b3")]


def test_sequence_scales_intrinsics_to_image_size(tiny_tum):
    seq = TumSequence(tiny_tum)
    assert len(seq.frames) == 3
    assert seq.intrinsics == FR3.scaled(64, 48)
    assert len(seq.accel) == 10
    assert seq.frames[0].rgb.exists() and seq.frames[0].depth.exists()


def test_sequence_without_pairs_raises(tmp_path):
    (tmp_path / "rgb.txt").write_text("1.0 rgb/1.png\n")
    (tmp_path / "depth.txt").write_text("5.0 depth/5.png\n")
    with pytest.raises(ValueError):
        TumSequence(tmp_path)
```

`scan/tests/test_fakecam.py`：

```python
import cv2
import numpy as np

from scan.fakecam import FakeCamera


def _play_all(cam):
    out = []
    while not cam.finished:
        b = cam.read(100)
        if b is not None:
            out.append(b)
    return out


def test_fake_camera_plays_sequence(tiny_tum):
    cam = FakeCamera(tiny_tum, speed=100.0)
    calib, info, settings = cam.open()
    assert calib.color.intrinsics.width == 64
    assert info.name == "FakeCamera(TUM)"
    assert settings["source"] == "tum"
    bundles = _play_all(cam)
    assert [b.index for b in bundles] == [0, 1, 2]
    assert bundles[0].depth_mm.dtype == np.uint16
    assert int(bundles[0].depth_mm[0, 0]) == 2000
    img = cv2.imdecode(np.frombuffer(bundles[1].color_jpeg, np.uint8), cv2.IMREAD_COLOR)
    assert img.shape == (48, 64, 3)
    assert bundles[2].color.dev_us == 100_066_000
    assert bundles[2].color.global_us == bundles[2].color.dev_us
    accel, gyro = cam.drain_imu()
    assert len(accel) == 7  # 只吐出播放進度（100.066 s）以前的樣本
    assert gyro == []
    assert cam.read(10) is None


def test_fake_camera_respects_timing(tiny_tum):
    cam = FakeCamera(tiny_tum, speed=1.0)
    cam.open()
    assert cam.read(500) is not None  # 第 0 幀立刻到
    assert cam.read(1) is None  # 第 1 幀 33 ms 後才到，1 ms 內等不到
```

- [ ] **Step 2: 跑測試，確認失敗**

Run: `cd scan && uv run pytest tests/test_tum.py tests/test_fakecam.py -q`
Expected: FAIL（`No module named 'scan.tum'`）

- [ ] **Step 3: 實作**

`scan/src/scan/tum.py`：

```python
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
```

`scan/src/scan/fakecam.py`：

```python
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
```

- [ ] **Step 4: 跑測試，確認通過**

Run: `cd scan && uv run pytest -q`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add scan/src/scan/tum.py scan/src/scan/fakecam.py scan/tests/test_tum.py scan/tests/test_fakecam.py
git commit -m "feat(scan): TUM 資料集讀取與假相機"
```

---

### Task 3: 去畸變與軟體 D2C（深度對齊到彩色）

**Files:**
- Create: `scan/src/scan/d2c.py`
- Test: `scan/tests/test_d2c.py`

**Interfaces:**
- Consumes: `Intrinsics`、`Distortion`、`CameraCalib`、`Extrinsic`。
- Produces:
  - `undistort_maps(intr, dist) -> tuple[np.ndarray, np.ndarray] | None`：沒有畸變回 `None`；新相機矩陣沿用原本的 K。
  - `undistort(img, maps) -> np.ndarray`：`maps is None` 時原樣回傳。
  - `DepthAligner(depth: CameraCalib, depth_to_color: Extrinsic, color_out: Intrinsics)`，呼叫 `aligner(depth_mm) -> np.ndarray`（uint16，形狀 `(color_out.height, color_out.width)`）。color_out 是「去畸變後」color 相機在輸出解析度的內參；同一個輸出像素有多個深度點時取最近的。

- [ ] **Step 1: 寫失敗的測試**

`scan/tests/test_d2c.py`：

```python
import numpy as np
import pytest

from scan.calib import CameraCalib, Distortion, Extrinsic, Intrinsics
from scan.d2c import DepthAligner, undistort, undistort_maps


def _cam(w=64, h=48, f=50.0) -> CameraCalib:
    return CameraCalib(Intrinsics(w, h, f, f, (w - 1) / 2, (h - 1) / 2), Distortion())


def test_identity_alignment_preserves_depth():
    cam = _cam()
    depth = np.full((48, 64), 2000, np.uint16)
    depth[10, 20] = 0
    out = DepthAligner(cam, Extrinsic.identity(), cam.intrinsics)(depth)
    np.testing.assert_array_equal(out, depth)


def test_translation_shifts_pixel():
    cam = _cam()
    depth = np.zeros((48, 64), np.uint16)
    depth[24, 32] = 2000
    # depth 座標的點平移 +8 cm 到 color 座標：x = (32 − 31.5) / 50 × 2 = 0.02 → 0.10，u = 50 × 0.10 / 2 + 31.5 = 34
    ext = Extrinsic((1, 0, 0, 0, 1, 0, 0, 0, 1), (0.08, 0.0, 0.0))
    out = DepthAligner(cam, ext, cam.intrinsics)(depth)
    assert out[24, 34] == 2000
    assert np.count_nonzero(out) == 1


def test_nearest_depth_wins_when_downscaling():
    cam = _cam()
    depth = np.full((48, 64), 3000, np.uint16)
    depth[24, 32] = 1000
    out = DepthAligner(cam, Extrinsic.identity(), cam.intrinsics.scaled(8, 6))(depth)
    assert out.shape == (6, 8)
    assert (out == 1000).sum() == 1
    assert (out == 3000).sum() == 8 * 6 - 1


def test_points_behind_or_outside_are_dropped():
    cam = _cam()
    depth = np.full((48, 64), 2000, np.uint16)
    ext = Extrinsic((1, 0, 0, 0, 1, 0, 0, 0, 1), (0.0, 0.0, -3.0))  # 整面牆跑到相機後面
    out = DepthAligner(cam, ext, cam.intrinsics)(depth)
    assert np.count_nonzero(out) == 0


def test_wrong_input_shape_raises():
    cam = _cam()
    with pytest.raises(ValueError):
        DepthAligner(cam, Extrinsic.identity(), cam.intrinsics)(np.zeros((10, 10), np.uint16))


def test_undistort_maps():
    intr = Intrinsics(64, 48, 50.0, 50.0, 31.5, 23.5)
    assert undistort_maps(intr, Distortion()) is None
    img = np.zeros((48, 64, 3), np.uint8)
    assert undistort(img, None) is img
    maps = undistort_maps(intr, Distortion("brown_conrady", (0.1, 0, 0, 0, 0, 0, 0, 0)))
    assert undistort(img, maps).shape == img.shape
    fisheye = undistort_maps(intr, Distortion("kannala_brandt4", (0.01, 0.0, 0.0, 0.0)))
    assert undistort(img, fisheye).shape == img.shape
```

- [ ] **Step 2: 跑測試，確認失敗**

Run: `cd scan && uv run pytest tests/test_d2c.py -q`
Expected: FAIL（`No module named 'scan.d2c'`）

- [ ] **Step 3: 實作**

`scan/src/scan/d2c.py`：

```python
"""彩色去畸變，以及把深度投影到（去畸變後的）彩色相機：軟體 D2C。"""

from __future__ import annotations

import cv2
import numpy as np

from scan.calib import CameraCalib, Distortion, Extrinsic, Intrinsics


def undistort_maps(intr: Intrinsics, dist: Distortion):
    """cv2.remap 用的 (map1, map2)；沒有畸變回 None。新相機矩陣沿用原本的 K。"""
    if dist.is_zero():
        return None
    K = intr.matrix()
    size = (intr.width, intr.height)
    if dist.model == "kannala_brandt4":
        D = np.array(dist.coeffs[:4], dtype=np.float64).reshape(4, 1)
        return cv2.fisheye.initUndistortRectifyMap(K, D, np.eye(3), K, size, cv2.CV_16SC2)
    D = np.array(dist.coeffs, dtype=np.float64)
    return cv2.initUndistortRectifyMap(K, D, None, K, size, cv2.CV_16SC2)


def undistort(img: np.ndarray, maps) -> np.ndarray:
    return img if maps is None else cv2.remap(img, maps[0], maps[1], cv2.INTER_LINEAR)


class DepthAligner:
    """depth（毫米、depth 相機座標）→ 去畸變 color 相機在 color_out 解析度的深度（毫米）。"""

    def __init__(self, depth: CameraCalib, depth_to_color: Extrinsic, color_out: Intrinsics):
        i = depth.intrinsics
        u, v = np.meshgrid(np.arange(i.width, dtype=np.float64), np.arange(i.height, dtype=np.float64))
        if depth.distortion.is_zero():
            xn, yn = (u - i.cx) / i.fx, (v - i.cy) / i.fy
        else:
            pts = np.stack([u.ravel(), v.ravel()], 1).reshape(-1, 1, 2)
            coeffs = np.array(depth.distortion.coeffs, dtype=np.float64)
            if depth.distortion.model == "kannala_brandt4":
                und = cv2.fisheye.undistortPoints(pts, i.matrix(), coeffs[:4].reshape(4, 1))
            else:
                und = cv2.undistortPoints(pts, i.matrix(), coeffs)
            xn = und[:, 0, 0].reshape(i.height, i.width)
            yn = und[:, 0, 1].reshape(i.height, i.width)
        self._rays = np.stack([xn.ravel(), yn.ravel(), np.ones(xn.size)], 0)  # 3×N
        self._shape = (i.height, i.width)
        self._R = depth_to_color.R
        self._t = depth_to_color.t
        self.out = color_out

    def __call__(self, depth_mm: np.ndarray) -> np.ndarray:
        if depth_mm.shape != self._shape:
            raise ValueError(f"depth 形狀 {depth_mm.shape} 跟校正的 {self._shape} 不一致")
        o = self.out
        out = np.zeros(o.height * o.width, np.uint16)
        flat = depth_mm.ravel()
        valid = np.flatnonzero(flat)
        if valid.size == 0:
            return out.reshape(o.height, o.width)
        z = flat[valid].astype(np.float64) / 1000.0
        pc = self._R @ (self._rays[:, valid] * z) + self._t[:, None]
        zc = pc[2]
        front = zc > 0.01
        u = np.round(o.fx * pc[0, front] / zc[front] + o.cx).astype(np.int64)
        v = np.round(o.fy * pc[1, front] / zc[front] + o.cy).astype(np.int64)
        zmm = np.round(zc[front] * 1000.0)
        inside = (u >= 0) & (u < o.width) & (v >= 0) & (v < o.height) & (zmm >= 1) & (zmm <= 65535)
        lin = v[inside] * o.width + u[inside]
        zz = zmm[inside].astype(np.uint16)
        order = np.lexsort((zz, lin))  # 先依像素、再依深度
        lin, zz = lin[order], zz[order]
        first = np.ones(lin.size, bool)
        first[1:] = lin[1:] != lin[:-1]
        out[lin[first]] = zz[first]  # 每個像素留最近的
        return out.reshape(o.height, o.width)
```

- [ ] **Step 4: 跑測試，確認通過**

Run: `cd scan && uv run pytest -q`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add scan/src/scan/d2c.py scan/tests/test_d2c.py
git commit -m "feat(scan): 彩色去畸變與軟體 D2C 深度對齊"
```

---

### Task 4: 健康指標與警告

**Files:**
- Create: `scan/src/scan/health.py`
- Test: `scan/tests/test_health.py`

**Interfaces:**
- Consumes: `ImuSample`。
- Produces:
  - `Warn(key, text)`、`RateCounter(window_s=1.0)`（`.add(t, w=1.0)`、`.rate(t)`）。
  - `blur_score(bgr) -> float`、`depth_valid_ratio(depth_mm, near_mm=250, far_mm=6000) -> float`、`gyro_dps(samples) -> float`。
  - `parse_pmset_batt(text) -> str | None`、`parse_pmset_therm(text) -> str | None`。
  - `HealthConfig(max_gyro_dps=60.0, min_blur=50.0, min_depth_ratio=0.3, min_disk_gb=20.0, backlog_warn=0.5, drop_warn_s=5.0)`。
  - `Health(cfg=HealthConfig(), capacity=300)`：`.on_frame(t, index)`、`.on_imu(t, accel, gyro)`、`.on_preview(bgr, depth_mm)`、`.on_written(t, nbytes)`、`.on_drop(t)`、`.warnings(t) -> list[Warn]`、`.status_lines(t) -> list[str]`；欄位 `drops`、`sdk_gaps`、`recorded`、`backlog`、`capacity`、`disk_free_gb`、`battery`、`thermal`、`lock`。
  - `SystemPoller(health, data_dir, interval_s=15.0)`：daemon thread，`.start()`、`.stop()`、`.poll_once()`。

- [ ] **Step 1: 寫失敗的測試**

`scan/tests/test_health.py`：

```python
import cv2
import numpy as np
import pytest

from scan.frames import ImuSample
from scan.health import (
    Health,
    HealthConfig,
    RateCounter,
    blur_score,
    depth_valid_ratio,
    gyro_dps,
    parse_pmset_batt,
    parse_pmset_therm,
)


def test_rate_counter_window():
    r = RateCounter(1.0)
    for k in range(30):
        r.add(10.0 + k / 30)
    assert r.rate(10.99) == pytest.approx(30, abs=1)
    assert r.rate(12.5) == 0


def test_rate_counter_weights():
    r = RateCounter(2.0)
    r.add(1.0, 4e6)
    r.add(2.0, 2e6)
    assert r.rate(2.5) == pytest.approx(3e6)


def test_blur_score_sharp_vs_blurred():
    rng = np.random.default_rng(1)
    sharp = rng.integers(0, 255, (360, 640, 3), dtype=np.uint8)
    blurred = cv2.GaussianBlur(sharp, (31, 31), 10)
    assert blur_score(sharp) > 10 * blur_score(blurred)


def test_depth_valid_ratio():
    d = np.zeros((10, 10), np.uint16)
    d[:5] = 1000
    d[5, :5] = 9000  # 太遠不算
    assert depth_valid_ratio(d) == pytest.approx(0.5)


def test_gyro_dps():
    samples = [ImuSample(i, i, 0.0, 1.0, 0.0) for i in range(10)]
    assert gyro_dps(samples) == pytest.approx(57.2958, rel=1e-3)
    assert gyro_dps([]) == 0.0


def test_frame_gap_counting():
    h = Health()
    for t, idx in [(0.0, 10), (0.03, 11), (0.06, 14)]:
        h.on_frame(t, idx)
    assert h.sdk_gaps == 2


def test_warnings():
    h = Health(HealthConfig(), capacity=100)
    assert h.warnings(0.0) == []
    h.on_imu(0.0, [], [ImuSample(i, i, 0.0, 0.0, 2.0) for i in range(100)])  # 2 rad/s ≈ 115°/s
    h.blur = 10.0
    h.depth_ratio = 0.1
    h.backlog = 80
    h.disk_free_gb = 5.0
    h.thermal = "降頻 70%"
    h.on_drop(0.0)
    keys = {w.key for w in h.warnings(1.0)}
    assert keys == {"fast", "blur", "depth", "backlog", "disk", "thermal", "drop"}
    assert "drop" not in {w.key for w in h.warnings(10.0)}  # 5 秒內沒有新掉幀就不再警告


def test_status_lines_mentions_rates():
    h = Health()
    h.on_frame(0.0, 0)
    lines = h.status_lines(0.5)
    assert any("color" in line for line in lines)


def test_parse_pmset_batt():
    text = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t87%; discharging; 5:12 remaining present: true\n"
    assert parse_pmset_batt(text) == "87%（用電池）"
    ac = "Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t100%; charged; 0:00 remaining present: true\n"
    assert parse_pmset_batt(ac) == "100%（接電源）"
    assert parse_pmset_batt("") is None


def test_parse_pmset_therm():
    normal = "Note: No thermal warning level has been recorded\nNote: No performance warning level has been recorded\n"
    assert parse_pmset_therm(normal) is None
    hot = "CPU_Scheduler_Limit \t= 100\nCPU_Available_CPUs \t= 8\nCPU_Speed_Limit \t= 70\n"
    assert parse_pmset_therm(hot) == "降頻：CPU 速度上限 70%"
    warn = "Thermal warning level set to 2.\n"
    assert parse_pmset_therm(warn) == "溫度警告（level 2）"
```

- [ ] **Step 2: 跑測試，確認失敗**

Run: `cd scan && uv run pytest tests/test_health.py -q`
Expected: FAIL（`No module named 'scan.health'`）

- [ ] **Step 3: 實作**

`scan/src/scan/health.py`：

```python
"""錄影健康指標與警告：幀率、掉幀、積壓、轉速、模糊、深度有效比例、磁碟、溫度、電量。"""

from __future__ import annotations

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
        self._gyro_window: deque[ImuSample] = deque(maxlen=100)  # 200 Hz 約 0.5 秒
        self._last_index: int | None = None
        self._last_drop_t = float("-inf")

    def on_frame(self, t: float, index: int) -> None:
        with self.lock:
            self.color.add(t)
            if self._last_index is not None and index > self._last_index + 1:
                self.sdk_gaps += index - self._last_index - 1
            self._last_index = index

    def on_imu(self, t: float, accel: Sequence[ImuSample], gyro: Sequence[ImuSample]) -> None:
        with self.lock:
            if accel:
                self.accel.add(t, len(accel))
            if gyro:
                self.gyro.add(t, len(gyro))
                self._gyro_window.extend(gyro)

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

    @property
    def gyro_rate(self) -> float:
        return gyro_dps(list(self._gyro_window))

    def warnings(self, t: float) -> list[Warn]:
        c = self.cfg
        out = []
        with self.lock:
            rate = self.gyro_rate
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
            mbps = self.written.rate(t) / 1e6
            disk = "?" if self.disk_free_gb is None else f"{self.disk_free_gb:.0f} GB"
            minutes = "?" if not mbps or self.disk_free_gb is None else f"{self.disk_free_gb * 1000 / mbps / 60:.0f} 分鐘"
            blur = "?" if self.blur is None else f"{self.blur:.0f}"
            ratio = "?" if self.depth_ratio is None else f"{self.depth_ratio:.0%}"
            return [
                f"color {self.color.rate(t):.0f} Hz　IMU {self.accel.rate(t):.0f}/{self.gyro.rate(t):.0f} Hz　轉速 {self.gyro_rate:.0f}°/s",
                f"已寫 {self.recorded} 幀　掉幀 {self.drops}　相機缺號 {self.sdk_gaps}　積壓 {self.backlog}/{self.capacity}　寫入 {mbps:.1f} MB/s",
                f"磁碟 {disk}（約可錄 {minutes}）　電量 {self.battery or '?'}　清晰度 {blur}　有效深度 {ratio}",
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
            self.poll_once()

    def poll_once(self) -> None:
        path = Path(self.data_dir)
        while not path.exists() and path != path.parent:
            path = path.parent
        free = shutil.disk_usage(path).free / 1e9
        battery = parse_pmset_batt(_run(["pmset", "-g", "batt"]))
        thermal = parse_pmset_therm(_run(["pmset", "-g", "therm"]))
        with self.health.lock:
            self.health.disk_free_gb = free
            self.health.battery = battery
            self.health.thermal = thermal
```

- [ ] **Step 4: 跑測試，確認通過**

Run: `cd scan && uv run pytest -q`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add scan/src/scan/health.py scan/tests/test_health.py
git commit -m "feat(scan): 錄影健康指標與警告"
```

---
### Task 5: 預覽畫面

**Files:**
- Create: `scan/src/scan/preview.py`
- Test: `scan/tests/test_preview.py`

**Interfaces:**
- Consumes: `scan.health.Warn`。
- Produces: `FONT_CANDIDATES`、`PANE_W=640`、`PANE_H=360`、`STATUS_H=150`、`font(size)`（lru_cache）、`depth_colormap(depth_mm, max_mm=6000) -> BGR`、`compose(color_bgr|None, depth_mm|None, lines, warns, recording: str|None) -> BGR (510×1280)`、`PreviewWindow`（`.show(img)`、`.poll_key() -> "toggle"|"quit"|None`、`.close()`）。

- [ ] **Step 1: 寫失敗的測試**

`scan/tests/test_preview.py`：

```python
import numpy as np

from scan import preview
from scan.health import Warn
from scan.preview import PANE_H, PANE_W, STATUS_H, compose, depth_colormap


def test_compose_shape_and_panes():
    color = np.full((720, 1280, 3), 200, np.uint8)
    depth = np.full((480, 848), 2000, np.uint16)
    img = compose(color, depth, ["一", "二", "三"], [], "2F-01")
    assert img.shape == (PANE_H + STATUS_H, PANE_W * 2, 3)
    assert img[PANE_H // 2, PANE_W // 2].tolist() == [200, 200, 200]
    assert img[PANE_H // 2, PANE_W + PANE_W // 2].any()


def test_compose_handles_missing_inputs():
    img = compose(None, None, [], [], None)
    assert img.shape == (PANE_H + STATUS_H, PANE_W * 2, 3)


def test_warning_box_is_red():
    img = compose(np.zeros((360, 640, 3), np.uint8), None, [], [Warn("fast", "轉太快")], None)
    b, g, r = img[16, 14].tolist()
    assert r > 150 and g < 50 and b < 50


def test_depth_colormap_zero_is_black():
    c = depth_colormap(np.array([[0, 3000]], np.uint16))
    assert c[0, 0].tolist() == [0, 0, 0]
    assert c[0, 1].any()


def test_font_fallback(monkeypatch):
    monkeypatch.setattr(preview, "FONT_CANDIDATES", ("/nonexistent.ttc",))
    preview.font.cache_clear()
    try:
        assert preview.font(20) is not None
    finally:
        preview.font.cache_clear()
```

- [ ] **Step 2: 跑測試，確認失敗**

Run: `cd scan && uv run pytest tests/test_preview.py -q`
Expected: FAIL（`cannot import name ... from 'scan.preview'` 或 `No module named`）

- [ ] **Step 3: 實作**

`scan/src/scan/preview.py`：

```python
"""預覽畫面：左彩色、右深度色圖、下方狀態列，警告疊在彩色左上。中文用 Pillow 畫，OpenCV 視窗顯示。"""

from __future__ import annotations

import functools
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scan.health import Warn

FONT_CANDIDATES = (
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
)
PANE_W, PANE_H, STATUS_H = 640, 360, 150
WIN_NAME = "scan record"


@functools.lru_cache(maxsize=8)
def font(size: int):
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def depth_colormap(depth_mm: np.ndarray, max_mm: int = 6000) -> np.ndarray:
    scaled = np.clip(depth_mm.astype(np.float32) * (255.0 / max_mm), 0, 255).astype(np.uint8)
    img = cv2.applyColorMap(scaled, cv2.COLORMAP_TURBO)
    img[depth_mm == 0] = 0
    return img


def compose(color_bgr, depth_mm, lines: list[str], warns: list[Warn], recording: str | None) -> np.ndarray:
    canvas = np.zeros((PANE_H + STATUS_H, PANE_W * 2, 3), np.uint8)
    if color_bgr is not None:
        canvas[:PANE_H, :PANE_W] = cv2.resize(color_bgr, (PANE_W, PANE_H), interpolation=cv2.INTER_AREA)
    if depth_mm is not None:
        canvas[:PANE_H, PANE_W:] = cv2.resize(
            depth_colormap(depth_mm), (PANE_W, PANE_H), interpolation=cv2.INTER_NEAREST
        )
    img = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(img)
    if recording:
        draw.text((16, PANE_H + 8), f"● 錄影中：{recording}　（空白鍵結束這段，Q 離開）", font=font(24), fill=(255, 70, 70))
    else:
        draw.text((16, PANE_H + 8), "待機中（空白鍵開始錄一段，Q 離開）", font=font(24), fill=(200, 200, 200))
    y = PANE_H + 46
    for line in lines:
        draw.text((16, y), line, font=font(18), fill=(230, 230, 230))
        y += 30
    for k, w in enumerate(warns[:5]):
        x0, y0 = 12, 12 + k * 44
        box = draw.textbbox((x0 + 8, y0 + 4), w.text, font=font(26))
        draw.rectangle((x0, y0, box[2] + 8, box[3] + 6), fill=(180, 0, 0))
        draw.text((x0 + 8, y0 + 4), w.text, font=font(26), fill=(255, 255, 255))
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


class PreviewWindow:
    def __init__(self) -> None:
        cv2.namedWindow(WIN_NAME, cv2.WINDOW_AUTOSIZE)

    def show(self, img: np.ndarray) -> None:
        cv2.imshow(WIN_NAME, img)

    def poll_key(self) -> str | None:
        k = cv2.waitKey(1) & 0xFF
        if k == 32:
            return "toggle"
        if k in (ord("q"), ord("Q"), 27):
            return "quit"
        return None

    def close(self) -> None:
        cv2.destroyWindow(WIN_NAME)
        cv2.waitKey(1)
```

- [ ] **Step 4: 跑測試，確認通過**

Run: `cd scan && uv run pytest -q`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add scan/src/scan/preview.py scan/tests/test_preview.py
git commit -m "feat(scan): 錄影預覽畫面（中文狀態列與警告）"
```

---

### Task 6: scan record（備援錄影）

**Files:**
- Create: `scan/src/scan/owner.py`
- Modify: `scan/src/scan/record.py`（取代 stub）
- Test: `scan/tests/test_record.py`

**Interfaces:**
- Consumes: Task 1 的 `SegmentWriter`、`FrameRow`、`Camera`、`CameraError`、`FrameBundle`、`ImuSample`、`DATA`；Task 2 的 `FakeCamera`；Task 4 的 `Health`、`SystemPoller`、`Warn`；Task 5 的 `PreviewWindow`、`compose`。Task 7 會提供 `scan.orbbec.OrbbecCamera(ae_max_ratio=None, preset=None)`（這裡在函式內延遲 import，Task 7 之前只有 `--fake` 能跑）。
- Produces:
  - `scan.owner.chown_back(path)`：以 sudo 執行時把 path（含底下所有檔案）還給 `SUDO_UID`；不是 root 時什麼都不做。
  - `RecordConfig(out_root, queue_frames=300, writers=3)`。
  - `Recorder(cam, cfg, health=None)`：`.start(segment=None)`、`.begin_segment(name) -> Path`、`.end_segment() -> dict | None`（summary：`frames`、`drops`、`seconds`、`error`、`path`）、`.stop() -> dict | None`、`.recording -> str | None`、`.finished -> bool`、`.latest() -> FrameBundle | None`、`.error`、`._filter_imu(kind, samples)`。
  - `Beeper(play=None, interval_s=3.0)`：`.update(warns, t)`。
  - `preview_images(bundle) -> (bgr | None, depth | None)`。

- [ ] **Step 1: 寫失敗的測試**

`scan/tests/test_record.py`：

```python
import time
from pathlib import Path

import numpy as np

from scan.cli import main
from scan.fakecam import FakeCamera
from scan.frames import ImuSample
from scan.health import Warn
from scan.rawfmt import SegmentReader, SegmentWriter
from scan.record import Beeper, RecordConfig, Recorder, preview_images


def _wait_finished(rec, timeout=5.0):
    deadline = time.monotonic() + timeout
    while not rec.finished and time.monotonic() < deadline:
        time.sleep(0.01)
    assert rec.finished


def test_records_full_sequence(tiny_tum, tmp_path):
    rec = Recorder(FakeCamera(tiny_tum, speed=50.0), RecordConfig(tmp_path))
    rec.start(segment="t")
    _wait_finished(rec)
    summary = rec.stop()
    assert summary["frames"] == 3 and summary["drops"] == 0 and summary["error"] is None
    seg = SegmentReader(Path(summary["path"]))
    assert [f.idx for f in seg.frames] == [0, 1, 2]
    assert seg.frames[0].color_dev_us == 100_000_000
    assert len(list((seg.path / "color").glob("*.jpg"))) == 3
    assert seg.imu("accel").shape[0] == 7
    assert seg.meta["summary"]["frames"] == 3
    assert seg.meta["device"]["name"] == "FakeCamera(TUM)"


def test_drops_counted_when_queue_full(tiny_tum, tmp_path, monkeypatch):
    original = SegmentWriter.write_frame

    def slow(self, *args, **kwargs):
        time.sleep(0.3)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(SegmentWriter, "write_frame", slow)
    rec = Recorder(FakeCamera(tiny_tum, speed=50.0), RecordConfig(tmp_path, queue_frames=1, writers=1))
    rec.start(segment="t")
    _wait_finished(rec)
    summary = rec.stop()
    assert summary["drops"] >= 1
    assert summary["frames"] + summary["drops"] == 3
    assert rec.health.drops == summary["drops"]


def test_filter_imu_drops_stale_and_backwards(tiny_tum, tmp_path):
    rec = Recorder(FakeCamera(tiny_tum), RecordConfig(tmp_path))

    def s(t):
        return ImuSample(t, t, 0.0, 0.0, 0.0)

    assert rec._filter_imu("gyro", [s(5)]) == []  # 第一個影像幀到之前全丟
    rec._t0_dev_us = 10_000_000
    kept = rec._filter_imu("gyro", [s(1_000_000), s(9_500_000), s(9_400_000), s(9_600_000)])
    assert [k.t_dev_us for k in kept] == [9_500_000, 9_600_000]


def test_cli_headless(tiny_tum, tmp_path):
    rc = main(
        ["record", "--fake", str(tiny_tum), "--speed", "50", "--out", str(tmp_path),
         "--auto-start", "--no-preview", "--name", "x"]
    )
    assert rc == 0
    segs = list(tmp_path.glob("*_x-01"))
    assert len(segs) == 1
    assert len(SegmentReader(segs[0]).frames) == 3


def test_beeper_rate_limits():
    calls = []
    b = Beeper(play=lambda: calls.append(1), interval_s=3.0)
    for t in (0.0, 1.0, 3.5):
        b.update([Warn("fast", "x")], t)
    assert len(calls) == 2
    b.update([], 10.0)
    assert len(calls) == 2


def test_preview_images_decodes_half_size(tiny_tum):
    cam = FakeCamera(tiny_tum, speed=100.0)
    cam.open()
    bundle = cam.read(100)
    bgr, depth = preview_images(bundle)
    assert bgr.shape == (24, 32, 3)
    assert depth is bundle.depth_mm
    assert preview_images(None) == (None, None)
```

- [ ] **Step 2: 跑測試，確認失敗**

Run: `cd scan && uv run pytest tests/test_record.py -q`
Expected: FAIL（`cannot import name 'Recorder'`）

- [ ] **Step 3: 實作**

`scan/src/scan/owner.py`：

```python
"""用 sudo 跑的指令寫出的檔案會變成 root 擁有；結束前還給原本的使用者。"""

from __future__ import annotations

import os
from pathlib import Path


def chown_back(path: Path) -> None:
    uid = os.environ.get("SUDO_UID")
    if os.geteuid() != 0 or not uid or not Path(path).exists():
        return
    gid = int(os.environ.get("SUDO_GID", uid))
    for p in [Path(path), *Path(path).rglob("*")]:
        os.chown(p, int(uid), gid, follow_symlinks=False)
```

`scan/src/scan/record.py`：

```python
"""scan record：備援錄影。相機執行緒取幀 → 有界佇列 → 寫檔執行緒；主執行緒顯示預覽與警告。"""

from __future__ import annotations

import queue
import signal
import subprocess
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

from scan.frames import Camera, CameraError, FrameBundle, ImuSample
from scan.health import Health, SystemPoller, Warn
from scan.owner import chown_back
from scan.paths import DATA
from scan.rawfmt import FrameRow, SegmentWriter

TOOL_VERSION = "scan record 0.1"
BEEP_SOUND = "/System/Library/Sounds/Basso.aiff"


def now_us() -> int:
    return int(time.time() * 1e6)


@dataclass
class RecordConfig:
    out_root: Path
    queue_frames: int = 300  # 30 fps 約 10 秒的緩衝
    writers: int = 3


class Recorder:
    def __init__(self, cam: Camera, cfg: RecordConfig, health: Health | None = None):
        self.cam = cam
        self.cfg = cfg
        self.health = health or Health()
        self.health.capacity = cfg.queue_frames
        self.error: str | None = None
        self._queue: queue.Queue = queue.Queue(maxsize=cfg.queue_frames)
        self._seg: SegmentWriter | None = None
        self._seg_name: str | None = None
        self._seg_lock = threading.Lock()
        self._next_idx = 0
        self._seg_stats = {"frames": 0, "drops": 0}
        self._seg_t0 = 0.0
        self._latest: FrameBundle | None = None
        self._stop = threading.Event()
        self._t0_dev_us: int | None = None
        self._last_imu_us = {"accel": -1, "gyro": -1}
        self._threads: list[threading.Thread] = []

    def start(self, segment: str | None = None) -> None:
        self.calib, self.info, self.settings = self.cam.open()
        if segment:
            self.begin_segment(segment)
        cam_thread = threading.Thread(target=self._camera_loop, name="camera", daemon=True)
        writers = [
            threading.Thread(target=self._writer_loop, name=f"writer-{i}", daemon=True)
            for i in range(self.cfg.writers)
        ]
        self._threads = [cam_thread, *writers]
        for t in self._threads:
            t.start()

    def stop(self) -> dict | None:
        summary = self.end_segment()
        self._stop.set()
        if self._threads:
            self._threads[0].join(timeout=3)
            for _ in self._threads[1:]:
                self._queue.put(None)
            for t in self._threads[1:]:
                t.join(timeout=10)
        self.cam.close()
        return summary

    @property
    def recording(self) -> str | None:
        return self._seg_name

    @property
    def finished(self) -> bool:
        return self.cam.finished

    def latest(self) -> FrameBundle | None:
        return self._latest

    def begin_segment(self, name: str) -> Path:
        with self._seg_lock:
            if self._seg is not None:
                raise RuntimeError("已經在錄了")
            meta = {"device": asdict(self.info), "settings": self.settings, "tool": TOOL_VERSION}
            self._seg = SegmentWriter(self.cfg.out_root, name, self.calib, meta)
            self._seg_name = name
            self._next_idx = 0
            self._seg_stats = {"frames": 0, "drops": 0}
            self._seg_t0 = time.monotonic()
            self._seg.event(now_us(), "begin", name)
            return self._seg.path

    def end_segment(self) -> dict | None:
        with self._seg_lock:
            seg, self._seg, self._seg_name = self._seg, None, None
            stats = dict(self._seg_stats)
        if seg is None:
            return None
        self._queue.join()  # 等這段排隊中的幀寫完
        summary = {
            **stats,
            "seconds": round(time.monotonic() - self._seg_t0, 2),
            "error": self.error,
            "path": str(seg.path),
        }
        seg.event(now_us(), "end")
        seg.close(summary)
        return summary

    def _camera_loop(self) -> None:
        while not self._stop.is_set():
            try:
                b = self.cam.read(200)
            except CameraError as e:
                self.error = f"相機錯誤：{e}"
                self._stop.wait(1.0)
                continue
            t = time.monotonic()
            if b is not None and self._t0_dev_us is None:
                self._t0_dev_us = b.color.dev_us
            accel, gyro = self.cam.drain_imu()
            accel, gyro = self._filter_imu("accel", accel), self._filter_imu("gyro", gyro)
            self.health.on_imu(t, accel, gyro)
            if b is not None:
                self.health.on_frame(t, b.index)
                self._latest = b
            with self._seg_lock:
                seg = self._seg
                if seg is not None:
                    seg.write_imu("accel", accel)
                    seg.write_imu("gyro", gyro)
                    if b is not None:
                        self._enqueue(seg, b, t)
            self.health.backlog = self._queue.qsize()

    def _enqueue(self, seg: SegmentWriter, b: FrameBundle, t: float) -> None:
        idx = self._next_idx
        self._next_idx += 1
        try:
            self._queue.put_nowait((seg, idx, b))
            self._seg_stats["frames"] += 1
        except queue.Full:
            self._seg_stats["drops"] += 1
            self.health.on_drop(t)

    def _writer_loop(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is None:
                    return
                seg, idx, b = item
                row = FrameRow(idx, b.color.dev_us, b.depth.dev_us, b.color.global_us, b.depth.global_us, b.color.sys_us)
                n = seg.write_frame(row, b.color_jpeg, b.depth_mm)
                self.health.on_written(time.monotonic(), n)
            except OSError as e:
                self.error = f"寫檔失敗：{e}"
            finally:
                self._queue.task_done()

    def _filter_imu(self, kind: str, samples: list[ImuSample]) -> list[ImuSample]:
        """丟掉上一輪殘留的舊樣本（OrbbecSDK_v2#189）與時間倒退的樣本；第一個影像幀到之前全丟。"""
        t0 = self._t0_dev_us
        if t0 is None:
            return []
        last = self._last_imu_us[kind]
        out = []
        for s in samples:
            if s.t_dev_us < t0 - 1_000_000 or s.t_dev_us <= last:
                continue
            out.append(s)
            last = s.t_dev_us
        self._last_imu_us[kind] = last
        return out


class Beeper:
    """警告提示音：同一種警告至少隔 interval_s 秒才再響；一次最多響一聲。"""

    def __init__(self, play=None, interval_s: float = 3.0):
        self.play = play or _afplay
        self.interval = interval_s
        self._last: dict[str, float] = {}

    def update(self, warns: list[Warn], t: float) -> None:
        for w in warns:
            if t - self._last.get(w.key, float("-inf")) >= self.interval:
                self._last[w.key] = t
                self.play()
                return


def _afplay() -> None:
    try:
        subprocess.Popen(["afplay", BEEP_SOUND], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def preview_images(b: FrameBundle | None):
    """半解析度解碼 JPEG（省 CPU），深度原樣回傳。"""
    if b is None:
        return None, None
    bgr = cv2.imdecode(np.frombuffer(b.color_jpeg, np.uint8), cv2.IMREAD_REDUCED_COLOR_2)
    return bgr, b.depth_mm


def add_parser(sub) -> None:
    p = sub.add_parser("record", help="備援錄影（Orbbec 要 sudo）")
    p.add_argument("--fake", type=Path, help="用 TUM 資料夾模擬相機")
    p.add_argument("--speed", type=float, default=1.0, help="假相機播放倍速")
    p.add_argument("--name", default="seg", help="段名，例如 2F-東側；第 n 段自動加 -01、-02")
    p.add_argument("--out", type=Path, default=DATA / "raw", help="輸出資料夾（預設 data/raw）")
    p.add_argument("--auto-start", action="store_true", help="一啟動就開始錄第一段")
    p.add_argument("--seconds", type=float, help="幾秒後自動結束")
    p.add_argument("--no-preview", action="store_true", help="不開預覽視窗")
    p.add_argument("--ae-max-ratio", type=float, help="彩色自動曝光上限 = 預設 × 比例，例如 0.3（走動時比較不糊）")
    p.add_argument("--preset", help="depth preset 名稱，例如 Default、High Accuracy")
    p.set_defaults(run=run)


def make_camera(args) -> Camera:
    if args.fake:
        from scan.fakecam import FakeCamera

        return FakeCamera(args.fake, speed=args.speed)
    from scan.orbbec import OrbbecCamera

    return OrbbecCamera(ae_max_ratio=args.ae_max_ratio, preset=args.preset)


def run(args) -> int:
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        cam = make_camera(args)
    except CameraError as e:
        print(f"相機開不起來：{e}")
        return 2
    health = Health()
    rec = Recorder(cam, RecordConfig(args.out), health)
    stop = threading.Event()
    old = {s: signal.signal(s, lambda *_: stop.set()) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    count = 0

    def next_name() -> str:
        nonlocal count
        count += 1
        return f"{args.name}-{count:02d}"

    summaries: list[dict | None] = []
    try:
        try:
            rec.start(segment=next_name() if args.auto_start else None)
        except CameraError as e:
            print(f"相機開不起來：{e}")
            return 2
        if rec.recording:
            print(f"開始錄：{rec.recording}")
        _loop(args, rec, health, stop, next_name, summaries)
    finally:
        for s, h in old.items():
            signal.signal(s, h)
        chown_back(args.out)
    for s in filter(None, summaries):
        print(f"完成：{s['path']}（{s['frames']} 幀、掉 {s['drops']} 幀、{s['seconds']} 秒）")
    if rec.error:
        print(f"錯誤：{rec.error}")
    return 1 if rec.error else 0


def _loop(args, rec: Recorder, health: Health, stop: threading.Event, next_name, summaries: list) -> None:
    poller = SystemPoller(health, args.out)
    poller.start()
    window = None
    if not args.no_preview:
        from scan.preview import PreviewWindow

        window = PreviewWindow()
    beeper = Beeper()
    deadline = time.monotonic() + args.seconds if args.seconds else None
    last_preview = 0.0
    try:
        while not stop.is_set():
            now = time.monotonic()
            if rec.error and rec.recording:
                summaries.append(rec.end_segment())
                print(f"這段因錯誤停止：{rec.error}")
            if (deadline and now >= deadline) or rec.finished:
                break
            if window is None:
                time.sleep(0.05)
                continue
            if now - last_preview >= 0.1:
                last_preview = now
                _show(window, rec, health, beeper, now)
            key = window.poll_key()
            if key == "quit":
                break
            if key == "toggle":
                if rec.recording:
                    summaries.append(rec.end_segment())
                else:
                    print(f"開始錄：{rec.begin_segment(next_name())}")
    finally:
        summaries.append(rec.stop())
        poller.stop()
        if window is not None:
            window.close()


def _show(window, rec: Recorder, health: Health, beeper: Beeper, now: float) -> None:
    from scan.preview import compose

    bgr, depth = preview_images(rec.latest())
    if bgr is not None:
        health.on_preview(bgr, depth)
    warns = health.warnings(now)
    if rec.recording:
        beeper.update(warns, now)
    window.show(compose(bgr, depth, health.status_lines(now), warns, rec.recording))
```

- [ ] **Step 4: 跑測試，確認通過**

Run: `cd scan && uv run pytest -q`
Expected: 全部 PASS

- [ ] **Step 5: 手動煙霧測試（有螢幕時）**

Run: `cd scan && uv run scan record --fake tests/../../data/datasets/tum/rgbd_dataset_freiburg3_long_office_household --speed 1 --name smoke`（TUM 還沒下載就跳過這步）
Expected: 出現預覽視窗；按空白鍵開始、再按一次結束；Q 離開後印出「完成：…」。

- [ ] **Step 6: Commit**

```bash
git add scan/src/scan/owner.py scan/src/scan/record.py scan/tests/test_record.py
git commit -m "feat(scan): scan record 備援錄影（佇列寫檔、分段、警告音）"
```

---

### Task 7: 真相機（pyorbbecsdk2）、scan doctor、scan camset

**Files:**
- Create: `scan/src/scan/orbbec.py`
- Modify: `scan/src/scan/doctor.py`、`scan/src/scan/camset.py`（取代 stub）
- Test: `scan/tests/test_orbbec.py`、`scan/tests/test_doctor.py`

**Interfaces:**
- Consumes: Task 1–6 的型別與函式（`FakeCamera`、`DepthAligner`、`undistort`、`undistort_maps`、`depth_colormap`、`parse_pmset_batt`、`chown_back`、`DATA`）。
- Produces:
  - `scan.orbbec.ob`（`pyorbbecsdk` 模組或 `None`）、`SUDO_HINT`、`needs_sudo()`、`hint()`、`translation_m(t)`、`to_extrinsic(e)`、`to_intrinsics(i)`、`to_distortion(d)`、`describe(profile)`、`video_profiles(profile_list) -> list[str]`、`pick_profile(profile_list, width, height, formats, fps)`、`stamp(frame) -> Stamp`、`set_color_ae_max(device, ratio) -> dict`、`color_ae_max(device) -> dict`、`presets(device) -> dict`、`OrbbecCamera(color=(1280,720,30), depth=(848,480,30), imu=True, ae_max_ratio=None, preset=None)`（實作 `Camera`）。
  - `scan.doctor.CheckFailed`、`Ctx(out, fake, seconds=10.0, write_test_mb=256)`、`run_checks(checks, ctx, echo=print) -> bool`。

pyorbbecsdk2 API（取自 wheel 內的 `pyorbbecsdk.pyi`，已核對）：`Pipeline()`／`Pipeline(device)`、`get_device()`、`get_stream_profile_list(OBSensorType.COLOR_SENSOR)`、`StreamProfileList.get_video_stream_profile(w, h, fmt, fps)`、`get_d2c_depth_profile_list(color_profile, OBAlignMode.HW_MODE)`、`Config.enable_stream(profile)`、`enable_accel_stream()`、`enable_gyro_stream()`、`set_frame_aggregate_output_mode(OBFrameAggregateOutputMode.FULL_FRAME_REQUIRE)`、`pipeline.start(config)`／`start(config, callback)`、`wait_for_frames(ms)`、`VideoStreamProfile.get_intrinsic()`／`get_distortion()`（`model`、`k1..k6`、`p1`、`p2`）、`StreamProfile.get_extrinsic_to(other)`（`rot`、`transform`）、`Frame.get_timestamp_us()`／`get_global_timestamp_us()`／`get_system_timestamp_us()`／`get_index()`／`get_data()`／`get_data_size()`、`DepthFrame.get_depth_scale()`、IMU 回呼收到 FrameSet：`get_accel_frame()`／`get_gyro_frame()` → `get_x/y/z()`、`Device.timer_sync_with_host()`、`is_global_timestamp_supported()`、`enable_global_timestamp(True)`、`get_available_preset_list()`（`len`、`[i]`）、`get_current_preset_name()`、`load_preset(name)`、`is_property_supported(pid, OBPermissionType.PERMISSION_READ_WRITE)`、`get_int_property_range(pid)`（`.min .max .step .default_value .current`）、`set_int_property`、`get_int_property`、`OBPropertyID.OB_PROP_COLOR_AE_MAX_EXPOSURE_INT`、`DeviceInfo.get_name()/get_serial_number()/get_firmware_version()/get_connection_type()/get_pid()`、`get_version()`。

- [ ] **Step 1: 寫失敗的測試**

`scan/tests/test_orbbec.py`：

```python
from types import SimpleNamespace

import numpy as np
import pytest

from scan import orbbec
from scan.calib import Distortion
from scan.frames import CameraError
from scan.orbbec import to_distortion, to_extrinsic, to_intrinsics, translation_m


def test_translation_m_converts_millimetres():
    assert translation_m([15.0, 0.0, 0.0]) == pytest.approx((0.015, 0.0, 0.0))
    assert translation_m([0.015, 0.0, 0.0]) == pytest.approx((0.015, 0.0, 0.0))


def test_to_extrinsic():
    e = SimpleNamespace(rot=np.eye(3, dtype=np.float32).ravel(), transform=np.array([-15.0, 0.2, 0.1], np.float32))
    x = to_extrinsic(e)
    assert x.rotation == (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
    assert x.translation == pytest.approx((-0.015, 0.0002, 0.0001))


def test_to_intrinsics():
    i = to_intrinsics(SimpleNamespace(width=1280, height=720, fx=690.5, fy=690.1, cx=640.2, cy=360.3))
    assert (i.width, i.height, i.fx) == (1280, 720, 690.5)


def _dist(name, **k):
    base = dict(k1=0.0, k2=0.0, k3=0.0, k4=0.0, k5=0.0, k6=0.0, p1=0.0, p2=0.0)
    base.update(k)
    return SimpleNamespace(model=SimpleNamespace(name=name), **base)


def test_to_distortion_models():
    assert to_distortion(_dist("NONE")) == Distortion()
    bc = to_distortion(_dist("BROWN_CONRADY", k1=0.1, k2=-0.2, k3=0.03, p1=0.001, p2=0.002))
    assert bc == Distortion("brown_conrady", (0.1, -0.2, 0.001, 0.002, 0.03, 0.0, 0.0, 0.0))
    kb = to_distortion(_dist("KANNALA_BRANDT4", k1=0.1, k2=0.2, k3=0.3, k4=0.4))
    assert kb == Distortion("kannala_brandt4", (0.1, 0.2, 0.3, 0.4))


def test_camera_without_sdk_raises(monkeypatch):
    monkeypatch.setattr(orbbec, "ob", None)
    with pytest.raises(CameraError):
        orbbec.OrbbecCamera()
```

`scan/tests/test_doctor.py`：

```python
import json

from scan.cli import main
from scan.doctor import CheckFailed, run_checks


def _ok(ctx):
    return "fine"


def _boom(ctx):
    raise CheckFailed("壞了")


def test_run_checks_skips_after_first_fail():
    out = []
    ok = run_checks([("a", _ok), ("b", _boom), ("c", _ok)], ctx=None, echo=out.append)
    assert not ok
    assert out == ["[PASS] a：fine", "[FAIL] b：壞了", "[SKIP] c"]


def test_run_checks_reports_unexpected_exceptions():
    out = []

    def crash(ctx):
        raise KeyError("x")

    assert not run_checks([("a", crash)], ctx=None, echo=out.append)
    assert out[0].startswith("[FAIL] a：KeyError")


def test_doctor_fake_end_to_end(tiny_tum, tmp_path, capsys):
    rc = main(["doctor", "--fake", str(tiny_tum), "--out", str(tmp_path), "--seconds", "2", "--write-test-mb", "8"])
    assert rc == 0
    assert (tmp_path / "doctor.png").exists()
    report = json.loads((tmp_path / "device.json").read_text())
    assert report["stream"]["frames"] == 3
    assert "全部通過" in capsys.readouterr().out
```

- [ ] **Step 2: 跑測試，確認失敗**

Run: `cd scan && uv run pytest tests/test_orbbec.py tests/test_doctor.py -q`
Expected: FAIL（`No module named 'scan.orbbec'`）

- [ ] **Step 3: 實作 `scan/src/scan/orbbec.py`**

```python
"""真相機：Orbbec Gemini 336L（pyorbbecsdk2）。color 存 MJPG 原檔、depth 轉毫米、IMU 另開 pipeline。macOS 要 root。"""

from __future__ import annotations

import os
import sys
import threading
import time

import numpy as np

from scan.calib import Calib, CameraCalib, Distortion, Extrinsic, Intrinsics
from scan.frames import CameraError, DeviceInfo, FrameBundle, ImuSample, Stamp

try:
    import pyorbbecsdk as ob
except ImportError:  # 沒裝 SDK 時其他子指令照常可用
    ob = None

SUDO_HINT = "macOS 的 UVCAssistant 會佔住相機，要用 root 執行：sudo scan/.venv/bin/scan …（不要用 sudo uv run）"
BUSY_HINT = "確認沒有別的程式開著相機：RTAB-Map、風阻遊戲、閃身步、OrbbecViewer"
IMU_BUFFER_MAX = 20000


def needs_sudo() -> bool:
    return sys.platform == "darwin" and os.geteuid() != 0


def hint() -> str:
    return f"（{SUDO_HINT}）" if needs_sudo() else f"（{BUSY_HINT}）"


def translation_m(t) -> tuple[float, float, float]:
    """SDK 外參平移的單位是毫米。保險起見：長度 > 1 就當毫米（相機內感測器間距不可能超過 1 m）。"""
    v = np.asarray(t, dtype=np.float64).reshape(3)
    if np.linalg.norm(v) > 1.0:
        v = v / 1000.0
    return (float(v[0]), float(v[1]), float(v[2]))


def to_extrinsic(e) -> Extrinsic:
    rot = np.asarray(e.rot, dtype=np.float64).reshape(9)
    return Extrinsic(tuple(float(x) for x in rot), translation_m(e.transform))


def to_intrinsics(i) -> Intrinsics:
    return Intrinsics(int(i.width), int(i.height), float(i.fx), float(i.fy), float(i.cx), float(i.cy))


def to_distortion(d) -> Distortion:
    name = getattr(d.model, "name", str(d.model))
    if name == "NONE":
        return Distortion()
    if name == "KANNALA_BRANDT4":
        return Distortion("kannala_brandt4", tuple(float(x) for x in (d.k1, d.k2, d.k3, d.k4)))
    return Distortion("brown_conrady", tuple(float(x) for x in (d.k1, d.k2, d.p1, d.p2, d.k3, d.k4, d.k5, d.k6)))


def describe(profile) -> str:
    v = profile.as_video_stream_profile()
    fmt = v.get_format()
    return f"{v.get_width()}x{v.get_height()} {getattr(fmt, 'name', fmt)} @{v.get_fps()}"


def video_profiles(profile_list) -> list[str]:
    out = []
    for i in range(len(profile_list)):
        try:
            out.append(describe(profile_list[i]))
        except Exception:
            continue
    return out


def pick_profile(profile_list, width: int, height: int, formats, fps: int):
    for fmt in formats:
        try:
            return profile_list.get_video_stream_profile(width, height, fmt, fps)
        except Exception:
            continue
    raise CameraError(f"找不到 {width}x{height}@{fps} 的 profile；裝置提供：{', '.join(video_profiles(profile_list))}")


def stamp(frame) -> Stamp:
    try:
        g = int(frame.get_global_timestamp_us())
    except Exception:
        g = 0
    return Stamp(int(frame.get_timestamp_us()), g, int(frame.get_system_timestamp_us()))


def _ae_pid():
    return ob.OBPropertyID.OB_PROP_COLOR_AE_MAX_EXPOSURE_INT


def color_ae_max(device) -> dict:
    pid = _ae_pid()
    if not device.is_property_supported(pid, ob.OBPermissionType.PERMISSION_READ):
        return {"supported": False}
    r = device.get_int_property_range(pid)
    return {"supported": True, "default": r.default_value, "min": r.min, "max": r.max, "now": device.get_int_property(pid)}


def set_color_ae_max(device, ratio: float) -> dict:
    """彩色自動曝光上限設成「預設值 × ratio」。單位因裝置而異，所以只用比例。"""
    pid = _ae_pid()
    if not device.is_property_supported(pid, ob.OBPermissionType.PERMISSION_READ_WRITE):
        return {"supported": False}
    r = device.get_int_property_range(pid)
    value = int(min(r.max, max(r.min, round(r.default_value * ratio))))
    device.set_int_property(pid, value)
    return {**color_ae_max(device), "set": value}


def presets(device) -> dict:
    try:
        lst = device.get_available_preset_list()
        return {"available": [lst[i] for i in range(len(lst))], "current": device.get_current_preset_name()}
    except Exception as e:
        return {"error": str(e)}


class OrbbecCamera:
    def __init__(self, color=(1280, 720, 30), depth=(848, 480, 30), imu=True, ae_max_ratio=None, preset=None):
        if ob is None:
            raise CameraError("pyorbbecsdk2 沒裝：cd scan && uv sync")
        self.color_req, self.depth_req, self.imu = color, depth, imu
        self.ae_max_ratio, self.preset = ae_max_ratio, preset
        self.finished = False
        self._pipeline = None
        self._imu_pipeline = None
        self._imu_lock = threading.Lock()
        self._accel: list[ImuSample] = []
        self._gyro: list[ImuSample] = []
        self._imu_profiles: dict = {}

    def open(self) -> tuple[Calib, DeviceInfo, dict]:
        try:
            self._pipeline = ob.Pipeline()
            dev = self._pipeline.get_device()
        except Exception as e:
            raise CameraError(f"找不到相機或開不起來：{e}{hint()}") from e
        settings: dict = {}
        try:
            dev.timer_sync_with_host()
        except Exception:
            pass
        try:
            if dev.is_global_timestamp_supported():
                dev.enable_global_timestamp(True)
                settings["global_timestamp"] = True
        except Exception as e:
            settings["global_timestamp"] = f"失敗：{e}"
        if self.preset:
            dev.load_preset(self.preset)
        settings["preset"] = presets(dev)
        settings["color_ae_max"] = set_color_ae_max(dev, self.ae_max_ratio) if self.ae_max_ratio else color_ae_max(dev)

        cw, ch, cfps = self.color_req
        dw, dh, dfps = self.depth_req
        color_p = pick_profile(self._pipeline.get_stream_profile_list(ob.OBSensorType.COLOR_SENSOR), cw, ch, (ob.OBFormat.MJPG,), cfps)
        depth_p = pick_profile(self._pipeline.get_stream_profile_list(ob.OBSensorType.DEPTH_SENSOR), dw, dh, (ob.OBFormat.Y16,), dfps)
        config = ob.Config()
        config.enable_stream(color_p)
        config.enable_stream(depth_p)
        config.set_frame_aggregate_output_mode(ob.OBFrameAggregateOutputMode.FULL_FRAME_REQUIRE)
        try:
            self._pipeline.start(config)
        except Exception as e:
            raise CameraError(f"串流開不起來：{e}{hint()}") from e

        accel_ext = gyro_ext = None
        if self.imu:
            accel_ext, gyro_ext = self._start_imu(dev, color_p, settings)
        cv, dv = color_p.as_video_stream_profile(), depth_p.as_video_stream_profile()
        calib = Calib(
            color=CameraCalib(to_intrinsics(cv.get_intrinsic()), to_distortion(cv.get_distortion())),
            depth=CameraCalib(to_intrinsics(dv.get_intrinsic()), to_distortion(dv.get_distortion())),
            depth_to_color=to_extrinsic(depth_p.get_extrinsic_to(color_p)),
            accel_to_color=accel_ext,
            gyro_to_color=gyro_ext,
        )
        settings.update(
            color=describe(color_p),
            depth=describe(depth_p),
            color_distortion_model=getattr(cv.get_distortion().model, "name", "?"),
            depth_distortion_model=getattr(dv.get_distortion().model, "name", "?"),
        )
        i = dev.get_device_info()
        info = DeviceInfo(i.get_name(), i.get_serial_number(), i.get_firmware_version(), i.get_connection_type(), ob.get_version())
        return calib, info, settings

    def _start_imu(self, dev, color_p, settings: dict):
        try:
            p = ob.Pipeline(dev)
            cfg = ob.Config()
            cfg.enable_accel_stream()
            cfg.enable_gyro_stream()
            p.start(cfg, self._on_imu)
            self._imu_pipeline = p
        except Exception as e:
            settings["imu"] = f"開不起來：{e}"
            return None, None
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and len(self._imu_profiles) < 2:
            time.sleep(0.02)
        try:
            accel = to_extrinsic(self._imu_profiles["accel"].get_extrinsic_to(color_p))
            gyro = to_extrinsic(self._imu_profiles["gyro"].get_extrinsic_to(color_p))
        except Exception as e:
            settings["imu"] = f"有開但拿不到外參：{e}"
            return None, None
        settings["imu"] = "ok"
        return accel, gyro

    def _on_imu(self, frames) -> None:
        if frames is None:
            return
        try:
            fs = frames if hasattr(frames, "get_accel_frame") else frames.as_frame_set()
            pairs = (("accel", fs.get_accel_frame(), self._accel), ("gyro", fs.get_gyro_frame(), self._gyro))
        except Exception:
            return
        with self._imu_lock:
            for kind, f, buf in pairs:
                if f is None:
                    continue
                if kind not in self._imu_profiles:
                    self._imu_profiles[kind] = f.get_stream_profile()
                try:
                    g = int(f.get_global_timestamp_us())
                except Exception:
                    g = 0
                buf.append(ImuSample(int(f.get_timestamp_us()), g, float(f.get_x()), float(f.get_y()), float(f.get_z())))
                if len(buf) > IMU_BUFFER_MAX:
                    del buf[: IMU_BUFFER_MAX // 2]

    def read(self, timeout_ms: int) -> FrameBundle | None:
        try:
            frames = self._pipeline.wait_for_frames(timeout_ms)
        except Exception as e:
            raise CameraError(f"讀取失敗：{e}") from e
        if frames is None:
            return None
        color, depth = frames.get_color_frame(), frames.get_depth_frame()
        if color is None or depth is None or color.get_format() != ob.OBFormat.MJPG:
            return None
        jpeg = bytes(color.get_data()[: color.get_data_size()])
        w, h = depth.get_width(), depth.get_height()
        raw = np.frombuffer(depth.get_data(), dtype=np.uint16)[: w * h].reshape(h, w)
        scale = float(depth.get_depth_scale())
        depth_mm = raw.copy() if scale == 1.0 else np.clip(np.round(raw * scale), 0, 65535).astype(np.uint16)
        return FrameBundle(int(color.get_index()), jpeg, depth_mm, stamp(color), stamp(depth))

    def drain_imu(self) -> tuple[list[ImuSample], list[ImuSample]]:
        with self._imu_lock:
            accel, gyro = self._accel, self._gyro
            self._accel, self._gyro = [], []
        return accel, gyro

    def close(self) -> None:
        for p in (self._imu_pipeline, self._pipeline):
            if p is not None:
                try:
                    p.stop()
                except Exception:
                    pass
        self._imu_pipeline = self._pipeline = None
```

- [ ] **Step 4: 實作 `scan/src/scan/doctor.py`（取代 stub）**

```python
"""scan doctor：出發前相機自檢。逐項 [PASS]/[FAIL]，第一個 FAIL 之後都 [SKIP]。"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from scan.d2c import DepthAligner, undistort, undistort_maps
from scan.frames import FrameBundle
from scan.health import _run, parse_pmset_batt
from scan.owner import chown_back
from scan.paths import DATA
from scan.preview import depth_colormap


class CheckFailed(Exception):
    pass


@dataclass
class Ctx:
    out: Path
    fake: Path | None
    seconds: float = 10.0
    write_test_mb: int = 256
    report: dict = field(default_factory=dict)
    cam: object | None = None
    calib: object | None = None
    last: FrameBundle | None = None


def run_checks(checks, ctx, echo=print) -> bool:
    failed = False
    for name, fn in checks:
        if failed:
            echo(f"[SKIP] {name}")
            continue
        try:
            echo(f"[PASS] {name}：{fn(ctx)}")
        except CheckFailed as e:
            echo(f"[FAIL] {name}：{e}")
            failed = True
        except Exception as e:
            echo(f"[FAIL] {name}：{type(e).__name__}: {e}")
            failed = True
    return not failed


def check_sdk(ctx: Ctx) -> str:
    from scan import orbbec

    if orbbec.ob is None:
        raise CheckFailed("pyorbbecsdk2 沒裝：cd scan && uv sync")
    if orbbec.needs_sudo():
        raise CheckFailed(f"沒有用 root 執行。{orbbec.SUDO_HINT}")
    ctx.report["sdk"] = orbbec.ob.get_version()
    return f"SDK {ctx.report['sdk']}，root 執行"


def _firmware_tuple(s: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", s)[:3])


def check_device(ctx: Ctx) -> str:
    from scan import orbbec

    ob = orbbec.ob
    try:
        p = ob.Pipeline()
        dev = p.get_device()
    except Exception as e:
        raise CheckFailed(f"找不到相機：{e}（換 USB3 線或孔、剛插上等 30 秒、{orbbec.BUSY_HINT}）")
    i = dev.get_device_info()
    d = {
        "name": i.get_name(),
        "serial": i.get_serial_number(),
        "firmware": i.get_firmware_version(),
        "connection": i.get_connection_type(),
        "pid": hex(i.get_pid()),
    }
    color_list = p.get_stream_profile_list(ob.OBSensorType.COLOR_SENSOR)
    depth_list = p.get_stream_profile_list(ob.OBSensorType.DEPTH_SENSOR)
    hw = {}
    for fmt in (ob.OBFormat.RGB, ob.OBFormat.MJPG, ob.OBFormat.YUYV):
        try:
            cp = color_list.get_video_stream_profile(640, 480, fmt, 30)
            hw[fmt.name] = orbbec.video_profiles(p.get_d2c_depth_profile_list(cp, ob.OBAlignMode.HW_MODE))
        except Exception as e:
            hw[fmt.name] = f"沒有：{e}"
    ctx.report.update(
        device=d,
        profiles={"color": orbbec.video_profiles(color_list), "depth": orbbec.video_profiles(depth_list)},
        hw_d2c_color_640x480=hw,
        presets=orbbec.presets(dev),
        color_ae_max=orbbec.color_ae_max(dev),
    )
    del p, dev
    if not d["connection"].upper().startswith("USB3"):
        raise CheckFailed(f"連線是 {d['connection']}，要 USB3（換線或換孔）")
    note = "（韌體低於 1.2.20，建議更新）" if _firmware_tuple(d["firmware"]) < (1, 2, 20) else ""
    return f"{d['name']}，序號 {d['serial']}，韌體 {d['firmware']}{note}，{d['connection']}"


def check_stream(ctx: Ctx) -> str:
    if ctx.fake:
        from scan.fakecam import FakeCamera

        cam = FakeCamera(ctx.fake, speed=1.0)
    else:
        from scan.orbbec import OrbbecCamera

        cam = OrbbecCamera()
    ctx.cam = cam
    ctx.calib, _info, settings = cam.open()
    ctx.report["stream_settings"] = settings
    t0 = time.monotonic()
    n = accel = gyro = backwards = 0
    prev = None
    gaps_ms = []
    while time.monotonic() - t0 < ctx.seconds:
        b = cam.read(500)
        a, g = cam.drain_imu()
        accel, gyro = accel + len(a), gyro + len(g)
        if b is None:
            if cam.finished:
                break
            continue
        n += 1
        ctx.last = b
        if prev is not None and b.color.dev_us <= prev:
            backwards += 1
        prev = b.color.dev_us
        gaps_ms.append(abs(b.color.dev_us - b.depth.dev_us) / 1000)
    elapsed = max(time.monotonic() - t0, 1e-6)
    fps = n / elapsed
    ctx.report["stream"] = {
        "frames": n,
        "seconds": round(elapsed, 2),
        "fps": round(fps, 2),
        "accel_hz": round(accel / elapsed, 1),
        "gyro_hz": round(gyro / elapsed, 1),
        "color_depth_gap_ms_median": float(np.median(gaps_ms)) if gaps_ms else None,
        "timestamp_backwards": backwards,
    }
    if n == 0:
        raise CheckFailed(f"{ctx.seconds:.0f} 秒內沒拿到任何完整幀")
    if backwards:
        raise CheckFailed(f"時間戳倒退 {backwards} 次")
    if not ctx.fake and fps < 25:
        raise CheckFailed(f"只有 {fps:.1f} fps（USB2？CPU 太忙？）")
    if not ctx.fake and gyro / elapsed < 50:
        raise CheckFailed(f"IMU 只有 {gyro / elapsed:.0f} Hz（{settings.get('imu')}）")
    s = ctx.report["stream"]
    return f"{s['fps']} fps，IMU {s['accel_hz']}/{s['gyro_hz']} Hz，color/depth 時間差中位數 {s['color_depth_gap_ms_median']:.1f} ms"


def check_calib(ctx: Ctx) -> str:
    c = ctx.calib
    ctx.report["calib"] = c.to_dict()
    t_mm = float(np.linalg.norm(c.depth_to_color.t) * 1000)
    if not ctx.fake and not 5 <= t_mm <= 100:
        raise CheckFailed(f"depth→color 平移 {t_mm:.1f} mm 不合理（應在 5–100 mm）")
    if not ctx.fake and (c.accel_to_color is None or c.gyro_to_color is None):
        raise CheckFailed("拿不到 IMU 外參")
    ci = c.color.intrinsics
    fov = 2 * math.degrees(math.atan(ci.width / 2 / ci.fx))
    return f"color {ci.width}x{ci.height}、fx {ci.fx:.1f}（水平 FOV {fov:.0f}°、畸變 {c.color.distortion.model}），depth→color 平移 {t_mm:.1f} mm"


def check_disk(ctx: Ctx) -> str:
    ctx.out.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(ctx.out).free / 1e9
    path = ctx.out / "write-test.bin"
    chunk = os.urandom(1 << 20)
    t0 = time.monotonic()
    with path.open("wb") as f:
        for _ in range(ctx.write_test_mb):
            f.write(chunk)
        f.flush()
        os.fsync(f.fileno())
    mbps = ctx.write_test_mb / max(time.monotonic() - t0, 1e-6)
    path.unlink()
    battery = parse_pmset_batt(_run(["pmset", "-g", "batt"]))
    ctx.report["disk"] = {"free_gb": round(free, 1), "write_mb_s": round(mbps), "battery": battery}
    if free < 50:
        raise CheckFailed(f"磁碟只剩 {free:.0f} GB（備援錄影一小時約 40–60 GB）")
    if mbps < 50:
        raise CheckFailed(f"寫入只有 {mbps:.0f} MB/s")
    return f"剩 {free:.0f} GB，寫入 {mbps:.0f} MB/s，電量 {battery or '?'}"


def check_snapshot(ctx: Ctx) -> str:
    b, c = ctx.last, ctx.calib
    bgr = cv2.imdecode(np.frombuffer(b.color_jpeg, np.uint8), cv2.IMREAD_COLOR)
    bgr = undistort(bgr, undistort_maps(c.color.intrinsics, c.color.distortion))
    aligned = DepthAligner(c.depth, c.depth_to_color, c.color.intrinsics)(b.depth_mm)
    overlay = cv2.addWeighted(bgr, 0.5, depth_colormap(aligned), 0.5, 0)
    cv2.imwrite(str(ctx.out / "doctor.png"), overlay)
    (ctx.out / "device.json").write_text(json.dumps(ctx.report, indent=2, ensure_ascii=False, default=str))
    valid = np.count_nonzero(aligned) / aligned.size
    return f"已存 doctor.png（對齊後有效深度 {valid:.0%}，請看彩色與深度邊緣有沒有對齊）與 device.json"


REAL_CHECKS = [
    ("SDK 與權限", check_sdk),
    ("找到相機", check_device),
    ("串流", check_stream),
    ("校正參數", check_calib),
    ("磁碟與電量", check_disk),
    ("快照與裝置報告", check_snapshot),
]
FAKE_CHECKS = [
    ("串流", check_stream),
    ("校正參數", check_calib),
    ("磁碟與電量", check_disk),
    ("快照與裝置報告", check_snapshot),
]


def add_parser(sub) -> None:
    p = sub.add_parser("doctor", help="出發前相機自檢（Orbbec 要 sudo）")
    p.add_argument("--fake", type=Path, help="用 TUM 資料夾模擬相機（測試用）")
    p.add_argument("--out", type=Path, default=DATA / "doctor", help="報告輸出資料夾（預設 data/doctor）")
    p.add_argument("--seconds", type=float, default=10.0, help="串流測幾秒")
    p.add_argument("--write-test-mb", type=int, default=256, help="磁碟寫入測試大小")
    p.set_defaults(run=run)


def run(args) -> int:
    ctx = Ctx(out=args.out, fake=args.fake, seconds=args.seconds, write_test_mb=args.write_test_mb)
    ctx.out.mkdir(parents=True, exist_ok=True)
    try:
        ok = run_checks(FAKE_CHECKS if args.fake else REAL_CHECKS, ctx)
    finally:
        if ctx.cam is not None:
            ctx.cam.close()
        chown_back(ctx.out)
    print("全部通過，可以出發。" if ok else "有項目沒過：照上面的訊息處理後再跑一次。")
    return 0 if ok else 1
```

- [ ] **Step 5: 實作 `scan/src/scan/camset.py`（取代 stub）**

```python
"""scan camset：設定彩色曝光上限、depth preset 後離開。設定會不會保留給下一個開相機的程式（例如 RTAB-Map），要用 doctor 實測。"""

from __future__ import annotations


def add_parser(sub) -> None:
    p = sub.add_parser("camset", help="設定相機曝光上限與 depth preset（要 sudo）")
    p.add_argument("--ae-max-ratio", type=float, help="彩色自動曝光上限 = 預設 × 比例，例如 0.3")
    p.add_argument("--preset", help="depth preset 名稱，例如 Default、High Accuracy")
    p.set_defaults(run=run)


def run(args) -> int:
    from scan import orbbec

    if orbbec.ob is None:
        print("pyorbbecsdk2 沒裝：cd scan && uv sync")
        return 2
    try:
        p = orbbec.ob.Pipeline()
        dev = p.get_device()
    except Exception as e:
        print(f"找不到相機：{e}{orbbec.hint()}")
        return 2
    if args.preset:
        dev.load_preset(args.preset)
    if args.ae_max_ratio:
        print("已設定曝光上限：", orbbec.set_color_ae_max(dev, args.ae_max_ratio))
    print("曝光上限：", orbbec.color_ae_max(dev))
    print("depth preset：", orbbec.presets(dev))
    return 0
```

- [ ] **Step 6: 跑測試，確認通過**

Run: `cd scan && uv run pytest -q`
Expected: 全部 PASS（真相機路徑要週一才能測，見 Task 12 的週一清單）

- [ ] **Step 7: Commit**

```bash
git add scan/src/scan/orbbec.py scan/src/scan/doctor.py scan/src/scan/camset.py scan/tests/test_orbbec.py scan/tests/test_doctor.py
git commit -m "feat(scan): Orbbec 相機、doctor 自檢、camset 曝光與 preset 設定"
```

---

### Task 8: scan convert（備援資料 → RTAB-Map 輸入）

**Files:**
- Modify: `scan/src/scan/convert.py`（取代 stub）
- Test: `scan/tests/test_convert.py`

**Interfaces:**
- Consumes: `SegmentReader`、`FrameRow`、`DepthAligner`、`undistort_maps`、`undistort`、`Intrinsics`、`DATA`。
- Produces:
  - `stamp_name(row: FrameRow) -> str`：`"<秒>.<微秒 6 位>"`，用 `color_global_us`，為 0 時用 `color_dev_us`。
  - `calibration_yaml(intr: Intrinsics, name="rgb") -> str`：RTAB-Map CameraModel 格式（畸變係數全 0，因為輸出影像已去畸變）。
  - `convert(seg_dir, out_dir, size=(640, 360), every=1, progress=print) -> int`：輸出 `rgb_sync/<stamp>.jpg`、`depth_sync/<stamp>.png`、`calibration.yaml`，並把 `accel.csv`、`gyro.csv`、`meta.json`、`calib.json` 複製成 `raw_*.{csv,json}`。回傳幀數。`out_dir` 已存在且非空 → `FileExistsError`。
  - CLI：`scan convert SEG [--out DIR] [--size 640x360] [--every N]`，預設輸出 `data/rtabmap_in/<SEG 資料夾名>`。

- [ ] **Step 1: 寫失敗的測試**

`scan/tests/test_convert.py`：

```python
from datetime import datetime

import cv2
import numpy as np
import pytest

from scan.calib import Intrinsics
from scan.cli import main
from scan.convert import calibration_yaml, convert, stamp_name
from scan.rawfmt import FrameRow, SegmentWriter


@pytest.fixture
def raw_segment(tmp_path, small_calib):
    w = SegmentWriter(tmp_path / "raw", "conv", small_calib, {}, now=datetime(2026, 10, 19, 9, 0, 0))
    for i in range(3):
        ok, jpg = cv2.imencode(".jpg", np.full((48, 64, 3), 100 + i, np.uint8))
        depth = np.full((48, 64), 2000, np.uint16)
        w.write_frame(FrameRow(i, 5_000_000 + i * 33_000, 5_000_000 + i * 33_000, 1_700_000_000_000_000 + i * 33_333, 0, 0), jpg.tobytes(), depth)
    w.write_imu("accel", [])
    w.close({"frames": 3})
    return w.path


def test_stamp_name_prefers_global():
    assert stamp_name(FrameRow(0, 5_000_001, 0, 1_700_000_000_123_456, 0, 0)) == "1700000000.123456"
    assert stamp_name(FrameRow(0, 5_000_001, 0, 0, 0, 0)) == "5.000001"


def test_calibration_yaml_contents():
    y = calibration_yaml(Intrinsics(640, 360, 345.0, 346.0, 319.5, 179.5))
    assert y.startswith("%YAML:1.0\n---\n")
    assert "image_width: 640\n" in y and "image_height: 360\n" in y
    assert "data: [ 345, 0, 319.5, 0, 346, 179.5, 0, 0, 1 ]" in y
    assert "distortion_model: plumb_bob" in y
    assert "local_transform:" in y


def test_convert_outputs_pairs(raw_segment, tmp_path):
    out = tmp_path / "rtabmap_in"
    n = convert(raw_segment, out, size=(32, 24), progress=lambda *_: None)
    assert n == 3
    rgb = sorted(p.name for p in (out / "rgb_sync").iterdir())
    depth = sorted(p.name for p in (out / "depth_sync").iterdir())
    assert rgb == ["1700000000.000000.jpg", "1700000000.033333.jpg", "1700000000.066666.jpg"]
    assert [d.replace(".png", ".jpg") for d in depth] == rgb
    d = cv2.imread(str(out / "depth_sync" / depth[0]), cv2.IMREAD_UNCHANGED)
    assert d.dtype == np.uint16 and d.shape == (24, 32)
    assert np.count_nonzero(d) / d.size > 0.9
    assert abs(int(np.median(d[d > 0])) - 2000) <= 1
    assert cv2.imread(str(out / "rgb_sync" / rgb[0])).shape == (24, 32, 3)
    assert "image_width: 32" in (out / "calibration.yaml").read_text()
    assert (out / "raw_accel.csv").exists() and (out / "raw_calib.json").exists()


def test_convert_refuses_non_empty_output(raw_segment, tmp_path):
    out = tmp_path / "busy"
    out.mkdir()
    (out / "x").write_text("x")
    with pytest.raises(FileExistsError):
        convert(raw_segment, out, size=(32, 24))


def test_cli_convert(raw_segment, tmp_path):
    out = tmp_path / "cli_out"
    assert main(["convert", str(raw_segment), "--out", str(out), "--size", "32x24", "--every", "2"]) == 0
    assert len(list((out / "rgb_sync").iterdir())) == 2
```

- [ ] **Step 2: 跑測試，確認失敗**

Run: `cd scan && uv run pytest tests/test_convert.py -q`
Expected: FAIL（`cannot import name 'calibration_yaml'`）

- [ ] **Step 3: 實作**

`scan/src/scan/convert.py`：

```python
"""scan convert：備援原始資料 → RTAB-Map 的 RGB-D 影像輸入（rgb_sync/、depth_sync/、calibration.yaml）。

color 先去畸變再縮到輸出尺寸；depth 用軟體 D2C 對齊到去畸變後的 color。所以 calibration.yaml 的畸變係數是 0。
"""

from __future__ import annotations

import shutil
from pathlib import Path

import cv2

from scan.calib import Intrinsics
from scan.d2c import DepthAligner, undistort, undistort_maps
from scan.paths import DATA
from scan.rawfmt import FrameRow, SegmentReader

# base_link（x 前、y 左、z 上）→ 相機光學座標（x 右、y 下、z 前）
OPTICAL_LOCAL_TRANSFORM = (0, 0, 1, 0, -1, 0, 0, 0, 0, -1, 0, 0)


def stamp_name(row: FrameRow) -> str:
    us = row.color_global_us or row.color_dev_us
    return f"{us // 1_000_000}.{us % 1_000_000:06d}"


def _num(x: float) -> str:
    return f"{x:.10g}"


def _mat(rows: int, cols: int, data) -> str:
    return f"   rows: {rows}\n   cols: {cols}\n   data: [ {', '.join(_num(v) for v in data)} ]\n"


def calibration_yaml(intr: Intrinsics, name: str = "rgb") -> str:
    k = (intr.fx, 0, intr.cx, 0, intr.fy, intr.cy, 0, 0, 1)
    p = (intr.fx, 0, intr.cx, 0, 0, intr.fy, intr.cy, 0, 0, 0, 1, 0)
    return (
        "%YAML:1.0\n---\n"
        f"camera_name: {name}\n"
        f"image_width: {intr.width}\n"
        f"image_height: {intr.height}\n"
        "camera_matrix:\n" + _mat(3, 3, k)
        + "distortion_coefficients:\n" + _mat(1, 5, (0, 0, 0, 0, 0))
        + "distortion_model: plumb_bob\n"
        + "rectification_matrix:\n" + _mat(3, 3, (1, 0, 0, 0, 1, 0, 0, 0, 1))
        + "projection_matrix:\n" + _mat(3, 4, p)
        + "local_transform:\n" + _mat(3, 4, OPTICAL_LOCAL_TRANSFORM)
    )


def convert(seg_dir: Path, out_dir: Path, size=(640, 360), every: int = 1, progress=print) -> int:
    seg_dir, out_dir = Path(seg_dir), Path(out_dir)
    r = SegmentReader(seg_dir)
    if not r.frames:
        raise ValueError(f"{seg_dir} 沒有任何幀")
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"{out_dir} 已存在且不是空的")
    rgb_dir, depth_dir = out_dir / "rgb_sync", out_dir / "depth_sync"
    rgb_dir.mkdir(parents=True)
    depth_dir.mkdir()
    color = r.calib.color.intrinsics
    out_intr = color.scaled(*size)
    maps = undistort_maps(color, r.calib.color.distortion)
    aligner = DepthAligner(r.calib.depth, r.calib.depth_to_color, out_intr)
    frames = r.frames[::every]
    n = 0
    for row in frames:
        name = stamp_name(row)
        if (rgb_dir / f"{name}.jpg").exists():
            progress(f"略過重複時間戳 {name}（幀 {row.idx}）")
            continue
        bgr = undistort(r.color(row.idx), maps)
        if (bgr.shape[1], bgr.shape[0]) != tuple(size):
            bgr = cv2.resize(bgr, tuple(size), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(rgb_dir / f"{name}.jpg"), bgr, [cv2.IMWRITE_JPEG_QUALITY, 95])
        cv2.imwrite(str(depth_dir / f"{name}.png"), aligner(r.depth(row.idx)))
        n += 1
        if n % 300 == 0:
            progress(f"{n}/{len(frames)}")
    (out_dir / "calibration.yaml").write_text(calibration_yaml(out_intr))
    for f in ("accel.csv", "gyro.csv", "meta.json", "calib.json"):
        if (seg_dir / f).exists():
            shutil.copy(seg_dir / f, out_dir / f"raw_{f}")
    return n


def _size(s: str) -> tuple[int, int]:
    w, h = s.lower().split("x")
    return int(w), int(h)


def add_parser(sub) -> None:
    p = sub.add_parser("convert", help="備援資料轉成 RTAB-Map 輸入")
    p.add_argument("segment", type=Path, help="data/raw/ 底下的一段")
    p.add_argument("--out", type=Path, help="輸出資料夾（預設 data/rtabmap_in/<段>）")
    p.add_argument("--size", type=_size, default=(640, 360), help="輸出解析度，預設 640x360")
    p.add_argument("--every", type=int, default=1, help="每 N 幀取 1 幀")
    p.set_defaults(run=run)


def run(args) -> int:
    out = args.out or DATA / "rtabmap_in" / args.segment.name
    n = convert(args.segment, out, size=args.size, every=args.every)
    print(f"完成：{n} 幀 → {out}")
    return 0
```

- [ ] **Step 4: 跑測試，確認通過**

Run: `cd scan && uv run pytest -q`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add scan/src/scan/convert.py scan/tests/test_convert.py
git commit -m "feat(scan): scan convert 備援資料轉 RTAB-Map 輸入"
```

---
### Task 9: RTAB-Map 參數、命令列包裝、軌跡誤差、現場啟動腳本

**Files:**
- Create: `rtabmap/params.toml`、`rtabmap/README.md`、`scan/src/scan/ate.py`、`scripts/start.sh`、`start.command`、`doctor.command`、`record.command`
- Modify: `scan/src/scan/rtab.py`（取代 stub）
- Test: `scan/tests/test_rtab.py`、`scan/tests/test_ate.py`

**RTAB-Map 0.23.8 確切事實（已從原始碼核對，不要改名）：**
- GUI 主程式 `/Applications/RTABMap.app/Contents/MacOS/RTABMap` 不能帶 ini；設定固定在 `$HOME/.rtabmap/rtabmap.ini`。命令列可以帶核心參數 `--Group/Name value`。以 sudo 執行時它會依 `SUDO_UID` 還原設定檔擁有者。
- 我們用 `sudo /usr/bin/env HOME=<repo>/data/rtabmap_home …` 啟動：設定與資料留在專案裡，不動使用者原本的 RTAB-Map 設定。
- ini 的 `[Camera]` 段：`type=0`（RGB-D）、`rgbd\driver`（Orbbec SDK = 12、RGB-D Images = 7）、`device`、`imgRate`（0 = 最高 fps）、`localTransform`、`calibrationName`、`OrbbecSDK\color_width`、`OrbbecSDK\color_height`、`OrbbecSDK\depth_width`、`OrbbecSDK\depth_height`、`OrbbecSDK\rectify_color`、`OrbbecSDK\enable_imu`、`OrbbecSDK\depth_mm`、`IMU\strategy`（**必須 ≥1**，否則 odometry 丟掉 IMU；2 = Complementary）、`IMU\base_frame_conversion`、`IMU\publish_inter_imu`、`RGBDImages\path_rgb`、`RGBDImages\path_depth`、`RGBDImages\scale`、`Images\filenames_as_stamps`。
- 存所有幀：`Rtabmap/CreateIntermediateNodes=true`＋`Mem/IntermediateNodeDataKept=true`；`Rtabmap/ImageBufferSize` 預設 1（落後就丟幀），設 30。`rtabmap-reprocess -odom` 時同一組參數會讓關鍵幀之間的幀變成 intermediate node。
- `rtabmap-dataRecorder [-hide] [-ram] [-debug] config.ini output.db`：用 ini 的 `[Camera]` 建相機、只錄不建圖；影像讀完會自己結束並關好 db。
- `rtabmap-reprocess [options] "in.db" "out.db"`；多個輸入寫成 `"a.db;b.db"`；`-odom` 重算 odometry；核心參數可用 `--Name value` 覆蓋。
- `rtabmap-export [options] db`（db 放最後）：`--mesh --texture --poses --texture_size 8192 --texture_count N --max_polygons N --max_range M --output NAME --output_dir DIR`；輸出 `<NAME>_mesh.obj/.mtl/*.jpg`、`<NAME>_poses.txt`（`stamp x y z qx qy qz qw id`）；座標 x 前 y 左 z 上、公尺。
- `rtabmap-rgbd_dataset` 把 TUM 內參與 depth ÷5 寫死，**不要用**。
- 命令列工具位置未確認：依序找 `/Applications/RTABMap.app/Contents/bin`、`/Applications/RTABMap.app/Contents/MacOS`、`/opt/homebrew/bin`、PATH。

**Interfaces:**
- Consumes: `DATA`、`REPO`、`chown_back`；Task 2 的 `associate`。
- Produces:
  - `scan.rtab.PARAMS_FILE`、`LIVE_HOME`、`TOOL_DIRS`、`KSRC_RGBD_IMAGES = 7`、`ToolMissing`、`find_tool(name, dirs=TOOL_DIRS) -> Path`、`load_params(path=PARAMS_FILE) -> dict`、`core_args(params, extra=None) -> list[str]`、`write_ini(path, sections)`、`images_camera(dataset) -> dict[str, str]`。
  - 子指令：`scan rtab live-ini`、`scan rtab core-args [--working-dir DIR]`（一行一個參數，給 shell 讀）、`scan rtab record-images DATASET [--out DB]`、`scan rtab reprocess IN.db... --out OUT.db [--odom]`、`scan rtab export DB [--out DIR] [--name NAME] [--max-polygons 1000000] [--texture-count 4] [--texture-size 8192] [--max-range 4.0]`、`scan rtab view DB`、`scan rtab ate ESTIMATE GROUNDTRUTH`。
  - `scan.ate.read_trajectory(path) -> list[tuple[float, np.ndarray]]`（TUM 8 欄或 RTAB-Map 9 欄）、`align_rigid(src, dst) -> (R, t)`、`ate_rmse(estimate, groundtruth, max_dt=0.02) -> tuple[float, int]`。

- [ ] **Step 1: 寫 `rtabmap/params.toml`**

```toml
# RTAB-Map 參數的單一來源（名稱與預設值出自 RTAB-Map 0.23.8 的 Parameters.h、PreferencesDialog.cpp）。
# [core]：核心參數。現場 GUI 與離線工具都以「--名稱 值」的命令列參數帶入。
# [live_camera]：現場 GUI 的相機設定，寫進 data/rtabmap_home/.rtabmap/rtabmap.ini 的 [Camera] 段。

[core]
# 關鍵幀（預設 1 Hz）之間的每一幀也建成節點並保留影像：回家才能重算 odometry。
"Rtabmap/CreateIntermediateNodes" = "true"
"Mem/IntermediateNodeDataKept" = "true"
# 處理落後時最多緩衝 30 幀（約 1 秒）。預設 1 會丟掉中間幀；0 不設上限，降頻時會吃光記憶體。
"Rtabmap/ImageBufferSize" = "30"

[live_camera]
"type" = "0"
"rgbd\\driver" = "12"
"device" = ""
"imgRate" = "0"
"localTransform" = "0 0 0 0 0 0"
# 336L 只有 color ≤ 640×480 時能用硬體 D2C（不吃 CPU）；depth 用 SDK 預設解析度。週一依 doctor 報告調整。
"OrbbecSDK\\color_width" = "640"
"OrbbecSDK\\color_height" = "480"
"OrbbecSDK\\depth_width" = "848"
"OrbbecSDK\\depth_height" = "480"
"OrbbecSDK\\rectify_color" = "false"
"OrbbecSDK\\enable_imu" = "true"
"OrbbecSDK\\depth_mm" = "true"
# 必須 ≥ 1，odometry 才會用 IMU（1 = Madgwick、2 = Complementary）。
"IMU\\strategy" = "2"
"IMU\\base_frame_conversion" = "true"
"IMU\\publish_inter_imu" = "false"
```

- [ ] **Step 2: 寫失敗的測試**

`scan/tests/test_ate.py`：

```python
import numpy as np
import pytest

from scan.ate import align_rigid, ate_rmse, read_trajectory


def _write(path, rows, extra_col=False):
    lines = ["# t x y z qx qy qz qw" + (" id" if extra_col else "")]
    for i, (t, p) in enumerate(rows):
        lines.append(f"{t:.6f} {p[0]} {p[1]} {p[2]} 0 0 0 1" + (f" {i + 1}" if extra_col else ""))
    path.write_text("\n".join(lines) + "\n")


def test_read_trajectory_tum_and_rtabmap(tmp_path):
    _write(tmp_path / "a.txt", [(1.0, (1, 2, 3))])
    _write(tmp_path / "b.txt", [(1.0, (1, 2, 3))], extra_col=True)
    for name in ("a.txt", "b.txt"):
        traj = read_trajectory(tmp_path / name)
        assert traj[0][0] == 1.0
        np.testing.assert_allclose(traj[0][1], [1, 2, 3])


def test_align_rigid_recovers_transform():
    rng = np.random.default_rng(0)
    src = rng.normal(size=(50, 3))
    a = np.radians(30)
    r = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    dst = src @ r.T + [1.0, -2.0, 0.5]
    rr, t = align_rigid(src, dst)
    np.testing.assert_allclose(rr, r, atol=1e-9)
    np.testing.assert_allclose(t, [1.0, -2.0, 0.5], atol=1e-9)


def test_ate_zero_for_rigidly_moved_copy(tmp_path):
    rng = np.random.default_rng(1)
    pts = np.cumsum(rng.normal(scale=0.05, size=(100, 3)), axis=0)
    gt = [(100.0 + i * 0.033, p) for i, p in enumerate(pts)]
    est = [(t + 0.005, p @ np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]]).T + [3, 0, 0]) for t, p in gt]
    _write(tmp_path / "gt.txt", gt)
    _write(tmp_path / "est.txt", est, extra_col=True)
    rmse, n = ate_rmse(read_trajectory(tmp_path / "est.txt"), read_trajectory(tmp_path / "gt.txt"))
    assert n == 100
    assert rmse == pytest.approx(0.0, abs=1e-9)


def test_ate_needs_overlap():
    with pytest.raises(ValueError):
        ate_rmse([(1.0, np.zeros(3))], [(9.0, np.zeros(3))])
```

`scan/tests/test_rtab.py`：

```python
import configparser
from types import SimpleNamespace

import pytest

from scan import rtab
from scan.cli import main


def test_find_tool_search_order(tmp_path, monkeypatch):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    (b / "rtabmap-export").write_text("")
    assert rtab.find_tool("rtabmap-export", dirs=(a, b)) == b / "rtabmap-export"
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    with pytest.raises(rtab.ToolMissing):
        rtab.find_tool("rtabmap-nothing", dirs=(a,))


def test_params_file_has_required_settings():
    p = rtab.load_params()
    assert p["core"]["Rtabmap/CreateIntermediateNodes"] == "true"
    assert p["core"]["Mem/IntermediateNodeDataKept"] == "true"
    cam = p["live_camera"]
    assert cam["rgbd\\driver"] == "12"
    assert int(cam["IMU\\strategy"]) >= 1
    assert cam["OrbbecSDK\\enable_imu"] == "true"


def test_core_args():
    args = rtab.core_args({"core": {"A/B": "1", "C/D": "true"}}, extra={"E/F": "x"})
    assert args == ["--A/B", "1", "--C/D", "true", "--E/F", "x"]


def test_write_ini_merges_and_preserves(tmp_path):
    ini = tmp_path / ".rtabmap" / "rtabmap.ini"
    ini.parent.mkdir()
    ini.write_text("[General]\nfoo=bar\n\n[Camera]\nimgRate=15\nkeep\\me=1\n")
    rtab.write_ini(ini, {"Camera": {"imgRate": "0", "rgbd\\driver": "12"}, "Core": {"Rtabmap\\X": "1"}})
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    cp.read(ini)
    assert cp["General"]["foo"] == "bar"
    assert cp["Camera"]["imgRate"] == "0"
    assert cp["Camera"]["keep\\me"] == "1"
    assert cp["Camera"]["rgbd\\driver"] == "12"
    assert cp["Core"]["Rtabmap\\X"] == "1"
    assert "imgRate=0" in ini.read_text()  # QSettings 格式：等號兩邊不留空白


def test_images_camera(tmp_path):
    cam = rtab.images_camera(tmp_path)
    assert cam["rgbd\\driver"] == str(rtab.KSRC_RGBD_IMAGES)
    assert cam["RGBDImages\\path_rgb"] == str(tmp_path.resolve() / "rgb_sync")
    assert cam["Images\\filenames_as_stamps"] == "true"
    assert cam["calibrationName"].endswith("calibration.yaml")


def _capture(monkeypatch):
    calls = []
    monkeypatch.setattr(rtab, "find_tool", lambda name, dirs=rtab.TOOL_DIRS: f"/bin/{name}")
    monkeypatch.setattr(rtab.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or SimpleNamespace(returncode=0))
    return calls


def test_reprocess_command(tmp_path, monkeypatch):
    calls = _capture(monkeypatch)
    a, b = tmp_path / "a.db", tmp_path / "b.db"
    a.write_text("")
    b.write_text("")
    assert main(["rtab", "reprocess", str(a), str(b), "--out", str(tmp_path / "m.db"), "--odom"]) == 0
    cmd = calls[0]
    assert cmd[0] == "/bin/rtabmap-reprocess"
    assert "-odom" in cmd
    assert cmd[-2] == f"{a};{b}" and cmd[-1] == str(tmp_path / "m.db")
    assert "--Rtabmap/CreateIntermediateNodes" in cmd


def test_export_command(tmp_path, monkeypatch):
    calls = _capture(monkeypatch)
    db = tmp_path / "office.db"
    db.write_text("")
    assert main(["rtab", "export", str(db), "--out", str(tmp_path / "exp")]) == 0
    cmd = calls[0]
    assert cmd[0] == "/bin/rtabmap-export" and cmd[-1] == str(db)
    for flag in ("--mesh", "--texture", "--poses"):
        assert flag in cmd
    assert cmd[cmd.index("--output") + 1] == "office"
    assert cmd[cmd.index("--max_polygons") + 1] == "1000000"


def test_record_images_writes_ini(tmp_path, monkeypatch):
    calls = _capture(monkeypatch)
    monkeypatch.setattr(rtab, "DATA", tmp_path / "data")
    ds = tmp_path / "seg"
    (ds / "rgb_sync").mkdir(parents=True)
    out = tmp_path / "raw.db"
    assert main(["rtab", "record-images", str(ds), "--out", str(out)]) == 0
    cmd = calls[0]
    assert cmd[:2] == ["/bin/rtabmap-dataRecorder", "-hide"] and cmd[-1] == str(out)
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    cp.read(cmd[-2])
    assert cp["Camera"]["rgbd\\driver"] == "7"


def test_core_args_cli(capsys):
    assert main(["rtab", "core-args", "--working-dir", "/tmp/wd"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[:2] == ["--Rtabmap/CreateIntermediateNodes", "true"]
    assert lines[-2:] == ["--Rtabmap/WorkingDirectory", "/tmp/wd"]
```

- [ ] **Step 3: 跑測試，確認失敗**

Run: `cd scan && uv run pytest tests/test_rtab.py tests/test_ate.py -q`
Expected: FAIL

- [ ] **Step 4: 實作 `scan/src/scan/ate.py`**

```python
"""軌跡誤差（ATE RMSE）：估計軌跡與 ground truth 依時間配對、剛體對齊後算位置誤差。用來驗證整條管線。"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from scan.tum import associate


def read_trajectory(path: Path) -> list[tuple[float, np.ndarray]]:
    out = []
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        vals = [float(x) for x in line.split()]
        if len(vals) >= 8:
            out.append((vals[0], np.array(vals[1:4])))
    return out


def align_rigid(src: np.ndarray, dst: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Kabsch：找 R、t 使 dst ≈ src @ R.T + t。"""
    cs, cd = src.mean(0), dst.mean(0)
    u, _, vt = np.linalg.svd((src - cs).T @ (dst - cd))
    d = np.sign(np.linalg.det(vt.T @ u.T))
    r = vt.T @ np.diag([1.0, 1.0, d]) @ u.T
    return r, cd - cs @ r.T


def ate_rmse(estimate, groundtruth, max_dt: float = 0.02) -> tuple[float, int]:
    pairs = associate([(t, i) for i, (t, _) in enumerate(estimate)], [(t, i) for i, (t, _) in enumerate(groundtruth)], max_dt)
    if len(pairs) < 3:
        raise ValueError(f"時間能配對的點只有 {len(pairs)} 個，無法比較")
    src = np.array([estimate[i][1] for _, i, _, _ in pairs])
    dst = np.array([groundtruth[j][1] for _, _, _, j in pairs])
    r, t = align_rigid(src, dst)
    err = np.linalg.norm(src @ r.T + t - dst, axis=1)
    return float(np.sqrt((err**2).mean())), len(pairs)
```

- [ ] **Step 5: 實作 `scan/src/scan/rtab.py`（取代 stub）**

```python
"""scan rtab：RTAB-Map 命令列工具包裝（找工具、帶參數、產生 ini）。參數單一來源是 rtabmap/params.toml。"""

from __future__ import annotations

import configparser
import shutil
import subprocess
import tomllib
from pathlib import Path

from scan.paths import DATA, REPO

PARAMS_FILE = REPO / "rtabmap" / "params.toml"
LIVE_HOME = DATA / "rtabmap_home"
TOOL_DIRS = (
    Path("/Applications/RTABMap.app/Contents/bin"),
    Path("/Applications/RTABMap.app/Contents/MacOS"),
    Path("/opt/homebrew/bin"),
)
KSRC_RGBD_IMAGES = 7


class ToolMissing(RuntimeError):
    pass


def find_tool(name: str, dirs=TOOL_DIRS) -> Path:
    for d in dirs:
        p = Path(d) / name
        if p.exists():
            return p
    found = shutil.which(name)
    if found:
        return Path(found)
    raise ToolMissing(f"找不到 {name}：安裝 RTAB-Map 0.23.8（見 rtabmap/README.md）或 brew install rtabmap")


def load_params(path: Path = PARAMS_FILE) -> dict:
    return tomllib.loads(Path(path).read_text())


def core_args(params: dict, extra: dict | None = None) -> list[str]:
    out = []
    for k, v in {**params.get("core", {}), **(extra or {})}.items():
        out += [f"--{k}", str(v)]
    return out


def write_ini(path: Path, sections: dict[str, dict[str, str]]) -> None:
    """把 sections 寫進 QSettings 格式的 ini：只更新給定的 key，其他設定原樣保留。"""
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    path = Path(path)
    if path.exists():
        cp.read(path)
    for section, values in sections.items():
        if not cp.has_section(section):
            cp.add_section(section)
        for k, v in values.items():
            cp.set(section, k, str(v))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        cp.write(f, space_around_delimiters=False)


def images_camera(dataset: Path) -> dict[str, str]:
    """RTAB-Map「RGB-D Images」來源的 [Camera] 設定，對應 scan convert 的輸出。"""
    d = Path(dataset).resolve()
    return {
        "type": "0",
        "rgbd\\driver": str(KSRC_RGBD_IMAGES),
        "imgRate": "0",
        "RGBDImages\\path_rgb": str(d / "rgb_sync"),
        "RGBDImages\\path_depth": str(d / "depth_sync"),
        "RGBDImages\\scale": "1",
        "Images\\filenames_as_stamps": "true",
        "calibrationName": str(d / "calibration.yaml"),
    }


def _run(cmd: list) -> int:
    cmd = [str(c) for c in cmd]
    print("$ " + " ".join(cmd))
    return subprocess.run(cmd).returncode


def run_live_ini(args) -> int:
    ini = LIVE_HOME / ".rtabmap" / "rtabmap.ini"
    write_ini(ini, {"Camera": load_params()["live_camera"]})
    print(ini)
    return 0


def run_core_args(args) -> int:
    extra = {"Rtabmap/WorkingDirectory": str(args.working_dir)} if args.working_dir else None
    print("\n".join(core_args(load_params(), extra)))
    return 0


def run_record_images(args) -> int:
    dataset = args.dataset.resolve()
    if not (dataset / "rgb_sync").is_dir():
        raise SystemExit(f"{dataset} 裡沒有 rgb_sync/：先跑 scan convert")
    out = args.out or DATA / "db" / f"{dataset.name}_raw.db"
    out.parent.mkdir(parents=True, exist_ok=True)
    ini = DATA / "rtabmap_ini" / f"{dataset.name}.ini"
    write_ini(ini, {"Camera": images_camera(dataset)})
    return _run([find_tool("rtabmap-dataRecorder"), "-hide", ini, out])


def run_reprocess(args) -> int:
    for p in args.inputs:
        if not p.exists():
            raise SystemExit(f"找不到 {p}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [find_tool("rtabmap-reprocess"), *(["-odom"] if args.odom else []), *core_args(load_params())]
    return _run([*cmd, ";".join(str(p) for p in args.inputs), args.out])


def run_export(args) -> int:
    name = args.name or args.db.stem
    out = args.out or DATA / "export" / name
    out.mkdir(parents=True, exist_ok=True)
    return _run([
        find_tool("rtabmap-export"),
        "--mesh", "--texture", "--poses",
        "--texture_size", args.texture_size,
        "--texture_count", args.texture_count,
        "--max_polygons", args.max_polygons,
        "--max_range", args.max_range,
        "--output", name,
        "--output_dir", out,
        args.db,
    ])


def run_view(args) -> int:
    return _run([find_tool("rtabmap-databaseViewer"), args.db])


def run_ate(args) -> int:
    from scan.ate import ate_rmse, read_trajectory

    rmse, n = ate_rmse(read_trajectory(args.estimate), read_trajectory(args.groundtruth))
    print(f"ATE RMSE {rmse * 100:.1f} cm（{n} 個配對點）")
    return 0


def add_parser(sub) -> None:
    p = sub.add_parser("rtab", help="RTAB-Map 命令列包裝")
    s = p.add_subparsers(dest="rtab_cmd", required=True)
    a = s.add_parser("live-ini", help="產生現場 GUI 的相機設定（data/rtabmap_home/.rtabmap/rtabmap.ini）")
    a.set_defaults(run=run_live_ini)
    a = s.add_parser("core-args", help="印出核心參數（一行一個，給 start.sh 用）")
    a.add_argument("--working-dir", type=Path)
    a.set_defaults(run=run_core_args)
    a = s.add_parser("record-images", help="scan convert 的輸出 → RTAB-Map 原始資料 db")
    a.add_argument("dataset", type=Path)
    a.add_argument("--out", type=Path)
    a.set_defaults(run=run_record_images)
    a = s.add_parser("reprocess", help="重算／合併 db")
    a.add_argument("inputs", type=Path, nargs="+")
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--odom", action="store_true", help="逐幀重算 odometry")
    a.set_defaults(run=run_reprocess)
    a = s.add_parser("export", help="匯出帶貼圖網格與相機軌跡")
    a.add_argument("db", type=Path)
    a.add_argument("--out", type=Path, help="輸出資料夾（預設 data/export/<name>）")
    a.add_argument("--name", help="輸出檔名前綴（預設 db 檔名）")
    a.add_argument("--max-polygons", type=int, default=1_000_000)
    a.add_argument("--texture-count", type=int, default=4)
    a.add_argument("--texture-size", type=int, default=8192)
    a.add_argument("--max-range", type=float, default=4.0, help="只用這個距離（公尺）以內的深度")
    a.set_defaults(run=run_export)
    a = s.add_parser("view", help="開 rtabmap-databaseViewer 檢查、刪除錯誤 loop")
    a.add_argument("db", type=Path)
    a.set_defaults(run=run_view)
    a = s.add_parser("ate", help="估計軌跡對 ground truth 的誤差")
    a.add_argument("estimate", type=Path)
    a.add_argument("groundtruth", type=Path)
    a.set_defaults(run=run_ate)
```

- [ ] **Step 6: 寫現場啟動腳本**

`scripts/start.sh`（bash 3.2 相容；`chmod +x`）：

```bash
#!/usr/bin/env bash
# 現場一鍵啟動 RTAB-Map（start.command 會呼叫這支）。
# RTAB-Map 以 root 執行（macOS 開 Orbbec 要 root），HOME 指到 data/rtabmap_home：
# 設定、暫存 db、存檔都留在專案裡，不動使用者原本的 RTAB-Map 設定。
set -euo pipefail
export PATH="/opt/homebrew/bin:$HOME/.local/bin:/usr/local/bin:$PATH"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP="/Applications/RTABMap.app/Contents/MacOS/RTABMap"
SCAN="$ROOT/scan/.venv/bin/scan"
RHOME="$ROOT/data/rtabmap_home"
DB_DIR="$ROOT/data/db"

[[ -x "$APP" ]] || { echo "找不到 $APP：先安裝 RTAB-Map 0.23.8（見 rtabmap/README.md）" >&2; exit 1; }
if [[ ! -x "$SCAN" ]]; then
  command -v uv >/dev/null || { echo "找不到 uv" >&2; exit 1; }
  uv sync --directory "$ROOT/scan"
fi

# 相機同一時間只能被一個程式開
busy=""
for port in 8000 8765; do
  if nc -z localhost "$port" 2>/dev/null; then busy="$busy port:$port"; fi
done
if pgrep -f "scan record|scan doctor|OrbbecViewer|RTABMap.app/Contents/MacOS/RTABMap" >/dev/null; then busy="$busy 程式"; fi
if [[ -n "$busy" ]]; then
  echo "相機可能被佔用（$busy）：先關掉風阻遊戲、閃身步、scan record/doctor、OrbbecViewer 或另一個 RTAB-Map。" >&2
  exit 1
fi

mkdir -p "$DB_DIR" "$RHOME"
"$SCAN" rtab live-ini >/dev/null
ARGS=()
while IFS= read -r line; do ARGS+=("$line"); done < <("$SCAN" rtab core-args --working-dir "$DB_DIR")

sudo -v
( while kill -0 "$$" 2>/dev/null; do sudo -n -v 2>/dev/null || true; sleep 60; done ) &
KEEPALIVE=$!
caffeinate -dimsu -w $$ &

cleanup() {
  kill "$KEEPALIVE" 2>/dev/null || true
  if ! sudo -n chown -R "$(id -u):$(id -g)" "$RHOME" "$DB_DIR" 2>/dev/null; then
    echo "請手動執行：sudo chown -R $(id -un) '$ROOT/data'" >&2
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

echo "啟動 RTAB-Map（root）。地圖存在 $DB_DIR；關掉 RTAB-Map 視窗就結束。"
cd "$DB_DIR"
sudo /usr/bin/env HOME="$RHOME" "$APP" "${ARGS[@]}" || true
echo "RTAB-Map 已關閉。"
```

`start.command`：

```bash
#!/bin/bash
# Finder 雙擊：用 root 開 RTAB-Map 邊走邊建圖（會問一次電腦密碼）。結束：關掉 RTAB-Map 視窗。
cd "$(dirname "$0")"
exec scripts/start.sh
```

`doctor.command`：

```bash
#!/bin/bash
# Finder 雙擊：出發前相機自檢（會問一次電腦密碼）。
cd "$(dirname "$0")"
[[ -x scan/.venv/bin/scan ]] || /opt/homebrew/bin/uv sync --directory scan
sudo scan/.venv/bin/scan doctor
echo; read -r -p "按 Enter 關閉…" _
```

`record.command`：

```bash
#!/bin/bash
# Finder 雙擊：備援錄影（RTAB-Map 開不了相機時用；會問一次電腦密碼）。
cd "$(dirname "$0")"
[[ -x scan/.venv/bin/scan ]] || /opt/homebrew/bin/uv sync --directory scan
read -r -p "段名（例如 2F-東側）：" NAME
sudo scan/.venv/bin/scan record --name "${NAME:-seg}" --ae-max-ratio 0.3
echo; read -r -p "按 Enter 關閉…" _
```

- [ ] **Step 7: 寫 `rtabmap/README.md`**

內容（繁體中文，照下面的段落寫）：
1. 安裝：用瀏覽器下載 `RTABMap-0.23.8-Darwin-Tahoe-Apple-Silicon.dmg`（<https://github.com/introlab/rtabmap/releases/tag/0.23.8>），拖進「應用程式」。第一次開啟被擋時：系統設定 → 隱私權與安全性 → 「強制打開」。離線命令列工具若 app 裡沒有，`brew install rtabmap`（0.23.8，已標 deprecated，2027-07 停用）。
2. 現場怎麼用：雙擊 `start.command` → 輸入密碼 → RTAB-Map 開啟後按左上「▶ Start」開始建圖 → 走完按「■ Stop」→「File → Close database」存檔（預設存在 `data/db/`，檔名用段名，例如 `2F-東側.db`）。
3. 參數在哪：`rtabmap/params.toml`。`[core]` 用命令列帶入，`[live_camera]` 每次啟動寫進 `data/rtabmap_home/.rtabmap/rtabmap.ini` 的 `[Camera]`；GUI 裡改的其他設定會保留。
4. 回家處理：

   ```bash
   scan/.venv/bin/scan rtab reprocess data/db/2F-東側.db data/db/2F-西側.db --out data/db/2F.db   # 多段合併
   scan/.venv/bin/scan rtab view data/db/2F.db       # 看 loop 有沒有接錯，錯的刪掉
   scan/.venv/bin/scan rtab export data/db/2F.db     # → data/export/2F/
   scan/.venv/bin/scan build data/export/2F --name 2F
   ```

5. 備援路線（RTAB-Map 開不了 336L）：`record.command` 錄 → `scan convert` → `scan rtab record-images` → `scan rtab reprocess --odom` → 同上。這條路 RTAB-Map 用不到 IMU，`scan build` 會用地板把地圖校正水平。
6. 接錯 loop 時可以調的參數（先人工刪錯的 loop，不夠再調）：`Vis/MinInliers`（預設 20，調高更嚴，但 odometry 也更容易跟丟）、`RGBD/OptimizeMaxError`（預設 3.0，調低更會拒絕可疑的 loop）。

- [ ] **Step 8: 跑測試與 shell 語法檢查**

Run: `cd scan && uv run pytest -q && bash -n ../scripts/start.sh && chmod +x ../scripts/start.sh ../start.command ../doctor.command ../record.command`
Expected: 全部 PASS、bash -n 沒有輸出

- [ ] **Step 9: Commit**

```bash
git add rtabmap scripts/start.sh start.command doctor.command record.command scan/src/scan/rtab.py scan/src/scan/ate.py scan/tests/test_rtab.py scan/tests/test_ate.py
git commit -m "feat: RTAB-Map 參數與命令列包裝、軌跡誤差、現場一鍵啟動"
```

---

### Task 10: scan build（RTAB-Map 匯出 → 遊戲資產）

**Files:**
- Create: `scan/src/scan/meshio.py`、`scan/src/scan/meshops.py`
- Modify: `scan/src/scan/build.py`（取代 stub）
- Test: `scan/tests/test_meshops.py`、`scan/tests/test_build.py`

**Interfaces:**
- Consumes: 只依賴 Task 1 的 `DATA` 與 CLI 慣例；與 Task 2–9 無關，可平行開發。
- Produces:
  - `scan.meshio.Part(name, vertices, faces, uv=None, material=None, colors=None)`、`find_mesh(path) -> Path`、`find_poses(path) -> Path | None`、`load_parts(path) -> list[Part]`、`load_poses(path) -> np.ndarray (N×4×4)`。
  - `scan.meshops.ROS_TO_GLTF`、`UP`、`transform_points(points, matrix)`、`face_normals_areas(v, f)`、`estimate_up(v, f, max_tilt_deg=25.0)`、`rotation_between(a, b)`、`level_matrix(up, min_deg=0.5)`、`merge_positions(v, f, decimals=6)`、`face_components(f, n_vertices)`、`keep_large_components(v, f, min_area)`、`tile_groups(v, f, tile_m) -> dict[tuple[int,int], np.ndarray]`、`submesh(v, f, face_idx, *attrs)`、`simplify(v, f, target_faces)`。
  - `scan.build.build(source, out_dir, name, poses_path=None, tile_m=10.0, min_area=0.25, collision_faces=300_000, progress=print) -> dict`（回傳寫進 scene.json 的內容）、`pack_glb(path) -> bool`。
  - CLI：`scan build SOURCE --name NAME [--out DIR] [--poses FILE] [--tile 10] [--min-area 0.25] [--collision-faces 300000] [--pack]`。SOURCE 可以是資料夾（自動找 .obj/.ply/.glb 與 `*poses*.txt`）或網格檔。預設輸出 `data/build/<NAME>/`。
- `scene.json` 契約（viewer 依賴，欄位名稱不能改）：`version`（1）、`name`、`up`（"+Y"）、`unit`（"m"）、`render`（"scene.glb"）、`collision`（"collision.glb"）、`spawn.position`（玩家腳底起點 [x,y,z]，取相機軌跡第一點，進場後落到地板）、`spawn.yaw`（弧度，Three.js 相機繞 Y 軸，0 = 看向 −Z）、`bounds.min/max`、`tiles[]`（`name`、`min`、`max`、`faces`）、`stats`（`renderFaces`、`collisionFaces`、`removedFaces`、`levelDeg`）。

- [ ] **Step 1: 寫失敗的測試**

`scan/tests/test_meshops.py`：

```python
import numpy as np
import pytest

from scan.meshops import (
    ROS_TO_GLTF,
    estimate_up,
    keep_large_components,
    level_matrix,
    merge_positions,
    rotation_between,
    simplify,
    submesh,
    tile_groups,
    transform_points,
)


def _quad(x0, z0, size, y=0.0):
    """Y 上座標的水平正方形（法向量朝 +Y）。"""
    v = np.array([[x0, y, z0], [x0, y, z0 + size], [x0 + size, y, z0 + size], [x0 + size, y, z0]], float)
    f = np.array([[0, 1, 2], [0, 2, 3]])
    return v, f


def test_ros_to_gltf():
    np.testing.assert_allclose(transform_points(np.array([[1.0, 2.0, 3.0]]), ROS_TO_GLTF), [[1.0, 3.0, -2.0]])


def test_rotation_between():
    r = rotation_between(np.array([0, 0, 1.0]), np.array([0, 1.0, 0]))
    np.testing.assert_allclose(r @ [0, 0, 1.0], [0, 1.0, 0], atol=1e-12)
    flip = rotation_between(np.array([0, 1.0, 0]), np.array([0, -1.0, 0]))
    np.testing.assert_allclose(flip @ [0, 1.0, 0], [0, -1.0, 0], atol=1e-12)
    np.testing.assert_allclose(rotation_between(np.array([0, 1.0, 0]), np.array([0, 1.0, 0])), np.eye(3))


def test_estimate_up_and_level_tilted_floor():
    v, f = _quad(0, 0, 4)
    tilt = np.eye(4)
    tilt[:3, :3] = rotation_between(np.array([0, 1.0, 0]), np.array([np.sin(np.radians(3)), np.cos(np.radians(3)), 0]))
    v = transform_points(v, tilt)
    up = estimate_up(v, f)
    assert np.degrees(np.arccos(up @ [0, 1.0, 0])) == pytest.approx(3.0, abs=1e-6)
    leveled = transform_points(v, level_matrix(up))
    assert np.ptp(leveled[:, 1]) < 1e-9


def test_level_matrix_ignores_tiny_tilt():
    up = np.array([np.sin(np.radians(0.2)), np.cos(np.radians(0.2)), 0.0])
    np.testing.assert_allclose(level_matrix(up), np.eye(4))


def test_ceiling_counts_as_up():
    v, f = _quad(0, 0, 4, y=2.5)
    up = estimate_up(v, f[:, ::-1])  # 天花板法向量朝下
    np.testing.assert_allclose(up, [0, 1.0, 0], atol=1e-9)


def test_merge_and_components():
    big_v, big_f = _quad(0, 0, 2)
    tiny_v, tiny_f = _quad(5, 5, 0.05)
    v = np.vstack([big_v, big_v[[0, 2]], tiny_v])  # 重複的頂點要被合併
    f = np.vstack([big_f, [[4, 1, 5]], tiny_f + 6])
    mv, mf = merge_positions(v, f)
    assert len(mv) == 8
    keep = keep_large_components(mv, mf, min_area=0.25)
    assert keep.tolist() == [True, True, True, False, False]


def test_tile_groups_and_submesh():
    v1, f1 = _quad(0, 0, 2)
    v2, f2 = _quad(12, -3, 2)
    v = np.vstack([v1, v2])
    f = np.vstack([f1, f2 + 4])
    uv = np.arange(16, dtype=float).reshape(8, 2)
    groups = tile_groups(v, f, 10.0)
    assert sorted(groups) == [(0, 0), (1, -1)]
    sv, sf, suv, none = submesh(v, f, groups[(1, -1)], uv, None)
    assert len(sv) == 4 and sf.max() == 3 and none is None
    np.testing.assert_allclose(suv, uv[4:])


def test_simplify_reaches_target():
    xs = np.linspace(0, 10, 41)
    X, Z = np.meshgrid(xs, xs)
    v = np.stack([X.ravel(), np.sin(X.ravel()) * 0.1, Z.ravel()], 1)
    f = []
    for j in range(40):
        for i in range(40):
            a = j * 41 + i
            f += [[a, a + 41, a + 42], [a, a + 42, a + 1]]
    f = np.array(f)
    sv, sf = simplify(v, f, 300)
    assert len(sf) <= 330
    same_v, same_f = simplify(v, f, 10_000)
    assert len(same_f) == len(f)
```

`scan/tests/test_build.py`：

```python
import json
import struct

import numpy as np
import pytest
import trimesh
from PIL import Image

from scan.build import build
from scan.cli import main


def _grid(nx, ny, sx, sy):
    xs, ys = np.linspace(0, sx, nx + 1), np.linspace(0, sy, ny + 1)
    X, Y = np.meshgrid(xs, ys)
    v = np.stack([X.ravel(), Y.ravel(), np.zeros(X.size)], 1)
    f = []
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            f += [[a, a + 1, a + nx + 2], [a, a + nx + 2, a + nx + 1]]
    uv = np.stack([X.ravel() / sx, Y.ravel() / sy], 1)
    return v, np.array(f), uv


def make_export(tmp_path, tilt_deg=0.0):
    """RTAB-Map 座標（z 上）：12×6 m 地板、y=6 的 2.5 m 高牆、一片 5 cm 的漂浮碎片、一個相機位姿。"""
    fv, ff, fuv = _grid(24, 12, 12.0, 6.0)
    wv, wf, wuv = _grid(24, 5, 12.0, 2.5)
    wv = np.stack([wv[:, 0], np.full(len(wv), 6.0), wv[:, 1]], 1)
    sv = np.array([[5.0, 3.0, 1.5], [5.05, 3.0, 1.5], [5.0, 3.05, 1.5]])
    v = np.vstack([fv, wv, sv])
    f = np.vstack([ff, wf + len(fv), np.array([[0, 1, 2]]) + len(fv) + len(wv)])
    uv = np.vstack([fuv, wuv, np.zeros((3, 2))])
    if tilt_deg:
        a = np.radians(tilt_deg)
        rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
        v = v @ rx.T
    mesh = trimesh.Trimesh(
        v, f, visual=trimesh.visual.TextureVisuals(uv=uv, image=Image.new("RGB", (8, 8), (180, 120, 60))), process=False
    )
    folder = tmp_path / "export"
    folder.mkdir()
    mesh.export(folder / "mesh.obj")
    (folder / "poses.txt").write_text("# timestamp x y z qx qy qz qw\n0.0 1.0 2.0 1.3 0 0 0 1\n")
    return folder


def glb_json(path):
    data = path.read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20 : 20 + n])


def test_build_outputs(tmp_path):
    out = tmp_path / "build" / "room"
    info = build(make_export(tmp_path), out, "room", tile_m=10.0, collision_faces=100, progress=lambda *_: None)
    assert info["stats"]["removedFaces"] == 1
    assert info["stats"]["renderFaces"] == 24 * 12 * 2 + 24 * 5 * 2
    assert [t["name"] for t in info["tiles"]] == ["tile_0_-1", "tile_1_-1"]
    assert info["spawn"]["position"] == pytest.approx([1.0, 1.3, -2.0])
    assert info["spawn"]["yaw"] == pytest.approx(-np.pi / 2)
    assert info["up"] == "+Y" and info["version"] == 1
    assert json.loads((out / "scene.json").read_text()) == info
    scene = trimesh.load(out / "scene.glb", process=False)
    assert sum(len(g.faces) for g in scene.geometry.values()) == info["stats"]["renderFaces"]
    assert len(glb_json(out / "scene.glb")["images"]) == 1
    collision = trimesh.load(out / "collision.glb", force="mesh", process=False)
    assert len(collision.faces) <= 110
    assert info["stats"]["collisionFaces"] == len(collision.faces)


def test_build_levels_tilted_floor(tmp_path):
    out = tmp_path / "build" / "tilted"
    info = build(make_export(tmp_path, tilt_deg=3.0), out, "tilted", progress=lambda *_: None)
    assert info["stats"]["levelDeg"] == pytest.approx(3.0, abs=0.05)
    mesh = trimesh.load(out / "collision.glb", force="mesh", process=False)
    n = mesh.face_normals
    floor = n[np.abs(n[:, 1]) > 0.9]
    assert np.degrees(np.arccos(np.clip(np.abs(floor[:, 1]).min(), -1, 1))) < 0.1


def test_cli_build(tmp_path):
    folder = make_export(tmp_path)
    out = tmp_path / "cli"
    assert main(["build", str(folder), "--name", "room", "--out", str(out), "--collision-faces", "100"]) == 0
    assert (out / "scene.glb").exists() and (out / "collision.glb").exists() and (out / "scene.json").exists()
```

- [ ] **Step 2: 跑測試，確認失敗**

Run: `cd scan && uv run pytest tests/test_meshops.py tests/test_build.py -q`
Expected: FAIL（`No module named 'scan.meshops'`）

- [ ] **Step 3: 實作 `scan/src/scan/meshops.py`**

```python
"""網格運算：座標轉換、地板校正、碎片清理、切塊、減面。純 numpy/scipy，不碰檔案。"""

from __future__ import annotations

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial.transform import Rotation

ROS_TO_GLTF = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], dtype=np.float64)  # (x,y,z)→(x,z,−y)
UP = np.array([0.0, 1.0, 0.0])


def transform_points(points: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    return points @ matrix[:3, :3].T + matrix[:3, 3]


def face_normals_areas(vertices: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    tri = vertices[faces]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    length = np.linalg.norm(n, axis=1)
    unit = np.divide(n, length[:, None], out=np.zeros_like(n), where=length[:, None] > 0)
    return unit, length / 2


def estimate_up(vertices: np.ndarray, faces: np.ndarray, max_tilt_deg: float = 25.0) -> np.ndarray:
    """近水平面（地板、天花板、桌面）的面積加權法向量；朝下的翻成朝上。"""
    n, area = face_normals_areas(vertices, faces)
    cos = n @ UP
    sel = np.abs(cos) >= np.cos(np.radians(max_tilt_deg))
    if not sel.any():
        return UP.copy()
    v = (n[sel] * (np.sign(cos[sel]) * area[sel])[:, None]).sum(0)
    norm = np.linalg.norm(v)
    return UP.copy() if norm == 0 else v / norm


def rotation_between(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a = np.asarray(a, float) / np.linalg.norm(a)
    b = np.asarray(b, float) / np.linalg.norm(b)
    c = float(a @ b)
    if c > 1 - 1e-12:
        return np.eye(3)
    if c < -1 + 1e-12:
        axis = np.cross(a, [1.0, 0, 0]) if abs(a[0]) < 0.9 else np.cross(a, [0, 1.0, 0])
        return Rotation.from_rotvec(np.pi * axis / np.linalg.norm(axis)).as_matrix()
    v = np.cross(a, b)
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx / (1 + c)


def level_matrix(up: np.ndarray, min_deg: float = 0.5) -> np.ndarray:
    m = np.eye(4)
    angle = np.degrees(np.arccos(np.clip(up @ UP / np.linalg.norm(up), -1, 1)))
    if angle >= min_deg:
        m[:3, :3] = rotation_between(up, UP)
    return m


def merge_positions(vertices: np.ndarray, faces: np.ndarray, decimals: int = 6) -> tuple[np.ndarray, np.ndarray]:
    """位置相同（到 1 µm）的頂點合併成一個；材質邊界的重複頂點因此接起來。"""
    uniq, inv = np.unique(np.round(vertices, decimals), axis=0, return_inverse=True)
    return uniq, inv.reshape(-1)[faces]


def face_components(faces: np.ndarray, n_vertices: int) -> np.ndarray:
    rows = np.concatenate([faces[:, 0], faces[:, 1]])
    cols = np.concatenate([faces[:, 1], faces[:, 2]])
    graph = coo_matrix((np.ones(len(rows), dtype=bool), (rows, cols)), shape=(n_vertices, n_vertices))
    _, labels = connected_components(graph, directed=False)
    return labels[faces[:, 0]]


def keep_large_components(vertices: np.ndarray, faces: np.ndarray, min_area: float) -> np.ndarray:
    labels = face_components(faces, len(vertices))
    _, area = face_normals_areas(vertices, faces)
    comp_area = np.bincount(labels, weights=area)
    return comp_area[labels] >= min_area


def tile_groups(vertices: np.ndarray, faces: np.ndarray, tile_m: float) -> dict[tuple[int, int], np.ndarray]:
    """依面重心在 XZ 平面分格；回傳 {(ix, iz): 面索引}。"""
    c = vertices[faces].mean(1)
    keys = np.floor(c[:, [0, 2]] / tile_m).astype(np.int64)
    uniq, inv = np.unique(keys, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    order = np.argsort(inv, kind="stable")
    bounds = np.searchsorted(inv[order], np.arange(len(uniq) + 1))
    return {(int(uniq[k, 0]), int(uniq[k, 1])): order[bounds[k] : bounds[k + 1]] for k in range(len(uniq))}


def submesh(vertices: np.ndarray, faces: np.ndarray, face_idx: np.ndarray, *attrs):
    """取出部分面並重新編號頂點；attrs 是逐頂點陣列（uv、colors），None 原樣傳回。"""
    f = faces[face_idx]
    used, inv = np.unique(f, return_inverse=True)
    return (vertices[used], inv.reshape(f.shape), *[None if a is None else a[used] for a in attrs])


def simplify(vertices: np.ndarray, faces: np.ndarray, target_faces: int) -> tuple[np.ndarray, np.ndarray]:
    if len(faces) <= target_faces:
        return vertices, faces
    import fast_simplification

    v, f = fast_simplification.simplify(
        vertices.astype(np.float32), faces.astype(np.int32), target_reduction=1 - target_faces / len(faces)
    )
    return np.asarray(v, np.float64), np.asarray(f, np.int64)
```

- [ ] **Step 4: 實作 `scan/src/scan/meshio.py`**

```python
"""讀 rtabmap-export 的輸出：網格（OBJ 帶貼圖、PLY 帶頂點色）與相機軌跡。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial.transform import Rotation


@dataclass
class Part:
    """同一個材質的網格。uv＋material 表示貼圖；colors 是 RGBA 頂點色。"""

    name: str
    vertices: np.ndarray
    faces: np.ndarray
    uv: np.ndarray | None = None
    material: object | None = None
    colors: np.ndarray | None = None


def find_mesh(path: Path) -> Path:
    path = Path(path)
    if path.is_file():
        return path
    for pattern in ("*.obj", "*.ply", "*.glb"):
        found = sorted(path.glob(pattern))
        if found:
            return found[0]
    raise FileNotFoundError(f"{path} 裡找不到 .obj／.ply／.glb")


def find_poses(path: Path) -> Path | None:
    path = Path(path)
    found = sorted((path if path.is_dir() else path.parent).glob("*poses*.txt"))
    return found[0] if found else None


def load_parts(path: Path) -> list[Part]:
    scene = trimesh.load(find_mesh(path), force="scene", process=False)
    parts = []
    for node in scene.graph.nodes_geometry:
        transform, gname = scene.graph[node]
        geom = scene.geometry[gname]
        if not isinstance(geom, trimesh.Trimesh) or len(geom.faces) == 0:
            continue
        v = trimesh.transform_points(np.asarray(geom.vertices, np.float64), transform)
        part = Part(str(node), v, np.asarray(geom.faces, np.int64))
        vis = geom.visual
        if isinstance(vis, trimesh.visual.TextureVisuals) and vis.uv is not None and len(vis.uv) == len(v):
            part.uv = np.asarray(vis.uv, np.float64)
            part.material = vis.material
        elif vis.kind == "vertex":
            part.colors = np.asarray(vis.vertex_colors, np.uint8)
        parts.append(part)
    if not parts:
        raise ValueError(f"{path} 沒有任何網格")
    return parts


def load_poses(path: Path) -> np.ndarray:
    """TUM（t x y z qx qy qz qw，可多一欄 id）、KITTI（12 個數）或「id＋12 個數」→ N×4×4。"""
    out = []
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        vals = [float(x) for x in line.replace(",", " ").split()]
        m = np.eye(4)
        if len(vals) in (8, 9):  # TUM；rtabmap-export 多一欄節點 id
            m[:3, :3] = Rotation.from_quat(vals[4:8]).as_matrix()
            m[:3, 3] = vals[1:4]
        elif len(vals) in (12, 13):
            m[:3, :4] = np.array(vals[-12:]).reshape(3, 4)
        else:
            continue
        out.append(m)
    return np.array(out, dtype=np.float64).reshape(-1, 4, 4)
```

- [ ] **Step 5: 實作 `scan/src/scan/build.py`（取代 stub）**

```python
"""scan build：RTAB-Map 匯出的網格 → 遊戲資產（scene.glb＋collision.glb＋scene.json）。"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import trimesh

from scan.meshio import Part, find_poses, load_parts, load_poses
from scan.meshops import (
    ROS_TO_GLTF,
    UP,
    estimate_up,
    keep_large_components,
    level_matrix,
    merge_positions,
    simplify,
    submesh,
    tile_groups,
    transform_points,
)
from scan.paths import DATA, REPO


def _r3(v) -> list[float]:
    return [round(float(x), 4) for x in v]


def _concat(parts: list[Part]) -> tuple[np.ndarray, np.ndarray]:
    vs, fs, off = [], [], 0
    for p in parts:
        vs.append(p.vertices)
        fs.append(p.faces + off)
        off += len(p.vertices)
    return np.vstack(vs), np.vstack(fs)


def _visual(p_uv, material, colors):
    if p_uv is not None:
        return trimesh.visual.TextureVisuals(uv=p_uv, material=material)
    if colors is not None:
        return trimesh.visual.ColorVisuals(vertex_colors=colors)
    return None


def _spawn(poses_path, world: np.ndarray, bmin: np.ndarray, bmax: np.ndarray) -> dict:
    poses = load_poses(poses_path) if poses_path else np.zeros((0, 4, 4))
    if len(poses):
        m = world @ poses[0]
        fwd = m[:3, :3] @ np.array([1.0, 0.0, 0.0])  # RTAB-Map 機體座標 x 朝前
        return {"position": _r3(m[:3, 3]), "yaw": round(float(np.arctan2(-fwd[0], -fwd[2])), 4)}
    c = (bmin + bmax) / 2
    return {"position": _r3([c[0], bmin[1] + 1.7, c[2]]), "yaw": 0.0}


def build(source, out_dir, name, poses_path=None, tile_m=10.0, min_area=0.25, collision_faces=300_000, progress=print) -> dict:
    source, out_dir = Path(source), Path(out_dir)
    poses_path = poses_path or find_poses(source)
    parts = load_parts(source)
    progress(f"讀到 {len(parts)} 個材質、{sum(len(p.faces) for p in parts)} 個面")

    for p in parts:  # RTAB-Map（z 上）→ glTF（Y 上）
        p.vertices = transform_points(p.vertices, ROS_TO_GLTF)
    allv, allf = _concat(parts)
    up = estimate_up(allv, allf)
    level = level_matrix(up)
    level_deg = float(np.degrees(np.arccos(np.clip(up @ UP, -1, 1))))
    for p in parts:
        p.vertices = transform_points(p.vertices, level)
    world = level @ ROS_TO_GLTF
    progress(f"地板傾斜 {level_deg:.2f}°" + ("，已校正" if level_deg >= 0.5 else ""))

    mv, mf = merge_positions(*_concat(parts))
    keep = keep_large_components(mv, mf, min_area)
    kept, offset = [], 0
    for p in parts:
        k = keep[offset : offset + len(p.faces)]
        offset += len(p.faces)
        if k.any():
            v, f, uv, col = submesh(p.vertices, p.faces, np.flatnonzero(k), p.uv, p.colors)
            kept.append(Part(p.name, v, f, uv, p.material, col))
    if not kept:
        raise ValueError("清掉碎片後什麼都不剩：檢查 --min-area")
    removed = int((~keep).sum())
    progress(f"清掉 {removed} 個碎片面")

    scene, tiles = trimesh.Scene(), {}
    for pi, p in enumerate(kept):
        for (ix, iz), idx in sorted(tile_groups(p.vertices, p.faces, tile_m).items()):
            v, f, uv, col = submesh(p.vertices, p.faces, idx, p.uv, p.colors)
            tname = f"tile_{ix}_{iz}"
            mesh = trimesh.Trimesh(v, f, visual=_visual(uv, p.material, col), process=False)
            scene.add_geometry(mesh, node_name=f"{tname}_{pi}", geom_name=f"{tname}_{pi}")
            t = tiles.setdefault(tname, {"name": tname, "min": v.min(0), "max": v.max(0), "faces": 0})
            t["min"], t["max"] = np.minimum(t["min"], v.min(0)), np.maximum(t["max"], v.max(0))
            t["faces"] += len(f)
    out_dir.mkdir(parents=True, exist_ok=True)
    scene.export(out_dir / "scene.glb")

    cv, cf = simplify(*merge_positions(*_concat(kept)), collision_faces)
    trimesh.Trimesh(cv, cf, process=False).export(out_dir / "collision.glb")
    bmin, bmax = cv.min(0), cv.max(0)

    info = {
        "version": 1,
        "name": name,
        "up": "+Y",
        "unit": "m",
        "render": "scene.glb",
        "collision": "collision.glb",
        "spawn": _spawn(poses_path, world, bmin, bmax),
        "bounds": {"min": _r3(bmin), "max": _r3(bmax)},
        "tiles": [{"name": t["name"], "min": _r3(t["min"]), "max": _r3(t["max"]), "faces": t["faces"]} for t in sorted(tiles.values(), key=lambda t: t["name"])],
        "stats": {
            "renderFaces": sum(len(p.faces) for p in kept),
            "collisionFaces": int(len(cf)),
            "removedFaces": removed,
            "levelDeg": round(level_deg, 3),
        },
    }
    (out_dir / "scene.json").write_text(json.dumps(info, indent=2, ensure_ascii=False))
    progress(f"完成：{out_dir}（{len(tiles)} 塊、{info['stats']['renderFaces']} 面，碰撞 {len(cf)} 面）")
    return info


def pack_glb(path: Path) -> bool:
    """用 viewer/ 裡的 gltf-transform 把 GLB 的貼圖轉 WebP、網格做 meshopt 壓縮。沒裝就回 False。"""
    tool = REPO / "viewer" / "node_modules" / ".bin" / "gltf-transform"
    if not tool.exists():
        return False
    tmp = path.with_suffix(".tmp.glb")
    subprocess.run([str(tool), "webp", str(path), str(tmp)], check=True)
    subprocess.run([str(tool), "meshopt", str(tmp), str(path)], check=True)
    tmp.unlink()
    return True


def add_parser(sub) -> None:
    p = sub.add_parser("build", help="RTAB-Map 匯出 → 遊戲資產（scene.glb、collision.glb、scene.json）")
    p.add_argument("source", type=Path, help="rtabmap-export 輸出的資料夾或網格檔")
    p.add_argument("--name", required=True, help="場景名稱（viewer 網址用）")
    p.add_argument("--out", type=Path, help="輸出資料夾（預設 data/build/<name>）")
    p.add_argument("--poses", type=Path, help="相機軌跡檔（預設在 source 資料夾找 *poses*.txt）")
    p.add_argument("--tile", type=float, default=10.0, help="切塊邊長（公尺）")
    p.add_argument("--min-area", type=float, default=0.25, help="小於這個面積（m²）的不相連碎片會被刪掉")
    p.add_argument("--collision-faces", type=int, default=300_000, help="碰撞網格目標面數")
    p.add_argument("--pack", action="store_true", help="用 gltf-transform 壓縮 scene.glb（需先在 viewer/ 跑 pnpm install）")
    p.set_defaults(run=run)


def run(args) -> int:
    out = args.out or DATA / "build" / args.name
    build(args.source, out, args.name, args.poses, args.tile, args.min_area, args.collision_faces)
    if args.pack:
        print("已壓縮 scene.glb" if pack_glb(out / "scene.glb") else "找不到 gltf-transform：cd viewer && pnpm install")
    return 0
```

注意：`shutil` 只在後續需要時才加；如果 linter 抱怨沒用到就刪掉那行 import。

- [ ] **Step 6: 跑測試，確認通過**

Run: `cd scan && uv run pytest -q`
Expected: 全部 PASS

- [ ] **Step 7: Commit**

```bash
git add scan/src/scan/meshio.py scan/src/scan/meshops.py scan/src/scan/build.py scan/tests/test_meshops.py scan/tests/test_build.py
git commit -m "feat(scan): scan build 轉成 Y 上、切塊、帶碰撞網格的 GLB"
```

---
### Task 11: viewer（第一人稱漫遊）

**Files:**
- Create: `viewer/package.json`、`viewer/tsconfig.json`、`viewer/vite.config.ts`、`viewer/index.html`、`viewer/scenes-middleware.ts`、`viewer/src/{main.ts, player.ts, loader.ts, input.ts, hud.ts, types.ts, style.css}`
- Test: `viewer/tests/{player.test.ts, types.test.ts, middleware.test.ts, input.test.ts, loader.test.ts}`

**Interfaces:**
- Consumes: Task 10 的 `scene.json` 契約與 `data/build/<name>/` 檔案配置。
- Produces:
  - `scenes-middleware.ts`：`resolveScenePath(root, url) -> string | null`、`listScenes(root) -> string[]`、`scenesHandler(root)`（Connect middleware，掛在 `/scenes`；`/scenes/index.json` 回場景名稱陣列）。
  - `src/types.ts`：`SceneJson`、`parseSceneJson(data) -> SceneJson`（格式錯誤丟 `Error('scene.json 格式錯誤：…')`）。
  - `src/player.ts`：`PlayerOptions`、`DEFAULT_OPTIONS`、`MoveInput`、`IDLE`、`Player(bvh | null, opts?)`（`.position` 腳底、`.velocity`、`.onGround`、`.fly`、`.teleport(v)`、`.eye(target?)`、`.step(dt, input)`）。
  - `src/input.ts`：`KeyState`、`Keys(window)`、`readMove(keys, yaw) -> MoveInput`。
  - `src/loader.ts`：`loadScene(base, onProgress?) -> Promise<LoadedScene>`、`toUnlit(root)`、`collisionGeometryFrom(root) -> BufferGeometry`。
  - `src/hud.ts`：`Hud(root)`（`.status(msg)`、`.toggleHelp()`、`.frame(now, pos, fly, triangles)`）、`renderSceneList(root, names)`。

- [ ] **Step 1: 建專案與安裝套件**

```bash
mkdir -p viewer/src viewer/tests && cd viewer
pnpm init
pnpm add three three-mesh-bvh
pnpm add -D typescript vite vitest @types/three @types/node @gltf-transform/cli
```

把 `viewer/package.json` 的 `name`、`type`、`scripts` 改成（dependencies 保留 pnpm 寫入的版本）：

```json
{
  "name": "campus-viewer",
  "private": true,
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc --noEmit && vite build",
    "preview": "vite preview",
    "test": "vitest run"
  }
}
```

`viewer/tsconfig.json`：

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "ESNext",
    "moduleResolution": "bundler",
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "types": ["vite/client", "node"],
    "strict": true,
    "noEmit": true,
    "isolatedModules": true,
    "skipLibCheck": true
  },
  "include": ["src", "tests", "vite.config.ts", "scenes-middleware.ts"]
}
```

`viewer/index.html`：

```html
<!doctype html>
<html lang="zh-Hant">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>校園漫遊</title>
  </head>
  <body>
    <div id="hud"></div>
    <script type="module" src="/src/main.ts"></script>
  </body>
</html>
```

- [ ] **Step 2: 寫失敗的測試**

`viewer/tests/player.test.ts`：

```ts
import { BoxGeometry, type BufferGeometry, Vector3 } from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { MeshBVH } from 'three-mesh-bvh';
import { describe, expect, it } from 'vitest';
import { IDLE, type MoveInput, Player } from '../src/player';

function box(sx: number, sy: number, sz: number, x: number, y: number, z: number): BufferGeometry {
  const g = new BoxGeometry(sx, sy, sz);
  g.translate(x, y, z);
  return g;
}

function world(...parts: BufferGeometry[]): MeshBVH {
  return new MeshBVH(mergeGeometries(parts)!);
}

const floor = () => box(40, 0.2, 40, 0, -0.1, 0); // 頂面 y = 0

function run(p: Player, seconds: number, input: MoveInput = IDLE): void {
  const dt = 1 / 60;
  for (let t = 0; t < seconds; t += dt) p.step(dt, input);
}

const right: MoveInput = { ...IDLE, right: 1, yaw: 0 }; // yaw 0 時右方是 +x

describe('Player', () => {
  it('falls onto the floor and stays there', () => {
    const p = new Player(world(floor()));
    p.teleport(new Vector3(0, 2, 0));
    run(p, 2);
    expect(p.position.y).toBeCloseTo(0, 1);
    expect(p.onGround).toBe(true);
  });

  it('is stopped by a wall', () => {
    const p = new Player(world(floor(), box(0.2, 3, 10, 2, 1.5, 0))); // 牆面在 x = 1.9
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 3, right);
    expect(p.position.x).toBeLessThan(1.9 - 0.3 + 0.02);
    expect(p.position.x).toBeGreaterThan(1.3);
  });

  it('climbs a 15 cm step', () => {
    const p = new Player(world(floor(), box(10, 0.15, 4, 6, 0.075, 0))); // 台階從 x = 1 開始
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 3, right);
    expect(p.position.x).toBeGreaterThan(2);
    expect(p.position.y).toBeCloseTo(0.15, 1);
  });

  it('cannot climb a 50 cm ledge', () => {
    const p = new Player(world(floor(), box(10, 0.5, 4, 6, 0.25, 0)));
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 3, right);
    expect(p.position.x).toBeLessThan(1);
  });

  it('jumps only from the ground', () => {
    const p = new Player(world(floor()));
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 0.5);
    expect(p.onGround).toBe(true);
    p.step(1 / 60, { ...IDLE, jump: true });
    run(p, 0.15);
    expect(p.position.y).toBeGreaterThan(0.3);
  });

  it('flies through walls without gravity', () => {
    const p = new Player(world(floor(), box(0.2, 3, 10, 2, 1.5, 0)));
    p.fly = true;
    p.teleport(new Vector3(0, 1, 0));
    run(p, 1, right);
    expect(p.position.x).toBeGreaterThan(5);
    expect(p.position.y).toBeCloseTo(1, 5);
  });

  it('puts the eye above the feet', () => {
    const p = new Player(null);
    p.teleport(new Vector3(1, 2, 3));
    expect(p.eye().toArray()).toEqual([1, 3.6, 3]);
  });
});
```

`viewer/tests/types.test.ts`：

```ts
import { describe, expect, it } from 'vitest';
import { parseSceneJson } from '../src/types';

const valid = {
  version: 1,
  name: 'room',
  up: '+Y',
  unit: 'm',
  render: 'scene.glb',
  collision: 'collision.glb',
  spawn: { position: [1, 1.3, -2], yaw: -1.57 },
  bounds: { min: [0, 0, -6], max: [12, 2.5, 0] },
  tiles: [{ name: 'tile_0_-1', min: [0, 0, -6], max: [10, 2.5, 0], faces: 100 }],
  stats: { renderFaces: 100, collisionFaces: 50, removedFaces: 1, levelDeg: 0 },
};

describe('parseSceneJson', () => {
  it('accepts a valid scene', () => {
    expect(parseSceneJson(valid).spawn.position).toEqual([1, 1.3, -2]);
  });
  it('rejects wrong version', () => {
    expect(() => parseSceneJson({ ...valid, version: 2 })).toThrow(/version/);
  });
  it('rejects a bad spawn', () => {
    expect(() => parseSceneJson({ ...valid, spawn: { position: [1, 2], yaw: 0 } })).toThrow(/spawn/);
  });
  it('rejects non-objects', () => {
    expect(() => parseSceneJson(null)).toThrow(/scene.json/);
  });
});
```

`viewer/tests/middleware.test.ts`：

```ts
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { listScenes, resolveScenePath } from '../scenes-middleware';

describe('scenes middleware', () => {
  it('resolves files inside the root', () => {
    expect(resolveScenePath('/data/build', '/room/scene.json?x=1')).toBe(path.resolve('/data/build/room/scene.json'));
  });
  it('blocks path traversal', () => {
    expect(resolveScenePath('/data/build', '/../secret')).toBeNull();
    expect(resolveScenePath('/data/build', '/%2e%2e/secret')).toBeNull();
    expect(resolveScenePath('/data/build', '/')).toBeNull();
  });
  it('lists folders that contain scene.json', () => {
    const root = mkdtempSync(path.join(os.tmpdir(), 'scenes-'));
    mkdirSync(path.join(root, 'b'));
    mkdirSync(path.join(root, 'a'));
    writeFileSync(path.join(root, 'a', 'scene.json'), '{}');
    expect(listScenes(root)).toEqual(['a']);
    expect(listScenes(path.join(root, 'missing'))).toEqual([]);
  });
});
```

`viewer/tests/input.test.ts`：

```ts
import { describe, expect, it } from 'vitest';
import { readMove } from '../src/input';

const keys = (...codes: string[]) => ({ has: (c: string) => codes.includes(c) });

describe('readMove', () => {
  it('maps WASD, shift and space', () => {
    expect(readMove(keys('KeyW', 'KeyD', 'ShiftLeft'), 0.5)).toEqual({ forward: 1, right: 1, up: 0, run: true, jump: false, yaw: 0.5 });
    expect(readMove(keys('KeyS', 'KeyA', 'Space'), 0)).toMatchObject({ forward: -1, right: -1, up: 1, jump: true });
    expect(readMove(keys('KeyQ'), 0).up).toBe(-1);
  });
});
```

`viewer/tests/loader.test.ts`：

```ts
import { BoxGeometry, Group, Mesh, type MeshBasicMaterial, MeshStandardMaterial, Texture } from 'three';
import { describe, expect, it } from 'vitest';
import { collisionGeometryFrom, toUnlit } from '../src/loader';

describe('loader helpers', () => {
  it('collision geometry applies world transforms and merges meshes', () => {
    const root = new Group();
    const a = new Mesh(new BoxGeometry(1, 1, 1));
    a.position.set(10, 0, 0);
    root.add(a, new Mesh(new BoxGeometry(1, 1, 1)));
    const g = collisionGeometryFrom(root);
    g.computeBoundingBox();
    expect(g.boundingBox!.max.x).toBeCloseTo(10.5);
    expect(g.boundingBox!.min.x).toBeCloseTo(-0.5);
  });

  it('toUnlit keeps the texture', () => {
    const tex = new Texture();
    const mesh = new Mesh(new BoxGeometry(), new MeshStandardMaterial({ map: tex }));
    const root = new Group();
    root.add(mesh);
    toUnlit(root);
    const m = mesh.material as MeshBasicMaterial;
    expect(m.isMeshBasicMaterial).toBe(true);
    expect(m.map).toBe(tex);
  });
});
```

- [ ] **Step 3: 跑測試，確認失敗**

Run: `cd viewer && pnpm test`
Expected: FAIL（找不到 `../src/player` 等模組）

- [ ] **Step 4: 實作**

`viewer/scenes-middleware.ts`：

```ts
import { createReadStream, existsSync, readdirSync, statSync } from 'node:fs';
import type { IncomingMessage, ServerResponse } from 'node:http';
import path from 'node:path';

const TYPES: Record<string, string> = {
  '.json': 'application/json; charset=utf-8',
  '.glb': 'model/gltf-binary',
  '.bin': 'application/octet-stream',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.webp': 'image/webp',
};

/** /scenes 之後的網址 → root 底下的檔案路徑；想跳出 root（../）回 null。 */
export function resolveScenePath(root: string, url: string): string | null {
  const rel = decodeURIComponent(url.split('?')[0]).replace(/^\/+/, '');
  const base = path.resolve(root);
  const full = path.resolve(base, rel);
  return full.startsWith(base + path.sep) ? full : null;
}

/** root 底下含 scene.json 的資料夾名稱。 */
export function listScenes(root: string): string[] {
  if (!existsSync(root)) return [];
  return readdirSync(root, { withFileTypes: true })
    .filter((d) => d.isDirectory() && existsSync(path.join(root, d.name, 'scene.json')))
    .map((d) => d.name)
    .sort();
}

export function scenesHandler(root: string) {
  return (req: IncomingMessage, res: ServerResponse): void => {
    const url = req.url ?? '/';
    if (url === '/index.json' || url.startsWith('/index.json?')) {
      res.setHeader('Content-Type', TYPES['.json']);
      res.end(JSON.stringify(listScenes(root)));
      return;
    }
    const file = resolveScenePath(root, url);
    if (!file || !existsSync(file) || !statSync(file).isFile()) {
      res.statusCode = 404;
      res.end('not found');
      return;
    }
    res.setHeader('Content-Type', TYPES[path.extname(file).toLowerCase()] ?? 'application/octet-stream');
    res.setHeader('Cache-Control', 'no-cache');
    createReadStream(file).pipe(res);
  };
}
```

`viewer/vite.config.ts`：

```ts
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import type { Plugin } from 'vite';
import { defineConfig } from 'vitest/config';
import { scenesHandler } from './scenes-middleware';

const here = path.dirname(fileURLToPath(import.meta.url));
const SCENES_DIR = process.env.SCAN_BUILD_DIR ?? path.resolve(here, '../data/build');

function scenes(): Plugin {
  return {
    name: 'campus-scenes',
    configureServer(server) {
      server.middlewares.use('/scenes', scenesHandler(SCENES_DIR));
    },
    configurePreviewServer(server) {
      server.middlewares.use('/scenes', scenesHandler(SCENES_DIR));
    },
  };
}

export default defineConfig({
  plugins: [scenes()],
  test: { environment: 'node' },
});
```

`viewer/src/types.ts`：

```ts
export type Vec3 = [number, number, number];

export interface SceneJson {
  version: 1;
  name: string;
  up: '+Y';
  unit: 'm';
  render: string;
  collision: string;
  spawn: { position: Vec3; yaw: number };
  bounds: { min: Vec3; max: Vec3 };
  tiles: { name: string; min: Vec3; max: Vec3; faces: number }[];
  stats?: Record<string, number>;
}

const bad = (msg: string) => new Error(`scene.json 格式錯誤：${msg}`);

function isVec3(v: unknown): v is Vec3 {
  return Array.isArray(v) && v.length === 3 && v.every((x) => typeof x === 'number' && Number.isFinite(x));
}

export function parseSceneJson(data: unknown): SceneJson {
  if (!data || typeof data !== 'object') throw bad('不是物件');
  const d = data as Record<string, any>;
  if (d.version !== 1) throw bad(`version 應為 1，拿到 ${String(d.version)}`);
  if (d.up !== '+Y') throw bad('up 應為 +Y');
  if (typeof d.render !== 'string' || typeof d.collision !== 'string') throw bad('缺少 render 或 collision');
  if (!d.spawn || !isVec3(d.spawn.position) || typeof d.spawn.yaw !== 'number') throw bad('spawn 格式錯誤');
  if (!d.bounds || !isVec3(d.bounds.min) || !isVec3(d.bounds.max)) throw bad('bounds 格式錯誤');
  if (!Array.isArray(d.tiles)) throw bad('tiles 應為陣列');
  return d as SceneJson;
}
```

`viewer/src/player.ts`：

```ts
import { Box3, Line3, Vector3 } from 'three';
import type { MeshBVH } from 'three-mesh-bvh';

export interface PlayerOptions {
  radius: number;
  height: number;
  eyeHeight: number;
  gravity: number;
  walkSpeed: number;
  runSpeed: number;
  flySpeed: number;
  jumpSpeed: number;
  substeps: number;
}

export const DEFAULT_OPTIONS: PlayerOptions = {
  radius: 0.3,
  height: 1.7,
  eyeHeight: 1.6,
  gravity: 20,
  walkSpeed: 3,
  runSpeed: 6,
  flySpeed: 8,
  jumpSpeed: 6,
  substeps: 5,
};

export interface MoveInput {
  forward: number;
  right: number;
  up: number;
  run: boolean;
  jump: boolean;
  yaw: number;
}

export const IDLE: MoveInput = { forward: 0, right: 0, up: 0, run: false, jump: false, yaw: 0 };

/** 第一人稱玩家：膠囊對 BVH 做碰撞（照 three-mesh-bvh 的 characterMovement 範例）。position 是腳底中心。 */
export class Player {
  readonly position = new Vector3();
  readonly velocity = new Vector3();
  onGround = false;
  fly = false;
  private readonly opts: PlayerOptions;
  private readonly segment = new Line3();
  private readonly box = new Box3();
  private readonly triPoint = new Vector3();
  private readonly capPoint = new Vector3();
  private readonly move = new Vector3();
  private readonly delta = new Vector3();

  constructor(
    private readonly bvh: MeshBVH | null,
    opts: Partial<PlayerOptions> = {},
  ) {
    this.opts = { ...DEFAULT_OPTIONS, ...opts };
  }

  teleport(p: Vector3): void {
    this.position.copy(p);
    this.velocity.set(0, 0, 0);
    this.onGround = false;
  }

  eye(target = new Vector3()): Vector3 {
    return target.set(this.position.x, this.position.y + this.opts.eyeHeight, this.position.z);
  }

  step(dt: number, input: MoveInput): void {
    const n = this.opts.substeps;
    for (let i = 0; i < n; i++) this.substep(dt / n, input);
  }

  private substep(dt: number, input: MoveInput): void {
    const o = this.opts;
    const sin = Math.sin(input.yaw);
    const cos = Math.cos(input.yaw);
    // 前方 (−sin, 0, −cos)，右方 (cos, 0, −sin)
    this.move.set(-sin * input.forward + cos * input.right, 0, -cos * input.forward - sin * input.right);
    if (this.move.lengthSq() > 1) this.move.normalize();
    if (this.fly) {
      this.move.multiplyScalar(o.flySpeed);
      this.move.y = input.up * o.flySpeed;
      this.position.addScaledVector(this.move, dt);
      this.velocity.set(0, 0, 0);
      return;
    }
    this.move.multiplyScalar(input.run ? o.runSpeed : o.walkSpeed);
    if (this.onGround && input.jump) {
      this.velocity.y = o.jumpSpeed;
      this.onGround = false;
    }
    this.velocity.y -= o.gravity * dt;
    this.position.addScaledVector(this.move, dt);
    this.position.y += this.velocity.y * dt;
    this.collide(dt);
  }

  private collide(dt: number): void {
    if (!this.bvh) {
      this.onGround = false;
      return;
    }
    const r = this.opts.radius;
    const { segment: seg, box, triPoint, capPoint } = this;
    seg.start.set(this.position.x, this.position.y + r, this.position.z);
    seg.end.set(this.position.x, this.position.y + this.opts.height - r, this.position.z);
    box.makeEmpty().expandByPoint(seg.start).expandByPoint(seg.end);
    box.min.addScalar(-r);
    box.max.addScalar(r);
    this.bvh.shapecast({
      intersectsBounds: (b) => b.intersectsBox(box),
      intersectsTriangle: (tri) => {
        const dist = tri.closestPointToSegment(seg, triPoint, capPoint);
        if (dist < r) {
          const dir = capPoint.sub(triPoint).normalize();
          seg.start.addScaledVector(dir, r - dist);
          seg.end.addScaledVector(dir, r - dist);
        }
        return false;
      },
    });
    // 膠囊被推多少，腳底就跟著動多少；主要往上推就算站在地上
    this.delta.set(seg.start.x, seg.start.y - r, seg.start.z).sub(this.position);
    this.onGround = this.delta.y > Math.abs(dt * this.velocity.y * 0.25);
    const offset = Math.max(0, this.delta.length() - 1e-5);
    this.delta.normalize().multiplyScalar(offset);
    this.position.add(this.delta);
    if (this.onGround) {
      this.velocity.set(0, 0, 0);
    } else if (offset > 0) {
      this.delta.normalize();
      this.velocity.addScaledVector(this.delta, -this.delta.dot(this.velocity));
    }
  }
}
```

`viewer/src/input.ts`：

```ts
import type { MoveInput } from './player';

export interface KeyState {
  has(code: string): boolean;
}

export class Keys implements KeyState {
  private readonly down = new Set<string>();

  constructor(target: Window) {
    target.addEventListener('keydown', (e) => this.down.add(e.code));
    target.addEventListener('keyup', (e) => this.down.delete(e.code));
    target.addEventListener('blur', () => this.down.clear());
  }

  has(code: string): boolean {
    return this.down.has(code);
  }
}

const axis = (k: KeyState, neg: string, pos: string) => (k.has(pos) ? 1 : 0) - (k.has(neg) ? 1 : 0);

export function readMove(k: KeyState, yaw: number): MoveInput {
  return {
    forward: axis(k, 'KeyS', 'KeyW'),
    right: axis(k, 'KeyA', 'KeyD'),
    up: axis(k, 'KeyQ', 'KeyE') || (k.has('Space') ? 1 : 0),
    run: k.has('ShiftLeft') || k.has('ShiftRight'),
    jump: k.has('Space'),
    yaw,
  };
}
```

`viewer/src/loader.ts`：

```ts
import {
  BufferAttribute,
  BufferGeometry,
  type Group,
  type Material,
  type Mesh,
  MeshBasicMaterial,
  type Object3D,
  type Texture,
} from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { MeshBVH } from 'three-mesh-bvh';
import { parseSceneJson, type SceneJson } from './types';

export interface LoadedScene {
  info: SceneJson;
  render: Group;
  bvh: MeshBVH;
}

export async function loadScene(base: string, onProgress?: (msg: string) => void): Promise<LoadedScene> {
  const res = await fetch(`${base}/scene.json`);
  if (!res.ok) throw new Error(`讀不到 ${base}/scene.json（HTTP ${res.status}）`);
  const info = parseSceneJson(await res.json());
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  onProgress?.('載入場景網格…');
  const render = (await loader.loadAsync(`${base}/${info.render}`)).scene;
  toUnlit(render);
  onProgress?.('載入碰撞網格…');
  const collision = (await loader.loadAsync(`${base}/${info.collision}`)).scene;
  const bvh = new MeshBVH(collisionGeometryFrom(collision));
  return { info, render, bvh };
}

/** 掃描貼圖已經帶著現場光影：一律改成不受光照的材質。 */
export function toUnlit(root: Object3D): void {
  root.traverse((o) => {
    const mesh = o as Mesh;
    if (!mesh.isMesh) return;
    const old = mesh.material as Material & { map?: Texture | null };
    mesh.material = new MeshBasicMaterial({
      map: old.map ?? null,
      vertexColors: mesh.geometry.getAttribute('color') !== undefined,
    });
    old.dispose();
  });
}

/** 把所有 mesh 套上世界座標後合併成只有 position（Float32）的幾何，給 BVH 用。 */
export function collisionGeometryFrom(root: Object3D): BufferGeometry {
  root.updateMatrixWorld(true);
  const parts: BufferGeometry[] = [];
  root.traverse((o) => {
    const mesh = o as Mesh;
    if (!mesh.isMesh) return;
    const src = mesh.geometry.getAttribute('position');
    const pos = new Float32Array(src.count * 3);
    for (let i = 0; i < src.count; i++) {
      pos[i * 3] = src.getX(i);
      pos[i * 3 + 1] = src.getY(i);
      pos[i * 3 + 2] = src.getZ(i);
    }
    const g = new BufferGeometry();
    g.setAttribute('position', new BufferAttribute(pos, 3));
    if (mesh.geometry.index) g.setIndex(mesh.geometry.index.clone());
    g.applyMatrix4(mesh.matrixWorld);
    parts.push(g);
  });
  if (parts.length === 0) throw new Error('碰撞網格是空的');
  const allIndexed = parts.every((g) => g.index !== null);
  const merged = mergeGeometries(allIndexed ? parts : parts.map((g) => (g.index ? g.toNonIndexed() : g)), false);
  if (!merged) throw new Error('碰撞網格合併失敗');
  return merged;
}
```

`viewer/src/hud.ts`：

```ts
import type { Vector3 } from 'three';

const HELP = [
  '點畫面開始（滑鼠鎖定，Esc 放開）',
  'WASD 移動｜Shift 跑｜Space 跳',
  'F 飛行／走路（飛行時 E 上、Q 下）',
  'R 回出生點｜H 隱藏說明',
].join('\n');

export class Hud {
  private readonly info = document.createElement('div');
  private readonly help = document.createElement('div');
  private readonly center = document.createElement('div');
  private frames = 0;
  private lastT = 0;

  constructor(root: HTMLElement) {
    this.help.className = 'help';
    this.help.textContent = HELP;
    this.center.id = 'center';
    root.append(this.info, this.help);
    document.body.append(this.center);
  }

  status(msg: string): void {
    this.center.textContent = msg;
  }

  toggleHelp(): void {
    this.help.hidden = !this.help.hidden;
  }

  frame(now: number, pos: Vector3, fly: boolean, triangles: number): void {
    this.frames++;
    if (now - this.lastT < 500) return;
    const fps = (this.frames * 1000) / (now - this.lastT);
    this.frames = 0;
    this.lastT = now;
    this.info.textContent =
      `${fps.toFixed(0)} fps｜${(triangles / 1000).toFixed(0)}k 三角形｜${fly ? '飛行' : '走路'}\n` +
      `座標 ${pos.x.toFixed(1)}, ${pos.y.toFixed(1)}, ${pos.z.toFixed(1)}`;
  }
}

export function renderSceneList(root: HTMLElement, names: string[]): void {
  const list = document.createElement('div');
  list.id = 'list';
  const title = document.createElement('h2');
  title.textContent = names.length ? '選擇場景' : '還沒有場景：先跑 scan build（輸出在 data/build/）';
  list.append(title);
  for (const n of names) {
    const a = document.createElement('a');
    a.href = `?scene=${encodeURIComponent(n)}`;
    a.textContent = n;
    list.append(a);
  }
  root.append(list);
}
```

`viewer/src/style.css`：

```css
html,
body {
  margin: 0;
  height: 100%;
  overflow: hidden;
  background: #202428;
  color: #eee;
  font-family: -apple-system, 'PingFang TC', 'Heiti TC', sans-serif;
}
canvas {
  display: block;
}
#hud {
  position: fixed;
  top: 12px;
  left: 12px;
  pointer-events: none;
  font-size: 14px;
  line-height: 1.6;
  white-space: pre;
  text-shadow: 0 1px 2px #000;
}
#hud .help {
  margin-top: 8px;
  padding: 8px 10px;
  border-radius: 6px;
  background: rgba(0, 0, 0, 0.55);
}
#center {
  position: fixed;
  inset: 0;
  display: grid;
  place-items: center;
  pointer-events: none;
  font-size: 20px;
  text-shadow: 0 1px 3px #000;
}
#list {
  padding: 32px;
  font-size: 18px;
}
#list a {
  display: block;
  margin: 8px 0;
  color: #8cf;
}
```

`viewer/src/main.ts`：

```ts
import './style.css';
import { Color, Euler, PerspectiveCamera, Scene, Vector3, WebGLRenderer } from 'three';
import { PointerLockControls } from 'three/examples/jsm/controls/PointerLockControls.js';
import { Hud, renderSceneList } from './hud';
import { Keys, readMove } from './input';
import { loadScene } from './loader';
import { IDLE, Player } from './player';

async function main(): Promise<void> {
  const name = new URLSearchParams(location.search).get('scene');
  if (!name) {
    const res = await fetch('/scenes/index.json');
    renderSceneList(document.body, res.ok ? await res.json() : []);
    return;
  }
  const hud = new Hud(document.getElementById('hud')!);
  const renderer = new WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.setSize(innerWidth, innerHeight);
  document.body.append(renderer.domElement);
  const scene = new Scene();
  scene.background = new Color(0x202428);
  const camera = new PerspectiveCamera(75, innerWidth / innerHeight, 0.05, 500);
  camera.rotation.order = 'YXZ';

  hud.status(`載入 ${name}…`);
  const loaded = await loadScene(`/scenes/${encodeURIComponent(name)}`, (m) => hud.status(m));
  scene.add(loaded.render);
  hud.status('點畫面開始');

  const player = new Player(loaded.bvh);
  const spawn = new Vector3(...loaded.info.spawn.position);
  const respawn = () => {
    player.teleport(spawn);
    camera.rotation.set(0, loaded.info.spawn.yaw, 0);
  };
  respawn();

  const controls = new PointerLockControls(camera, renderer.domElement);
  renderer.domElement.addEventListener('click', () => controls.lock());
  controls.addEventListener('lock', () => hud.status(''));
  controls.addEventListener('unlock', () => hud.status('點畫面繼續'));
  const keys = new Keys(window);
  window.addEventListener('keydown', (e) => {
    if (e.code === 'KeyF') player.fly = !player.fly;
    if (e.code === 'KeyR') respawn();
    if (e.code === 'KeyH') hud.toggleHelp();
  });
  window.addEventListener('resize', () => {
    camera.aspect = innerWidth / innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight);
  });

  const euler = new Euler(0, 0, 0, 'YXZ');
  let last = performance.now();
  renderer.setAnimationLoop((now) => {
    const dt = Math.min((now - last) / 1000, 0.05);
    last = now;
    const yaw = euler.setFromQuaternion(camera.quaternion, 'YXZ').y;
    player.step(dt, controls.isLocked ? readMove(keys, yaw) : { ...IDLE, yaw });
    if (player.position.y < loaded.info.bounds.min[1] - 20) respawn();
    player.eye(camera.position);
    renderer.render(scene, camera);
    hud.frame(now, player.position, player.fly, renderer.info.render.triangles);
  });
}

main().catch((e: Error) => {
  document.body.textContent = `載入失敗：${e.message}`;
});
```

- [ ] **Step 5: 跑測試、型別檢查、build**

Run: `cd viewer && pnpm test && pnpm build`
Expected: 測試全部 PASS；`tsc --noEmit` 沒有錯；`vite build` 成功產生 `dist/`

- [ ] **Step 6: Commit**

```bash
git add viewer/package.json viewer/pnpm-lock.yaml viewer/tsconfig.json viewer/vite.config.ts viewer/index.html viewer/scenes-middleware.ts viewer/src viewer/tests
git commit -m "feat(viewer): 第一人稱漫遊（膠囊碰撞、重力、樓梯、飛行模式）"
```

---

### Task 12: 端到端（TUM）、現場文件、README

**前置：** RTAB-Map 已安裝（`/Applications/RTABMap.app` 或 `brew install rtabmap`），TUM `fr3/long_office_household` 已解壓到 `data/datasets/tum/rgbd_dataset_freiburg3_long_office_household/`。

**Files:**
- Create: `scripts/e2e-tum.sh`、`README.md`、`docs/現場SOP.md`、`docs/週一測試清單.md`

- [ ] **Step 1: 寫 `scripts/e2e-tum.sh`**

```bash
#!/usr/bin/env bash
# 沒有相機時的端到端測試：TUM fr3/long_office_household 走完整條管線。
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCAN="$ROOT/scan/.venv/bin/scan"
TUM="$ROOT/data/datasets/tum/rgbd_dataset_freiburg3_long_office_household"
NAME="tum-office"
[[ -d "$TUM" ]] || { echo "找不到 $TUM" >&2; exit 1; }

# 只清這個測試自己的輸出
rm -rf "$ROOT/data/rtabmap_in/$NAME" "$ROOT/data/export/$NAME" "$ROOT/data/build/$NAME"
rm -f "$ROOT/data/db/${NAME}_raw.db" "$ROOT/data/db/$NAME.db"
find "$ROOT/data/raw" -maxdepth 1 -type d -name "*_${NAME}-01" -exec rm -rf {} + 2>/dev/null || true

"$SCAN" record --fake "$TUM" --speed 2 --auto-start --no-preview --name "$NAME"
SEG="$(ls -d "$ROOT"/data/raw/*_"$NAME"-01 | tail -1)"
"$SCAN" convert "$SEG" --size 640x480 --out "$ROOT/data/rtabmap_in/$NAME"
"$SCAN" rtab record-images "$ROOT/data/rtabmap_in/$NAME" --out "$ROOT/data/db/${NAME}_raw.db"
"$SCAN" rtab reprocess "$ROOT/data/db/${NAME}_raw.db" --out "$ROOT/data/db/$NAME.db" --odom
"$SCAN" rtab export "$ROOT/data/db/$NAME.db" --out "$ROOT/data/export/$NAME" --max-polygons 300000 --texture-count 1
"$SCAN" rtab ate "$ROOT/data/export/$NAME/${NAME}_poses.txt" "$TUM/groundtruth.txt"
"$SCAN" build "$ROOT/data/export/$NAME" --name "$NAME"
pnpm --dir "$ROOT/viewer" build
echo "完成。看結果：在 viewer/ 開開發伺服器，網址 http://localhost:5173/?scene=$NAME"
```

- [ ] **Step 2: 跑端到端，修到全部通過**

Run: `bash scripts/e2e-tum.sh`
Expected: 每一步成功；ATE RMSE 印出來（RTAB-Map 在這個序列的公開結果約 2–5 cm；> 15 cm 代表管線某處有錯，要查）。把實際數字、各步驟耗時、產出檔案大小記到 `docs/週一測試清單.md` 的「已驗證」段。

遇到失敗依 `superpowers:systematic-debugging` 處理；RTAB-Map 工具行為跟本計畫寫的不同時，以實際行為為準並更新 `rtabmap/README.md`。

- [ ] **Step 3: 確認 viewer 能提供場景檔**

用 Bash 工具的 `run_in_background: true` 啟動 viewer 開發伺服器（在 `viewer/` 執行 package.json 的 `dev` script，port 5173），再用 curl 確認 `/scenes/index.json` 列出 `tum-office`、`/scenes/tum-office/scene.glb` 回 200，最後關掉伺服器。

- [ ] **Step 4: 寫 `docs/現場SOP.md`**

必須包含（白話、條列、能在手機上看）：出發前（充電、`doctor.command` 全 PASS、確認沒有其他相機程式、磁碟 > 100 GB）；架設（相機用 1/4 吋螺絲夾在螢幕上緣朝前、USB-C 線直插 Mac、不用 hub）；時機（沒人的時候、燈全開、先取得學校同意）；分段規則（一層樓一段、5–10 分鐘、每段開頭重掃上一段結尾約 1 分鐘、段名用「樓層-區域」）；走法（約 0.5 m/s、轉身要慢、離牆 1–4 m、避開白牆／玻璃／鏡子、樓梯上下慢慢掃、教室進去繞一圈再出來、每段最後回到起點）；跟丟怎麼辦（RTAB-Map 畫面變紅 → 停 → 退回上一個清楚的位置面向剛看過的東西 → 等它接回）；每段結束（Stop → Close database → 用段名存檔）；備援（`record.command`）；回家（`rtabmap/README.md` 的處理步驟）。

- [ ] **Step 5: 寫 `docs/週一測試清單.md`**

照順序、每項有「怎麼做／看到什麼算過／沒過怎麼辦」：
1. 關掉另外兩款遊戲；相機接 USB3。
2. `doctor.command`：全部 PASS；看 `data/doctor/doctor.png` 彩色與深度邊緣是否對齊；`data/doctor/device.json` 裡記下 `hw_d2c_color_640x480`（哪些 depth 解析度能硬體 D2C）、`color_ae_max`、`presets`。
3. 曝光設定會不會保留：`sudo scan/.venv/bin/scan camset --ae-max-ratio 0.3` → 再跑一次 doctor，看 `color_ae_max.now` 是否還是新值。
4. `start.command`：RTAB-Map 能不能開 336L、有沒有 IMU（狀態列）、幀率、CPU 溫度。不能開就記下錯誤訊息，改 `rtabmap/params.toml` 的 `OrbbecSDK\color_*`（例如 1280×720）再試。
5. 試掃：一間教室＋走廊約 3 分鐘、最後回到起點；看 loop 有沒有接上。
6. 當場處理：`scan rtab export` → `scan build` → viewer 走一圈。
7. RTAB-Map 不能用時：`record.command` 錄同一段 → `scan convert` → `scan rtab record-images` → `scan rtab reprocess --odom` → 同 6。
8. 把結果（能不能開、fps、溫度、loop 是否接上、模型好不好走）寫進這份清單的「週一結果」段。
加一段「已驗證（週一前，用 TUM）」：Step 2 的實際數字。

- [ ] **Step 6: 寫 `README.md`**

白話說明：這是什麼（一張流程圖）、你要做什麼（現場三個 .command 檔）、回家怎麼處理（指到 `rtabmap/README.md`）、漫遊怎麼開、資料夾在哪、開發與測試指令（`cd scan && uv run pytest`、`cd viewer && pnpm test && pnpm build`、`bash scripts/e2e-tum.sh`）、已知限制（336L 對 RTAB-Map 驅動未驗證、戶外品質差、隱私）。

- [ ] **Step 7: 全部測試再跑一次**

Run: `cd scan && uv run pytest -q && cd ../viewer && pnpm test && pnpm build`
Expected: 全部 PASS

- [ ] **Step 8: Commit**

```bash
git add scripts/e2e-tum.sh README.md docs/現場SOP.md docs/週一測試清單.md
git commit -m "docs: 現場 SOP、週一測試清單、README 與 TUM 端到端腳本"
```
