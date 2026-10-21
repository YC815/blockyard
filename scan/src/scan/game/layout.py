"""格局：從掃描網格量地板、天花板、房間主方向與牆的輪廓。"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np
import trimesh

WALL_BAND = (1.6, 2.2)  # 離地公尺：房間範圍只看這個高度以下（低於降板天花板）
PX = 0.02  # 平面圖一格幾公尺
SIMPLIFY = 0.12  # 牆輪廓折線的容許誤差（公尺）：粗一點，接近軸向的邊才會是長長一條


@dataclass
class Layout:
    floor_y: float
    yaw_deg: float  # 房間主方向：把 XZ 轉 −yaw 後牆跟軸對齊
    outline: np.ndarray  # 牆的內側輪廓（世界 XZ，逆時針，N×2）
    ceilings: list = field(default_factory=list)  # [(shapely 多邊形（世界 XZ）, 離地高度)]，低到高
    footprint: object = None  # 多房間（合併場景）或清單手寫牆線：整個地板範圍（shapely，世界 XZ，可有洞）；None 就用 outline


def sample(mesh: trimesh.Trimesh, n: int = 2_000_000, seed: int = 0):
    pts, fi = trimesh.sample.sample_surface_even(mesh, n, seed=seed)
    return pts, mesh.face_normals[fi]


def floor_height(pts, nrm) -> float:
    up = nrm[:, 1] > 0.95
    low = up & (pts[:, 1] < np.percentile(pts[up, 1], 30))
    return float(np.median(pts[low, 1]))


def main_yaw(nrm) -> float:
    """牆面法向量的水平角度 mod 90° 的峰值（度）。"""
    wall = np.abs(nrm[:, 1]) < 0.2
    ang = np.degrees(np.arctan2(nrm[wall, 2], nrm[wall, 0])) % 90
    hist, e = np.histogram(ang, 360, (0, 90))
    hist = np.convolve(np.r_[hist[-3:], hist, hist[:3]], np.ones(7) / 7, "valid")
    return float(e[np.argmax(hist)] + 0.125)


def _rot(yaw_deg: float) -> np.ndarray:
    c, s = np.cos(np.radians(yaw_deg)), np.sin(np.radians(yaw_deg))
    return np.array([[c, -s], [s, c]])


def to_room(xz, yaw_deg):
    """世界 XZ → 房間座標（牆跟軸對齊）。"""
    return np.asarray(xz) @ _rot(-yaw_deg).T


def to_world(uv, yaw_deg):
    return np.asarray(uv) @ _rot(yaw_deg).T


SUB_BANDS = 3  # 高度帶再切幾層：同一格至少兩層都有點才算牆（吊燈、偶爾高出的隔板只佔一層）
AXIS_TOL_DEG = 12.0  # 輪廓邊跟主方向差這麼多以內，就對齊成水平／垂直
SHORT_M, SHORT_TOL_DEG = 0.6, 35.0  # 短於 SHORT_M 的邊放寬到這個角度
MERGE_M = 0.08  # 相鄰兩條同向的軸對齊邊，座標差這麼多以內合成一條


def _occupancy(uv, o, shape):
    img = np.zeros(shape, np.uint8)
    ij = ((uv - o) / PX).astype(int)
    img[ij[:, 1], ij[:, 0]] = 1
    return cv2.dilate(img, np.ones((3, 3), np.uint8))


def _edges(poly: np.ndarray) -> list:
    """閉合折線 → 邊 [種類 'x'（x 固定的垂直邊）／'z'（z 固定的水平邊）／None, 固定座標, 起點, 終點, 長度]，相鄰同向且相近的合併。"""
    n = len(poly)
    edges = []
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        d = b - a
        ang = np.degrees(np.arctan2(abs(d[1]), abs(d[0])))
        tol = SHORT_TOL_DEG if np.linalg.norm(d) < SHORT_M else AXIS_TOL_DEG  # 短斜邊多半是簡化切出來的，不是斜牆
        kind = "z" if ang < tol else "x" if ang > 90 - tol else None
        fixed = (a[1] + b[1]) / 2 if kind == "z" else (a[0] + b[0]) / 2 if kind == "x" else 0.0
        edges.append([kind, fixed, a, b, np.linalg.norm(d)])
    merged = []
    for e in edges:
        if merged and e[0] and merged[-1][0] == e[0] and abs(merged[-1][1] - e[1]) < MERGE_M:
            m = merged[-1]
            m[1] = (m[1] * m[4] + e[1] * e[4]) / (m[4] + e[4])
            m[3], m[4] = e[3], m[4] + e[4]
        else:
            merged.append(e)
    if len(merged) > 1 and merged[0][0] and merged[0][0] == merged[-1][0] and abs(merged[0][1] - merged[-1][1]) < MERGE_M:
        m, e = merged[0], merged.pop()
        m[1] = (m[1] * m[4] + e[1] * e[4]) / (m[4] + e[4])
        m[2], m[4] = e[2], m[4] + e[4]
    return merged


def _vertices(edges: list) -> np.ndarray:
    out = []
    for i, e in enumerate(edges):
        f = edges[(i + 1) % len(edges)]
        j = e[3]  # 原本的接點
        if e[0] and f[0] and e[0] != f[0]:  # 垂直相交
            out.append([e[1], f[1]] if e[0] == "x" else [f[1], e[1]])
        elif e[0] and f[0]:  # 平行（牆面凹凸）：中間補一段垂直的
            out += ([[e[1], j[1]], [f[1], j[1]]] if e[0] == "x" else [[j[0], e[1]], [j[0], f[1]]])
        elif e[0]:
            out.append([e[1], j[1]] if e[0] == "x" else [j[0], e[1]])
        elif f[0]:
            out.append([f[1], j[1]] if f[0] == "x" else [j[0], f[1]])
        else:
            out.append(list(j))
    return np.array(out)


def regularize(poly: np.ndarray) -> np.ndarray:
    """房間座標的閉合折線：接近軸向的邊對齊成水平／垂直並合併，重算頂點；斜邊與弧線的頂點不動。"""
    return _vertices(_edges(poly))


SNAP_M = 0.35  # 軸向的邊在前後這麼遠內找牆面點最密的位置貼過去
SNAP_MIN_PTS = 200


def snap_to_walls(edges: list, wall_uv: np.ndarray, wall_n: np.ndarray) -> list:
    """每條軸向的邊：取法向量跟它垂直、沿邊方向落在邊範圍內、離邊 SNAP_M 內的牆面點，直方圖峰值當牆的位置。"""
    for e in edges:
        if not e[0]:
            continue
        ax = 0 if e[0] == "x" else 1  # 固定座標的軸
        lo, hi = sorted([e[2][1 - ax], e[3][1 - ax]])
        sel = (np.abs(wall_n[:, ax]) > 0.8) & (wall_uv[:, 1 - ax] > lo) & (wall_uv[:, 1 - ax] < hi) & (np.abs(wall_uv[:, ax] - e[1]) < SNAP_M)
        if sel.sum() < SNAP_MIN_PTS:
            continue
        hist, b = np.histogram(wall_uv[sel, ax], np.arange(e[1] - SNAP_M, e[1] + SNAP_M + 1e-9, 0.02))
        e[1] = float(b[np.argmax(hist)] + 0.01)
    return edges


DOOR_M = 1.0  # 比這窄的凸出（從門口漏到走廊的那一條）會被削掉


def wall_outline(pts, nrm, floor_y: float, yaw_deg: float) -> np.ndarray:
    """房間範圍＝2.2 m 以下掃到的一切（地板、家具、牆腳）補 60 cm 縫、填洞，再削掉窄於 DOOR_M 的凸出（門口外的走廊），
    取外輪廓、簡化、對齊主方向（世界 XZ）。不靠牆面點：牆在高處常掃得斷斷續續，從外面灌水會漏進室內。"""
    h = pts[:, 1] - floor_y
    sel = (h > -0.1) & (h < WALL_BAND[1])
    uv = to_room(pts[sel][:, [0, 2]], yaw_deg)
    o = uv.min(0) - 1.2
    W, H = ((uv.max(0) - o) / PX).astype(int) + 60
    img = _occupancy(uv, o, (H, W)) * 255
    img = cv2.morphologyEx(img, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31)))
    filled = img.copy()
    cv2.floodFill(filled, np.zeros((H + 2, W + 2), np.uint8), (0, 0), 128)
    inside = ((filled != 128) * 255).astype(np.uint8)
    k = int(DOOR_M / PX) | 1
    inside = cv2.morphologyEx(inside, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    cs, _ = cv2.findContours(inside, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)
    c = cv2.approxPolyDP(c, SIMPLIFY / PX, True)[:, 0].astype(float) * PX + o
    wall = (np.abs(nrm[:, 1]) < 0.2) & (h > 0.3) & (h < WALL_BAND[1])
    edges = snap_to_walls(_edges(c), to_room(pts[wall][:, [0, 2]], yaw_deg), to_room(nrm[wall][:, [0, 2]], yaw_deg))
    return to_world(_vertices(edges), yaw_deg)


FP_PX = 0.04  # 多房間平面圖一格幾公尺
FP_HOLE_M2 = 3.0  # 比這小的封閉空洞（桌子、櫃子底下沒掃到）填掉
FP_OPEN_M = 0.28  # 比這窄的凸出削掉（掃描邊緣的毛刺）
FP_MIN_M2 = 2.0  # 比這小的孤立區塊丟掉
FP_SIMPLIFY = 0.1
CARVE_BANDS = ((1.2, 1.8), (1.9, 2.3))  # 兩段都有垂直面的格子是牆（一路高到天花板）：刻掉，隔開只隔一道薄牆的兩個空間。
# 家具很少高過 1.9 m（自習桌隔板 1.35 m 不算）；門口上方只有門楣（只有高段），所以開著的門口不會被刻掉


def _ring(c: np.ndarray, o: np.ndarray, wall_uv, wall_n) -> np.ndarray | None:
    """平面圖輪廓（像素）→ 房間座標折線：簡化、接近軸向的邊拉直並貼到牆面點，弧形留成折線。"""
    c = cv2.approxPolyDP(c, FP_SIMPLIFY / FP_PX, True)[:, 0].astype(float) * FP_PX + o
    if len(c) < 3:
        return None
    return _vertices(snap_to_walls(_edges(c), wall_uv, wall_n))


def footprint(pts, nrm, floor_y: float, yaw_deg: float):
    """多房間的地板範圍（世界 XZ 的 shapely 幾何）：地板＋1.3 m 以下的朝上面（桌面、椅面）畫平面圖，填掉家具底下的小洞，
    削毛刺、丟碎塊。隔間牆、書櫃島沒有地板 → 留成邊界或洞，邊界就是牆。門口有地板，所以房間之間走得過去。"""
    from shapely import affinity
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    h = pts[:, 1] - floor_y
    base = ((nrm[:, 1] > 0.8) & (h > -0.1) & (h < 1.3)) | ((h > -0.1) & (h < 0.08))
    uv = to_room(pts[base][:, [0, 2]], yaw_deg)
    o = uv.min(0) - 1.0
    W, H = ((uv.max(0) - o) / FP_PX).astype(int) + 50
    img = np.zeros((H, W), np.uint8)
    ij = ((uv - o) / FP_PX).astype(int)
    img[ij[:, 1], ij[:, 0]] = 255
    img = cv2.morphologyEx(img, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    cs, hier = cv2.findContours(img, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    for i, c in enumerate(cs):
        if hier[0][i][3] >= 0 and cv2.contourArea(c) * FP_PX**2 < FP_HOLE_M2:
            cv2.drawContours(img, [c], -1, 255, -1)
    vert = np.abs(nrm[:, 1]) < 0.3
    wall_cells = np.ones((H, W), np.uint8)
    for lo, hi in CARVE_BANDS:
        band = np.zeros((H, W), np.uint8)
        q = ((to_room(pts[vert & (h > lo) & (h < hi)][:, [0, 2]], yaw_deg) - o) / FP_PX).astype(int)
        ok = (q[:, 0] >= 0) & (q[:, 0] < W) & (q[:, 1] >= 0) & (q[:, 1] < H)
        band[q[ok, 1], q[ok, 0]] = 1
        wall_cells &= band
    img[cv2.dilate(wall_cells, np.ones((3, 3), np.uint8)) > 0] = 0
    k = int(FP_OPEN_M / FP_PX) | 1
    img = cv2.morphologyEx(img, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    wall = (np.abs(nrm[:, 1]) < 0.2) & (h > 0.3) & (h < WALL_BAND[1])
    wall_uv, wall_n = to_room(pts[wall][:, [0, 2]], yaw_deg), to_room(nrm[wall][:, [0, 2]], yaw_deg)
    cs, hier = cv2.findContours(img, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    polys = []
    for i, c in enumerate(cs):
        if hier[0][i][3] >= 0 or cv2.contourArea(c) * FP_PX**2 < FP_MIN_M2:
            continue
        shell = _ring(c, o, wall_uv, wall_n)
        holes = []
        j = hier[0][i][2]
        while j >= 0:
            r = _ring(cs[j], o, wall_uv, wall_n)
            if r is not None and len(r) >= 3 and abs(cv2.contourArea(cs[j])) * FP_PX**2 >= 0.05:  # 規整後可能退化成線（3 cm 網格的小洞）
                holes.append(r)
            j = hier[0][j][0]
        if shell is not None and len(shell) >= 3:
            polys.append(Polygon(shell, holes).buffer(0))
    g = unary_union(polys)
    return affinity.rotate(g, yaw_deg, origin=(0, 0), use_radians=False)


def ceilings(pts, nrm, floor_y: float, outline: np.ndarray, yaw_deg: float, levels: int = 2, area=None):
    """朝下的面每 10 cm 一格取高度，分成 levels 層（1-D k-means）。最低一層是整個房間扣掉較高的區域。
    回傳 [(shapely 多邊形（世界 XZ）, 離地高度)]，低到高。"""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    down = nrm[:, 1] < -0.95
    h = pts[down, 1] - floor_y
    keep = h > 1.8
    h, uv = h[keep], to_room(pts[down][keep][:, [0, 2]], yaw_deg)
    centers = np.percentile(h, np.linspace(20, 80, levels))
    for _ in range(20):
        lab = np.argmin(np.abs(h[:, None] - centers[None]), 1)
        centers = np.array([np.median(h[lab == k]) if (lab == k).any() else centers[k] for k in range(levels)])
    order = np.argsort(centers)
    if area is not None:
        from shapely import affinity

        room = affinity.rotate(area, -yaw_deg, origin=(0, 0), use_radians=False)
    else:
        room = Polygon(to_room(outline, yaw_deg))
    cell = 0.1
    o = uv.min(0) - 0.3
    W, H = ((uv.max(0) - o) / cell).astype(int) + 4
    regions = []
    for k in order[1:]:
        img = np.zeros((H, W), np.uint8)
        ij = ((uv[lab == k] - o) / cell).astype(int)
        img[ij[:, 1], ij[:, 0]] = 255
        img = cv2.morphologyEx(img, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        img = cv2.morphologyEx(img, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        cs, _ = cv2.findContours(img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        polys = [Polygon(regularize(cv2.approxPolyDP(c, 1.0, True)[:, 0] * cell + o)).buffer(0) for c in cs if cv2.contourArea(c) * cell * cell >= 1.0]
        regions.append((unary_union(polys).intersection(room) if polys else Polygon(), float(centers[k])))
    higher = unary_union([r for r, _ in regions]) if regions else Polygon()
    out = [(room.difference(higher), float(centers[order[0]]))] + regions

    def world(g):
        from shapely import affinity
        return affinity.rotate(g, yaw_deg, origin=(0, 0), use_radians=False)

    return [(world(g), hh) for g, hh in out if not g.is_empty]


def measure(mesh: trimesh.Trimesh, multi: bool = False) -> Layout:
    """multi：合併場景（好幾間房間＋走廊）：牆是整個地板範圍的所有邊界（含柱子、書櫃島的洞），不是一圈外輪廓。"""
    pts, nrm = sample(mesh, 3_000_000 if multi else 2_000_000)
    fy = floor_height(pts, nrm)
    yaw = main_yaw(nrm)
    if not multi:
        outline = wall_outline(pts, nrm, fy, yaw)
        return Layout(fy, yaw, outline, ceilings(pts, nrm, fy, outline, yaw))
    fp = footprint(pts, nrm, fy, yaw)
    main = max(getattr(fp, "geoms", [fp]), key=lambda g: g.area)
    outline = np.array(main.exterior.coords)[:-1]
    return Layout(fy, yaw, outline, ceilings(pts, nrm, fy, outline, yaw, area=fp), footprint=fp)
