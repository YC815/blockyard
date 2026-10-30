"""把格局與家具組成 glTF 網格：材質用名字對應（顏色或可平鋪的照片貼圖），UV 依世界尺寸算，貼圖一張代表 tile 公尺。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image

from scan.game.layout import to_room


@dataclass
class Mat:
    color: tuple[float, float, float] = (0.8, 0.8, 0.8)  # 線性 0–1（有貼圖時乘上去，通常白色）
    texture: Path | None = None
    tile: float = 1.0  # 貼圖一張代表幾公尺
    roughness: float = 0.8
    metallic: float = 0.0
    emissive: tuple[float, float, float] = (0.0, 0.0, 0.0)  # 燈罩發光
    alpha: float = 1.0  # <1：半透明（玻璃）
    uv_yaw: float | None = None  # 平鋪貼圖的方向跟房間座標走（房間偏航角，度）：木地板要順著牆，不是順著世界座標
    uv_frame: tuple | None = None  # (左下角, 往右, 往上, 寬, 高)（世界）：整張貼圖剛好貼滿這個長方形（照片方塊的正面），不平鋪

    def pbr(self):
        tex = Image.open(self.texture).convert("RGB") if self.texture else None
        return trimesh.visual.material.PBRMaterial(
            baseColorFactor=[*self.color, self.alpha], baseColorTexture=tex, roughnessFactor=self.roughness, metallicFactor=self.metallic,
            emissiveFactor=list(self.emissive), alphaMode="BLEND" if self.alpha < 1 else None,
        )


@dataclass
class Parts:
    """依材質分組的網格。add 的網格是世界座標；UV 用 box 投影（依法向量選平面）自動算。"""

    meshes: dict[str, list[trimesh.Trimesh]] = field(default_factory=dict)

    def add(self, mat: str, mesh: trimesh.Trimesh) -> None:
        self.meshes.setdefault(mat, []).append(mesh)

    def scene(self, mats: dict[str, Mat]) -> trimesh.Scene:
        sc = trimesh.Scene()
        for name, ms in self.meshes.items():
            m = trimesh.util.concatenate(ms)
            mat = mats[name]
            uv = frame_uv(m, *mat.uv_frame) if mat.uv_frame else box_uv(m, mat.tile, mat.uv_yaw)
            m.visual = trimesh.visual.TextureVisuals(uv=uv, material=mat.pbr())
            sc.add_geometry(m, geom_name=name, node_name=name)
        return sc

    def collision(self) -> trimesh.Trimesh:
        return trimesh.util.concatenate([m for ms in self.meshes.values() for m in ms])


def box_uv(m: trimesh.Trimesh, tile: float, yaw: float | None = None) -> np.ndarray:
    """每個頂點依所在面的法向量選投影平面（Y 上：XZ；X 向：ZY；Z 向：XY），UV＝世界座標 ÷ tile。
    面之間共用頂點時會互相干擾，所以先把頂點拆開（每個面自己三個頂點）。"""
    m.unmerge_vertices()
    n = np.repeat(m.face_normals, 3, axis=0)
    v = m.vertices[m.faces.reshape(-1)]
    ax = np.argmax(np.abs(n), axis=1)
    uv = np.where(ax[:, None] == 1, v[:, [0, 2]], np.where(ax[:, None] == 0, v[:, [2, 1]], v[:, [0, 1]]))
    out = np.zeros((len(m.vertices), 2))
    out[m.faces.reshape(-1)] = uv / tile
    if yaw is not None:
        out = to_room(out, yaw)
    return out


def slab(poly_xz: np.ndarray, y0: float, y1: float) -> trimesh.Trimesh:
    """XZ 多邊形（世界座標）在 y0–y1 之間擠出的實心板。"""
    from shapely.geometry import Polygon

    m = trimesh.creation.extrude_polygon(Polygon(poly_xz), y1 - y0)  # 在 XY 平面擠出 Z
    # (x, y, z) → (x, z+y0, y)：XY 平面放到 XZ，Z 方向變成 Y
    m.vertices = np.c_[m.vertices[:, 0], m.vertices[:, 2] + y0, m.vertices[:, 1]]
    m.invert() if m.volume < 0 else None
    return m


def frame_uv(m: trimesh.Trimesh, origin, right, up, w: float, h: float) -> np.ndarray:
    d = m.vertices - np.asarray(origin, float)
    return np.c_[d @ np.asarray(right, float) / w, d @ np.asarray(up, float) / h]


def slab_geom(area, y0: float, y1: float) -> list[trimesh.Trimesh]:
    """shapely 幾何（世界 XZ，可有洞、可多塊）在 y0–y1 之間擠出的實心板。"""
    out = []
    for g in getattr(area, "geoms", [area]):
        if g.area < 1e-4:
            continue
        m = trimesh.creation.extrude_polygon(g, y1 - y0)
        m.vertices = np.c_[m.vertices[:, 0], m.vertices[:, 2] + y0, m.vertices[:, 1]]
        m.invert() if m.volume < 0 else None
        out.append(m)
    return out


def box(center, size, yaw: float = 0.0) -> trimesh.Trimesh:
    """世界座標的長方體：center（x, y, z）、size（寬 x、高 y、深 z，轉之前）、繞 Y 轉 yaw 弧度。"""
    m = trimesh.creation.box(extents=size)
    T = trimesh.transformations.rotation_matrix(yaw, [0, 1, 0])
    T[:3, 3] = center
    m.apply_transform(T)
    return m


def cylinder(p0, p1, r: float, sections: int = 12) -> trimesh.Trimesh:
    return trimesh.creation.cylinder(radius=r, segment=[p0, p1], sections=sections)


def wall_segments(area) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """每一段牆 (a, b, 指向房間裡的單位法向量)，太短的略過。area：輪廓（N×2）或 shapely 幾何（多房間：外圈＋每個洞的邊都是牆）。
    裡外用「中點往法向量走一點還在不在房間裡」判斷，不靠輪廓方向。"""
    from shapely.geometry import Point, Polygon

    if isinstance(area, np.ndarray):
        room, rings = Polygon(area), [area]
    else:
        room = area
        rings = [np.array(r.coords)[:-1] for g in getattr(area, "geoms", [area]) for r in (g.exterior, *g.interiors)]
    out = []
    for ring in rings:
        n = len(ring)
        for i in range(n):
            a, b = ring[i], ring[(i + 1) % n]
            d = b - a
            L = np.linalg.norm(d)
            if L < 1e-3:
                continue
            nrm = np.array([d[1], -d[0]]) / L
            if not room.contains(Point(*((a + b) / 2 + nrm * 0.02))):
                nrm = -nrm
            out.append((a, b, nrm))
    return out


def wall(a, b, inward, y0: float, y1: float, thick: float = 0.12) -> trimesh.Trimesh:
    """一面牆：內側面貼著 a→b、往房間外長 thick。"""
    c = (a + b) / 2 - inward * thick / 2
    yaw = -np.arctan2(*(b - a)[::-1])
    return box([c[0], (y0 + y1) / 2, c[1]], [np.linalg.norm(b - a) + thick, y1 - y0, thick], yaw)


def walls(outline_xz: np.ndarray, y0: float, y1: float, thick: float = 0.12) -> list[trimesh.Trimesh]:
    """沿輪廓每一段蓋一面牆（見 wall_segments、wall）。"""
    return [wall(a, b, n, y0, y1, thick) for a, b, n in wall_segments(outline_xz)]


LIGHT_CD = 60.0  # 天花板嵌燈約 800 lm ≈ 60 cd
LIGHT_RANGE = 7.0


def finish_glb(path: Path, lights) -> None:
    """匯到遊戲引擎用：材質全部雙面（網頁本來就雙面畫；引擎背面剔除會讓單片、反向的面變成洞），
    燈寫成 KHR_lights_punctual 點光源（Unity glTFast、Godot、Blender、Unreal 會直接帶進來；網頁照 scene.json 自己打燈）。"""
    import json
    import struct

    b = path.read_bytes()
    jlen = struct.unpack_from("<I", b, 12)[0]
    doc = json.loads(b[20:20 + jlen])
    rest = b[20 + jlen:]
    for m in doc.get("materials", []):
        m["doubleSided"] = True
    if lights:
        doc.setdefault("extensionsUsed", []).append("KHR_lights_punctual")
        doc.setdefault("extensions", {})["KHR_lights_punctual"] = {
            "lights": [{"type": "point", "color": [1.0, 0.95, 0.88], "intensity": LIGHT_CD, "range": LIGHT_RANGE}]}
        nodes = doc.setdefault("nodes", [])
        first = len(nodes)
        nodes += [{"name": f"light_{i}", "translation": [float(c) for c in p], "extensions": {"KHR_lights_punctual": {"light": 0}}}
                  for i, p in enumerate(lights)]
        doc["scenes"][doc.get("scene", 0)].setdefault("nodes", []).extend(range(first, len(nodes)))
    j = json.dumps(doc, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    out = struct.pack("<I", len(j)) + b"JSON" + j + rest
    path.write_bytes(b[:8] + struct.pack("<I", 12 + len(out)) + out)
