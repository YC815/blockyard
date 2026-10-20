"""scan share：給別人用自己的方法重建的精簡包。每段：成品模型、每秒一張最清楚的關鍵幀（去畸變）、對齊的深度、
每張的相機位姿（跟 scene.glb 同一套座標）；場景：合併模型＋各段座標換到場景座標的矩陣。不含原始錄影與 map.db。

座標：scene.glb 是 glTF（Y 上、單位公尺）。build 把 RTAB-Map 座標（z 上）換成 glTF 再依 IMU 校正水平：
world = level @ ROS_TO_GLTF。這裡用同樣的算法重算 world，並用 scene.json 的出生點驗證（差超過 1 cm 就停）。
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

import cv2
import numpy as np

from scan.paths import REPO

README = """校園 3D 掃描：分享包
==================

每個資料夾是一段錄影（段/）或幾段合併的場景（場景/）。

段/<段名>/
  scene.glb       成品網格（TSDF 融合＋原始照片烘的貼圖，貼圖是 WebP）。glTF 座標：Y 朝上、單位公尺、地板已校正水平。
  scene.json      範圍（bounds）、出生點等。
  frames.json     關鍵幀：每秒挑一張最清楚的。
                    camera.color：彩色照片的針孔內參（照片已去畸變）
                    camera.depth：深度圖的針孔內參（深度已對齊到彩色相機，只是解析度較小）
                    frames[i].c2w：相機 → 世界（scene.glb 的座標）的 4×4，列優先。
                                   相機座標是 OpenCV 慣例：x 右、y 下、z 朝前。
                    frames[i].time：錄影時間戳記（秒）
  images/         彩色照片 JPG（1280×720，已去畸變）
  depth/          深度 PNG（16-bit、單位毫米、0 = 沒有深度）。336L 雙目深度，2 m 內可信，越遠誤差越大；細桿（椅腳）常缺。

場景/<場景名>/
  scene.glb、scene.json   合併後的網格
  segments.json           每段「段座標 → 場景座標」的 4×4（列優先）：把該段 frames.json 的 c2w 左乘它，就是在場景座標下的位姿。

例：把某張照片的像素 (u, v) 和深度 d（公尺）投到世界座標
  p_cam = [(u - cx) / fx * d, (v - cy) / fy * d, d, 1]   （用 camera.depth 的內參，配 depth/ 裡的圖）
  p_world = c2w @ p_cam
"""


README_FRAMES = """校園 3D 掃描：關鍵幀包
==================

每個資料夾是一段錄影（段/<段名>/），從原始 30 fps 錄影每秒挑一張最清楚的。這包沒有模型與相機位姿（之後另外給）。

  frames.json   camera.color：彩色照片的針孔內參（照片已去畸變）
                camera.depth：深度圖的針孔內參（深度已對齊到彩色相機，只是解析度較小）
                frames[i].time：錄影時間戳記（秒），之後的位姿包用同一個時間戳記對應
  images/       彩色照片 JPG（1280×720，已去畸變），檔名＝時間戳記
  depth/        深度 PNG（16-bit、單位毫米、0 = 沒有深度），檔名同照片。336L 雙目深度，2 m 內可信，越遠誤差越大；細桿（椅腳）常缺。

像素 (u, v)、深度 d（公尺）→ 相機座標（OpenCV：x 右、y 下、z 前）：
  [(u - cx) / fx * d, (v - cy) / fy * d, d]   （用 camera.depth 的內參，配 depth/ 裡的圖）
