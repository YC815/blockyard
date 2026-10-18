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
