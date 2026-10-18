"""scan convert：備援原始資料 → RTAB-Map 的 RGB-D 影像輸入（rgb_sync/、depth_sync/、calibration.yaml）。

color 先去畸變再縮到輸出尺寸；depth 用軟體 D2C 對齊到去畸變後的 color。所以 calibration.yaml 的畸變係數是 0。
"""

from __future__ import annotations

import argparse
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
    if every < 1:
        raise ValueError("every 要是 1 以上")
    if min(size) < 1:
        raise ValueError("size 的寬跟高都要大於 0")
    seg_dir, out_dir = Path(seg_dir), Path(out_dir)
    r = SegmentReader(seg_dir)
    if r.skipped:
        progress(f"frames.csv 有 {r.skipped} 行壞掉，已略過")
    if not r.frames:
        raise ValueError(f"{seg_dir} 沒有任何幀")
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"{out_dir} 已存在且不是空的")
    # 全部寫進旁邊的 .partial，寫完才換成 out_dir；任何例外（含 Ctrl-C）都整個刪掉，不留半成品
    tmp = out_dir.with_name(out_dir.name + ".partial")
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        n = _write_output(r, seg_dir, tmp, size, every, progress)
        if out_dir.exists():
            out_dir.rmdir()  # 前面已確認是空的
        tmp.rename(out_dir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return n


def _imwrite(path: Path, img, params=()) -> None:
    # OpenCV 寫檔失敗（磁碟滿、EFBIG 等）只回 False，不丟例外，要自己檢查
    if not cv2.imwrite(str(path), img, list(params)):
        raise OSError(f"寫不進 {path}")


def _first_color(r: SegmentReader, frames):
    for row in frames:
        try:
            return r.color(row.idx)
        except (OSError, ValueError):
            pass
    return None


def _write_output(r: SegmentReader, seg_dir: Path, out_dir: Path, size, every: int, progress) -> int:
    color = r.calib.color.intrinsics
    frames = r.frames[::every]
    first = _first_color(r, frames)
    if first is not None and first.shape[:2] != (color.height, color.width):  # 設定錯誤，不是壞幀
        h, w = first.shape[:2]
        raise ValueError(f"color 影像 {w}x{h} 和 calib.json 的 {color.width}x{color.height} 不一致")
    rgb_dir, depth_dir = out_dir / "rgb_sync", out_dir / "depth_sync"
    rgb_dir.mkdir(parents=True)
    depth_dir.mkdir()
    out_intr = color.scaled(*size)
    maps = undistort_maps(color, r.calib.color.distortion)
    aligner = DepthAligner(r.calib.depth, r.calib.depth_to_color, out_intr)
    n = bad = 0
    for row in frames:
        name = stamp_name(row)
        if (rgb_dir / f"{name}.jpg").exists():
            progress(f"略過重複時間戳 {name}（幀 {row.idx}）")
            continue
        try:  # 斷電時列可能寫進去了、影像檔卻是空的或截斷的：讀不到就略過這一幀，兩邊都不寫
            img, depth = r.color(row.idx), r.depth(row.idx)
        except (OSError, ValueError):
            bad += 1
            continue
        bgr = undistort(img, maps)
        if (bgr.shape[1], bgr.shape[0]) != tuple(size):
            bgr = cv2.resize(bgr, tuple(size), interpolation=cv2.INTER_AREA)
        _imwrite(rgb_dir / f"{name}.jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 95])
        _imwrite(depth_dir / f"{name}.png", aligner(depth))
        n += 1
        if n % 300 == 0:
            progress(f"{n}/{len(frames)}")
    if bad:
        progress(f"略過 {bad} 幀讀不到的影像")
    if n == 0:
        raise ValueError(f"{seg_dir} 的影像都讀不到")
    (out_dir / "calibration.yaml").write_text(calibration_yaml(out_intr))
    for f in ("accel.csv", "gyro.csv", "meta.json", "calib.json"):
        if (seg_dir / f).exists():
            shutil.copy(seg_dir / f, out_dir / f"raw_{f}")
    return n


def _every(s: str) -> int:
    if not s.isdecimal() or int(s) < 1:
        raise argparse.ArgumentTypeError("--every 要是 1 以上的整數")
    return int(s)


def _size(s: str) -> tuple[int, int]:
    parts = s.lower().split("x")
    if len(parts) == 2 and all(p.isdecimal() and int(p) > 0 for p in parts):
        return int(parts[0]), int(parts[1])
    raise argparse.ArgumentTypeError("--size 要寫成 寬x高，例如 640x360")


def add_parser(sub) -> None:
    p = sub.add_parser("convert", help="備援資料轉成 RTAB-Map 輸入")
    p.add_argument("segment", type=Path, help="data/raw/ 底下的一段")
    p.add_argument("--out", type=Path, help="輸出資料夾（預設 data/rtabmap_in/<段>）")
    p.add_argument("--size", type=_size, default=(640, 360), help="輸出解析度，預設 640x360")
    p.add_argument("--every", type=_every, default=1, help="每 N 幀取 1 幀")
    p.set_defaults(run=run)


def run(args) -> int:
    out = args.out or DATA / "rtabmap_in" / args.segment.name
    try:
        n = convert(args.segment, out, size=args.size, every=args.every)
    except (OSError, ValueError) as e:
        print(f"轉檔失敗：{e}")
        return 2
    print(f"完成：{n} 幀 → {out}")
    return 0