"""


def _gltf_world(seg_dir: Path) -> np.ndarray:
    """RTAB-Map（z 上）→ scene.glb 座標，跟 scan build 一樣算（IMU 上方 → 水平校正）。"""
    from scan.build import _imu_up
    from scan.meshops import ROS_TO_GLTF, level_matrix

    model = seg_dir / "模型"
    up = ROS_TO_GLTF[:3, :3] @ np.asarray(_imu_up(seg_dir / "raw", model / "export", None), float)
    return level_matrix(up / np.linalg.norm(up)) @ ROS_TO_GLTF


def _check_spawn(model: Path, world: np.ndarray, first_base_pose: np.ndarray) -> None:
    want = np.array(json.loads((model / "scene.json").read_text())["spawn"]["position"])
    got = (world @ first_base_pose)[:3, 3]
    if np.linalg.norm(got - want) > 0.01:
        raise RuntimeError(f"{model}：重算的座標對不上 scene.json 的出生點（差 {np.linalg.norm(got - want) * 100:.1f} cm）")


def _base_poses(model: Path) -> tuple[list[float], np.ndarray]:
    from scan.meshio import find_mesh, find_poses, load_poses

    p = find_poses(find_mesh(model / "export"))
    stamps = [float(line.split()[0]) for line in p.read_text().splitlines() if line.strip() and not line.startswith("#")]
    return stamps, load_poses(p)


def _copy_model(model: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(model / "scene.json", out / "scene.json")
    tool = REPO / "viewer" / "node_modules" / ".bin" / "gltf-transform"
    if tool.exists():  # 只轉 WebP 貼圖、網格不壓：meshopt 壓過的 Blender 讀不了
        subprocess.run([str(tool), "webp", str(model / "scene.glb"), str(out / "scene.glb")], check=True, capture_output=True)
    else:
        shutil.copyfile(model / "scene.glb", out / "scene.glb")


def _intr(K, w: int, h: int) -> dict:
    return {"width": w, "height": h, "fx": K[0, 0], "fy": K[1, 1], "cx": K[0, 2], "cy": K[1, 2]}


def share_segment(seg_dir: Path, out: Path, every_s: float = 1.0, progress=print, frames_only: bool = False) -> int:
    """回傳關鍵幀張數。frames_only：只要原始錄影，不帶模型與位姿（從全部幀挑，不必先生成）。"""
    from scan.convert import stamp_name
    from scan.d2c import undistort
    from scan.fuse import FUSE_SIZE, match_frames, open_segs
    from scan.rtab import camera_poses

    model = seg_dir / "模型"
    (seg,) = open_segs([seg_dir / "raw"])
    if frames_only:
        world = None
        frames = [(seg, row, None) for row in seg.reader.frames]
    else:
        if not (model / "scene.glb").exists() or not (seg_dir / "map.db").exists():
            raise ValueError(f"{seg_dir.name} 還沒有正式模型")
        world = _gltf_world(seg_dir)
        _, base = _base_poses(model)
        _check_spawn(model, world, base[0])
        frames = match_frames([seg], camera_poses(seg_dir / "map.db"))
    # 每 every_s 秒挑最清楚的一張（拉普拉斯變異數，縮小算）
    best: dict[int, tuple[float, object, np.ndarray]] = {}
    t0 = float(stamp_name(frames[0][1]))
    for i, (_, row, T) in enumerate(frames):
        if i % 300 == 0:
            progress(f"{seg_dir.name}：挑幀 {i}/{len(frames)}")
        g = cv2.cvtColor(cv2.resize(seg.reader.color(row.idx), (640, 360)), cv2.COLOR_BGR2GRAY)
        sharp = cv2.Laplacian(g, cv2.CV_64F).var()
        k = int((float(stamp_name(row)) - t0) // every_s)
        if k not in best or sharp > best[k][0]:
            best[k] = (sharp, row, T)
    if not frames_only:
        _copy_model(model, out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    (out / "depth").mkdir(exist_ok=True)
    c = seg.color
    items = []
    for n, k in enumerate(sorted(best)):
        _, row, T = best[k]
        name = stamp_name(row)
        cv2.imwrite(str(out / "images" / f"{name}.jpg"), undistort(seg.reader.color(row.idx), seg.maps), [cv2.IMWRITE_JPEG_QUALITY, 90])
        cv2.imwrite(str(out / "depth" / f"{name}.png"), seg.aligner(seg.reader.depth(row.idx)))
        item = {"image": f"images/{name}.jpg", "depth": f"depth/{name}.png", "time": float(name)}
        if world is not None:
            item["c2w"] = np.round(world @ T, 6).tolist()
        items.append(item)
        if n % 200 == 0:
            progress(f"{seg_dir.name}：寫出 {n}/{len(best)}")
    info = {
        "camera": {
            "color": _intr(c.matrix(), c.width, c.height),
            "depth": {**_intr(seg.small.matrix(), *FUSE_SIZE), "unit": "mm"},
            "convention": "OpenCV（x 右、y 下、z 前）" + ("" if frames_only else "；c2w 是相機 → scene.glb 世界座標（Y 上、公尺）"),
        },
        "frames": items,
    }
    (out / "frames.json").write_text(json.dumps(info, ensure_ascii=False, indent=1))
    return len(items)


def segment_to_scene(scene_dir: Path, seg_root: Path) -> dict[str, np.ndarray]:
    """合併場景每段的「段 glTF 座標 → 場景 glTF 座標」4×4。用兩邊 export 的 base 位姿（同一個時間戳記）推出來。"""
    meta = json.loads((scene_dir / "場景.json").read_text())
    model = scene_dir / "模型"
    st_s, P_s = _base_poses(model)
    world_s = _gltf_world_scene(model, seg_root / meta["segments"][0])
    _check_spawn(model, world_s, P_s[0])
    by_stamp = {f"{t:.6f}": P for t, P in zip(st_s, P_s)}
    mats = {}
    for name in meta["segments"]:
        seg_dir = seg_root / name
        world = _gltf_world(seg_dir)
        st, P = _base_poses(seg_dir / "模型")
        A = [by_stamp[f"{t:.6f}"] @ np.linalg.inv(Q) for t, Q in zip(st, P) if f"{t:.6f}" in by_stamp]
        if not A:
            raise RuntimeError(f"{name} 的位姿在場景裡找不到")
        Am = A[len(A) // 2]
        spread = max(np.linalg.norm(a[:3, 3] - Am[:3, 3]) for a in A)
        if spread > 0.01:  # 合併是整段剛體搬過去，每一幀都該一樣
            raise RuntimeError(f"{name} 換到場景的矩陣不一致（差 {spread * 100:.1f} cm）")
        mats[name] = world_s @ Am @ np.linalg.inv(world)
    return mats


def share_scene(scene_dir: Path, seg_root: Path, out: Path) -> None:
    """合併場景：模型＋每段「段 glTF 座標 → 場景 glTF 座標」。"""
    meta = json.loads((scene_dir / "場景.json").read_text())
    mats = {k: np.round(v, 6).tolist() for k, v in segment_to_scene(scene_dir, seg_root).items()}
    _copy_model(scene_dir / "模型", out)
    (out / "segments.json").write_text(json.dumps({"order": meta["segments"], "segment_to_scene": mats}, ensure_ascii=False, indent=1))


def _gltf_world_scene(model: Path, first_seg: Path) -> np.ndarray:
    """合併場景的 build 用第一段的 IMU（merge-scenes.sh 的 --imu）。"""
    from scan.build import _imu_up
    from scan.meshops import ROS_TO_GLTF, level_matrix

    up = ROS_TO_GLTF[:3, :3] @ np.asarray(_imu_up(first_seg / "raw", model / "export", None), float)
    return level_matrix(up / np.linalg.norm(up)) @ ROS_TO_GLTF


def add_parser(sub) -> None:
    p = sub.add_parser("share", help="給別人重建用的精簡包：模型＋關鍵幀＋深度＋位姿（不含原始錄影）")
    p.add_argument("project", type=Path, help="專案資料夾（data/projects/<專案>）")
    p.add_argument("--segments", nargs="*", default=None, help="段資料夾名（預設：有正式模型的全部）")
    p.add_argument("--scenes", nargs="*", default=None, help="場景名（預設：有模型的全部）")
    p.add_argument("--out", type=Path, required=True, help="輸出 zip")
    p.add_argument("--frames-only", action="store_true", help="只要關鍵幀＋深度＋內參（從原始錄影挑，不用先生成模型，沒有位姿與模型）")
    p.set_defaults(run=run)


def run(args) -> int:
    proj = args.project
    frames_only = getattr(args, "frames_only", False)
    done = (lambda d: (d / "raw" / "frames.csv").exists()) if frames_only else (lambda d: (d / "模型" / "scene.glb").exists())
    segs = args.segments if args.segments is not None else sorted(d.name for d in (proj / "段").iterdir() if done(d))
    scenes = [] if frames_only else args.scenes if args.scenes is not None else sorted(d.name for d in (proj / "場景").iterdir() if (d / "模型" / "scene.glb").exists())
    with tempfile.TemporaryDirectory(dir=args.out.parent) as d:
        root = Path(d) / args.out.stem
        root.mkdir()
        (root / "README.txt").write_text(README_FRAMES if frames_only else README)
        for s in segs:
            n = share_segment(proj / "段" / s, root / "段" / s, progress=lambda m: print(m, flush=True), frames_only=frames_only)
            print(f"{s}：{n} 張關鍵幀", flush=True)
        for s in scenes:
            share_scene(proj / "場景" / s, proj / "段", root / "場景" / s)
            print(f"場景 {s}：完成", flush=True)
        tmp = args.out.with_suffix(".partial.zip")
        with zipfile.ZipFile(tmp, "w") as z:
            for f in sorted(root.rglob("*")):
                if f.is_file():  # JPG／PNG／GLB 本身已壓縮，只壓文字檔
                    comp = zipfile.ZIP_DEFLATED if f.suffix in (".json", ".txt") else zipfile.ZIP_STORED
                    z.write(f, f.relative_to(root.parent), compress_type=comp)
        tmp.replace(args.out)
    print(f"完成：{args.out}（{args.out.stat().st_size / 1e9:.2f} GB）")
    return 0
