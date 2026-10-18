"""網格運算：座標轉換、地板校正、碎片清理、切塊、減面。純 numpy/scipy，不碰檔案。"""

from __future__ import annotations

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial.transform import Rotation

ROS_TO_GLTF = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], dtype=np.float64)  # (x,y,z)→(x,z,−y)
UP = np.array([0.0, 1.0, 0.0])
MAX_TILT_DEG = 25.0  # 估地板方向時，只看法向量離「上」不超過這個角度的面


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


def find_up(
    vertices: np.ndarray, faces: np.ndarray, max_tilt_deg: float = MAX_TILT_DEG, tol_deg: float = 0.1, max_iter: int = 10
) -> np.ndarray:
    """迭代版 estimate_up，回傳原座標下的單位向量。
    estimate_up 只看離 +Y 不超過 max_tilt_deg 的面，估出來會被錐的邊界拉回 +Y：初始傾斜越接近錐角，低估越多。
    這裡每輪先把頂點轉到目前估的上方，再估一次剩下的偏差、換回原座標累積；這一輪的修正量 < tol_deg 就停。"""
    up = UP.copy()
    for _ in range(max_iter):
        r = rotation_between(up, UP)
        new = r.T @ estimate_up(vertices @ r.T, faces, max_tilt_deg)
        new /= np.linalg.norm(new)
        step = np.degrees(np.arccos(np.clip(up @ new, -1, 1)))
        up = new
        if step < tol_deg:
            break
    return up


def flat_fraction(vertices: np.ndarray, faces: np.ndarray, up: np.ndarray, max_tilt_deg: float = MAX_TILT_DEG) -> float:
    """法向量離 up（或 −up，天花板也算）不超過 max_tilt_deg 的面，占總面積的比例。"""
    n, area = face_normals_areas(vertices, faces)
    total = area.sum()
    if total == 0:
        return 0.0
    near = np.abs(n @ (up / np.linalg.norm(up))) >= np.cos(np.radians(max_tilt_deg))
    return float(area[near].sum() / total)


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
