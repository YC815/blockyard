"""scan build：RTAB-Map 匯出的網格 → 遊戲資產（scene.glb＋collision.glb＋scene.json）。"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import trimesh

from scan.meshio import Part, find_mesh, find_poses, load_parts, load_poses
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


def build(source, out_dir, name, poses_path=None, tile_m=10.0, min_area=0.25, collision_faces=300_000, progress=print) -> dict:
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
    """用 viewer/ 裡的 gltf-transform 把 GLB 的貼圖轉 WebP、網格做 meshopt 壓縮。沒裝就回 False。"""
    tool = REPO / "viewer" / "node_modules" / ".bin" / "gltf-transform"
    if not tool.exists():
        return False
    tmp = path.with_suffix(".tmp.glb")
    subprocess.run([str(tool), "webp", str(path), str(tmp)], check=True)
    subprocess.run([str(tool), "meshopt", str(tmp), str(path)], check=True)
    tmp.unlink()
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
    p.set_defaults(run=run)


def run(args) -> int:
    out = args.out or DATA / "build" / args.name
    try:
        build(args.source, out, args.name, args.poses, args.tile, args.min_area, args.collision_faces)
        if args.pack:
            print("已壓縮 scene.glb" if pack_glb(out / "scene.glb") else "找不到 gltf-transform：cd viewer && pnpm install")
    except (OSError, ValueError) as e:
        print(f"建置失敗：{e}")
        return 2
    return 0
