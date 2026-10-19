"""scan build：RTAB-Map 匯出的網格 → 遊戲資產（scene.glb＋collision.glb＋scene.json）。"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import trimesh

from scan.meshio import Part, find_mesh, find_poses, load_parts, load_poses
from scan.meshops import (
    MAX_TILT_DEG,
    ROS_TO_GLTF,
    UP,
    find_up,
    flat_fraction,
    keep_large_components,
    level_matrix,
    merge_positions,
    simplify,
    submesh,
    tile_groups,
    transform_points,
)
from scan.imu import map_up
from scan.paths import DATA, REPO
from scan.rawfmt import SegmentReader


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


JPEG_QUALITY = 95  # RTAB-Map 用 OpenCV 預設寫貼圖，本來就是 95
_TEXTURE_ATTRS = ("image", "baseColorTexture", "emissiveTexture", "normalTexture", "occlusionTexture", "metallicRoughnessTexture")


def _textures(material) -> list:
    """材質掛著的 PIL 貼圖：OBJ 的 SimpleMaterial.image、GLB 的 PBRMaterial.*Texture。"""
    found = (getattr(material, attr, None) for attr in _TEXTURE_ATTRS)
    return [img for img in found if img is not None]


def _has_texture(material) -> bool:
    """材質有沒有真的底色貼圖。.mtl 讀不到時 trimesh 會塞一張 2×2 的預設圖（empty_material），那不算。"""
    base = (getattr(material, attr, None) for attr in ("image", "baseColorTexture"))
    return any(img is not None and img.size != (2, 2) for img in base)


def _require_textures(parts: list[Part], source: Path) -> None:
    """有 UV 卻沒有貼圖 = .mtl 或貼圖檔讀不到。不擋的話會靜靜輸出一個灰色場景。"""
    if any(p.uv is not None and not _has_texture(p.material) for p in parts):
        raise ValueError(f"{source} 的貼圖讀不到：檢查 .mtl 與貼圖檔是否和 .obj 在同一個資料夾")


def _set_jpeg_quality(scene: trimesh.Scene) -> None:
    """trimesh 輸出 GLB 時會用 PIL 預設品質（75）把 JPEG 貼圖整張重壓一次。scene.glb 是母檔，有損壓縮只在 --pack 做一次，
    所以先把 JPEG 的輸出品質定在 95；Image.save 會讀圖片自己的 encoderinfo。"""
    for mesh in scene.geometry.values():
        for img in _textures(getattr(mesh.visual, "material", None)):
            if img.format == "JPEG":
                img.encoderinfo = {"quality": JPEG_QUALITY}


def _level_notes(vertices: np.ndarray, faces: np.ndarray, up: np.ndarray, level_deg: float) -> list[str]:
    """校正可能不可靠的兩種情況。校正只看離「上」不超過 MAX_TILT_DEG 的面，歪得更多時要請人看一眼。"""
    notes = []
    if level_deg > MAX_TILT_DEG:
        notes.append(
            f"注意：傾斜 {level_deg:.1f}° 超過 {MAX_TILT_DEG:.0f}°，可能校正錯了，請在網頁確認地板是水平的（備援錄影每段開頭要讓相機水平對前方）"
        )
    flat = flat_fraction(vertices, faces, up)
    if flat < 0.05:
        notes.append(f"注意：找不到明顯的地板（近水平的面只占 {100 * flat:.0f}%），地板可能沒校正對，請在網頁確認地板是水平的")
    return notes


def _spawn(poses: np.ndarray, world: np.ndarray, bmin: np.ndarray, bmax: np.ndarray) -> dict:
    if len(poses):
        m = world @ poses[0]
        fwd = m[:3, :3] @ np.array([1.0, 0.0, 0.0])  # RTAB-Map 機體座標 x 朝前
        return {"position": _r3(m[:3, 3]), "yaw": round(float(np.arctan2(-fwd[0], -fwd[2])), 6)}  # 弧度要 6 位：4 位會讓 −π/2 差 3.7e-6
    c = (bmin + bmax) / 2
    return {"position": _r3([c[0], bmin[1] + 1.7, c[2]]), "yaw": 0.0}


def _check_replaceable(out_dir: Path) -> None:
    """重跑 build 覆蓋上一次的結果是正常用法；但 --out 手誤指到別的資料夾（例如輸入）時不能整個刪掉。"""
    if out_dir.exists() and not (out_dir / "scene.json").exists() and any(out_dir.iterdir()):
        raise ValueError(f"{out_dir} 已存在，而且不是 scan build 的輸出（沒有 scene.json），不會覆蓋")


def _publish(out_dir: Path, scene: trimesh.Scene, collision: trimesh.Trimesh, info: dict) -> None:
    """全部寫進旁邊的 .partial，寫完才換成 out_dir；任何例外（含 Ctrl-C）都整個刪掉，舊的 out_dir 原封不動。"""
    tmp = out_dir.with_name(out_dir.name + ".partial")
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        tmp.mkdir(parents=True)
        scene.export(tmp / "scene.glb")
        collision.export(tmp / "collision.glb")
        (tmp / "scene.json").write_text(json.dumps(info, indent=2, ensure_ascii=False))
        if out_dir.exists():
            shutil.rmtree(out_dir)
        tmp.rename(out_dir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def build(
    source, out_dir, name, poses_path=None, tile_m=10.0, min_area=0.25, collision_faces=300_000, progress=print, up=None
) -> dict:
    """up：RTAB-Map 座標（z 上）的上方向量，通常來自 IMU（scan.imu.start_up）；None 時找地板估。"""
    source, out_dir = Path(source), Path(out_dir)
    _check_replaceable(out_dir)
    mesh_path = find_mesh(source)
    poses_path = Path(poses_path) if poses_path else find_poses(mesh_path)
    if poses_path is not None and not poses_path.is_file():
        raise FileNotFoundError(f"找不到軌跡檔 {poses_path}")
    poses = load_poses(poses_path) if poses_path else np.zeros((0, 4, 4))  # 先讀：壞檔不用等網格處理完才發現
    if not len(poses):
        progress("沒有可用的相機軌跡，出生點改放場景中央")
    parts = load_parts(mesh_path)
    _require_textures(parts, mesh_path)
    progress(f"讀到 {len(parts)} 個材質、{sum(len(p.faces) for p in parts)} 個面")

    for p in parts:  # RTAB-Map（z 上）→ glTF（Y 上）
        p.vertices = transform_points(p.vertices, ROS_TO_GLTF)
    allv, allf = _concat(parts)
    floor_up = find_up(allv, allf)
    imu_used = up is not None  # IMU 量的是重力，沒有找地板的 25° 上限
    if up is None:
        up = floor_up
    else:
        up = ROS_TO_GLTF[:3, :3] @ np.asarray(up, float)
        up /= np.linalg.norm(up)
        diff = float(np.degrees(np.arccos(np.clip(up @ floor_up, -1, 1))))
        progress(f"用 IMU 的重力方向校正（和找地板估的差 {diff:.1f}°）")
    level = level_matrix(up)
    level_deg = float(np.degrees(np.arccos(np.clip(up @ UP, -1, 1))))
    for p in parts:
        p.vertices = transform_points(p.vertices, level)
    world = level @ ROS_TO_GLTF
    progress(f"地板傾斜 {level_deg:.2f}°" + ("，已校正" if level_deg >= 0.5 else ""))
    for note in _level_notes(allv, allf, up, 0.0 if imu_used else level_deg):
        progress(note)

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

    _set_jpeg_quality(scene)
    cv, cf = simplify(*merge_positions(*_concat(kept)), collision_faces)
    bmin, bmax = cv.min(0), cv.max(0)

    info = {
        "version": 1,
        "name": name,
        "up": "+Y",
        "unit": "m",
        "render": "scene.glb",
        "collision": "collision.glb",
        "spawn": _spawn(poses, world, bmin, bmax),
        "bounds": {"min": _r3(bmin), "max": _r3(bmax)},
        "tiles": [{"name": t["name"], "min": _r3(t["min"]), "max": _r3(t["max"]), "faces": t["faces"]} for t in sorted(tiles.values(), key=lambda t: t["name"])],
        "stats": {
            "renderFaces": sum(len(p.faces) for p in kept),
            "collisionFaces": int(len(cf)),
            "removedFaces": removed,
            "levelDeg": round(level_deg, 3),
        },
    }
    _publish(out_dir, scene, trimesh.Trimesh(cv, cf, process=False), info)
    progress(f"完成：{out_dir}（{len(tiles)} 塊、{info['stats']['renderFaces']} 面，碰撞 {len(cf)} 面）")
    return info


def pack_glb(path: Path) -> bool:
    """用 viewer/ 裡的 gltf-transform 把 GLB 的貼圖轉 WebP、網格做 meshopt 壓縮。沒裝就回 False。
    兩步都寫到同資料夾的暫存檔，全部成功才換掉原檔：中途失敗（含 Ctrl-C）時原本的 GLB 位元組不變，暫存檔也會清掉。"""
    tool = REPO / "viewer" / "node_modules" / ".bin" / "gltf-transform"
    if not tool.exists():
        return False
    webp, packed = path.with_suffix(".webp.tmp.glb"), path.with_suffix(".packed.tmp.glb")
    try:
        subprocess.run([str(tool), "webp", str(path), str(webp)], check=True)
        subprocess.run([str(tool), "meshopt", str(webp), str(packed)], check=True)
        os.replace(packed, path)
    finally:
        webp.unlink(missing_ok=True)
        packed.unlink(missing_ok=True)
    return True


def _finite(s: str) -> float:
    try:
        x = float(s)
    except ValueError:
        return math.nan
    return x if math.isfinite(x) else math.nan


def _tile(s: str) -> float:
    x = _finite(s)
    if not x > 0:  # 寫成 not > 而不是 <=，NaN 才會被擋下
        raise argparse.ArgumentTypeError("--tile 要是大於 0 的數字（公尺）")
    return x


def _min_area(s: str) -> float:
    x = _finite(s)
    if not x >= 0:
        raise argparse.ArgumentTypeError("--min-area 要是 0 以上的數字（平方公尺）")
    return x


def _collision_faces(s: str) -> int:
    if not s.isdecimal() or int(s) < 4:
        raise argparse.ArgumentTypeError("--collision-faces 要是 4 以上的整數")
    return int(s)


def add_parser(sub) -> None:
    p = sub.add_parser("build", help="RTAB-Map 匯出 → 遊戲資產（scene.glb、collision.glb、scene.json）")
    p.add_argument("source", type=Path, help="rtabmap-export 輸出的資料夾或網格檔")
    p.add_argument("--name", required=True, help="場景名稱（viewer 網址用）")
    p.add_argument("--out", type=Path, help="輸出資料夾（預設 data/build/<name>）")
    p.add_argument("--poses", type=Path, help="相機軌跡檔（預設在 source 資料夾找 *poses*.txt）")
    p.add_argument("--tile", type=_tile, default=10.0, help="切塊邊長（公尺）")
    p.add_argument("--min-area", type=_min_area, default=0.25, help="小於這個面積（m²）的不相連碎片會被刪掉")
    p.add_argument("--collision-faces", type=_collision_faces, default=300_000, help="碰撞網格目標面數")
    p.add_argument("--pack", action="store_true", help="用 gltf-transform 壓縮 scene.glb（需先在 viewer/ 跑 pnpm install）")
    p.add_argument("--imu", type=Path, help="原始錄影資料夾（data/raw/<段>）：用每個位姿當下的加速度決定上方，不找地板")
    p.set_defaults(run=run)


def _pack(glb: Path) -> int:
    tail = "（沒壓縮的 scene.glb 還在，可以直接用）"
    try:
        packed = pack_glb(glb)
    except subprocess.CalledProcessError as e:
        print(f"壓縮失敗：gltf-transform 結束碼 {e.returncode}{tail}")
        return 2
    except OSError as e:  # 工具在，但跑不起來（沒有執行權限、格式錯誤…）
        print(f"壓縮失敗：{e}{tail}")
        return 2
    if not packed:
        print(f"壓縮失敗：找不到 gltf-transform，先 cd viewer && pnpm install{tail}")
        return 2
    print("已壓縮 scene.glb")
    return 0


def _imu_up(seg_dir: Path, source: Path, poses_path: Path | None):
    """每個位姿當下的 IMU 上方轉到地圖座標取中位數。要軌跡檔的時間戳記（rtabmap-export --poses 的第一欄）。"""
    poses_path = poses_path or find_poses(find_mesh(source))
    if poses_path is None:
        raise ValueError("--imu 需要相機軌跡檔（*poses*.txt）")
    stamps = [float(line.split()[0]) for line in Path(poses_path).read_text().splitlines() if line.strip() and not line.startswith("#")]
    return map_up(SegmentReader(seg_dir), stamps, load_poses(poses_path)[:, :3, :3])


def run(args) -> int:
    out = args.out or DATA / "build" / args.name
    try:
        up = _imu_up(args.imu, args.source, args.poses) if args.imu else None
        build(args.source, out, args.name, args.poses, args.tile, args.min_area, args.collision_faces, up=up)
    except (OSError, ValueError) as e:
        print(f"建置失敗：{e}")
        return 2
    return _pack(out / "scene.glb") if args.pack else 0
