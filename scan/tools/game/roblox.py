"""roblox.py：遊戲版 scene.glb → Roblox Studio 要的檔（槍戰地圖用）。
  roblox.py split <模型資料夾> <輸出資料夾>
      網格拆成連通塊、依 4 m 格子分組（Studio 裡一塊一個 MeshPart），名稱改 ASCII（g000_000）→ school.glb、
      parts.json（名稱 → 來源、sRGB 顏色、透明、有無貼圖）。在 Studio 用 Import 3D 匯入 school.glb，單位選 Meter、勾 Anchored。
  roblox.py data <模型資料夾> <輸出資料夾> --origin X Y Z
      匯入後量出 glb 原點在 Roblox 的位置（Roblox = (-s·x, s·y, -s·z) + origin，s = 1/0.28），算：
      colliders.json  牆、地板、家具的隱形碰撞方塊（每塊：位置、三軸、尺寸、來源名）
      shelves.json    書櫃俯視投影成的實心擋塊（站不上隔板）
      lights.json     scene.json 的燈位
Studio 那邊：MeshPart 全部 CanCollide/CanQuery 關掉、Box 碰撞，只負責畫面；碰撞全靠 colliders.json 的 Part。
（拆過的網格面是零厚度的平面，精確碰撞會漏，所以碰撞另外算。）"""
import argparse
import json
import re
from pathlib import Path

import numpy as np
import trimesh

S = 1 / 0.28  # 1 m = 3.57 stud
A = np.diag([-1.0, 1.0, -1.0])  # Studio 匯入 glTF 會繞 Y 轉 180°
CELL = 4.0

# 不擋人也不擋子彈：貼牆的照片、小擺設、燈
NOCOL = re.compile(
    r"(lamp|light|^photo_|poster|sign|_btn|socket|switch|sticky|notice|flyer|intercom|mural|chalk|nosmoke|vent|_fan|"
    r"projector|screen_fabric|led_|text|label|exit|^cshelf_(book|bottle|plush|fig|flower|helmet|card|wrap)|^gmRoom_book|"
    r"leaf|flower|stem|ivy|lavender|string|soil|paper|cord|chain|seam|knob|handle|sticker)",
    re.I,
)
STRUCT = re.compile(r"(wall|floor|ceil|slab|soffit|glass|door|bookshelf|cshelf_wood|stage|panel|window|col|beam|lintel)", re.I)
SHELF = re.compile(r"^(cshelf_wood|走廊/bookshelf|gmRoom_wood|gmRoom_inside)$")


def srgb(c):
    return [round(255 * (12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055)) for x in c]


def world_meshes(glb):
    sc = trimesh.load(glb, force="scene")
    for node in sc.graph.nodes_geometry:
        T, g = sc.graph[node]
        m = sc.geometry[g].copy()
        m.apply_transform(T)
        yield node, m


def split(model, out):
    scene = trimesh.Scene()
    info = {}
    for gi, (node, g) in enumerate(world_meshes(model / "scene.glb")):
        mat = getattr(g.visual, "material", None)
        bc = np.asarray(getattr(mat, "baseColorFactor", None) or [1, 1, 1, 1], float).ravel()
        if bc.max() > 1.0:
            bc = bc / 255.0
        tex = getattr(mat, "baseColorTexture", None) is not None
        groups = {}
        for c in g.split(only_watertight=False) if len(g.faces) else []:
            lo, hi = c.bounds
            big = max(hi[0] - lo[0], hi[2] - lo[2]) > CELL * 1.5
            key = ("big", len(groups)) if big else (int((lo[0] + hi[0]) / 2 // CELL), int((lo[2] + hi[2]) / 2 // CELL))
            groups.setdefault(key, []).append(c)
        k = 0
        for cs in groups.values():
            chunks, batch, nf = [], [], 0
            for c in cs:  # Studio 一個 MeshPart 最多約 2 萬面
                if batch and nf + len(c.faces) > 18000:
                    chunks.append(batch)
                    batch, nf = [], 0
                batch.append(c)
                nf += len(c.faces)
            if batch:
                chunks.append(batch)
            for ch in chunks:
                m = trimesh.util.concatenate(ch) if len(ch) > 1 else ch[0]
                name = f"g{gi:03d}_{k:03d}"
                scene.add_geometry(m, geom_name=name, node_name=name)
                info[name] = {"src": node, "rgb": srgb(bc[:3]), "alpha": float(bc[3]) if len(bc) > 3 else 1.0, "tex": tex}
                k += 1
    scene.export(out / "school.glb")
    (out / "parts.json").write_text(json.dumps(info, ensure_ascii=False))
    print("parts", len(info))


def to_roblox(p, origin):
    return A @ np.asarray(p) * S + origin


def boxes_of(m, depth=0, maxdepth=3):
    """接近方塊（凸包填滿 OBB 65% 以上）就用一個 OBB，不然沿最長軸切半再試。回傳 [(transform, extents)]"""
    if len(m.faces) == 0:
        return []
    try:
        obb = m.bounding_box_oriented
    except Exception:
        return []
    ext = obb.primitive.extents
    if ext.max() < 0.12:
        return []
    try:
        hv = m.convex_hull.volume
    except Exception:
        hv = 0.0
    fill = hv / max(np.prod(np.maximum(ext, 1e-3)), 1e-9)
    if fill > 0.65 or ext.min() < 0.06 or depth >= maxdepth or ext.max() < 0.6:
        return [(obb.primitive.transform, ext)]
    T = obb.primitive.transform
    c = m.triangles_center @ T[:3, np.argmax(ext)]
    mid = np.median(c)
    res = []
    for mask in (c <= mid, c > mid):
        idx = np.nonzero(mask)[0]
        if len(idx):
            res += boxes_of(m.submesh([idx], append=True), depth + 1, maxdepth)
    return res


def colliders(model, origin):
    rows = []
    for node, m in world_meshes(model / "scene.glb"):
        if NOCOL.search(node):
            continue
        # 合併重複頂點才找得到真的連通塊（glb 每個面各自一份頂點）
        k = trimesh.Trimesh(m.vertices.copy(), m.faces.copy(), process=False)
        k.merge_vertices(merge_tex=True, merge_norm=True)
        labels = trimesh.graph.connected_component_labels(k.face_adjacency, node_count=len(k.faces))
        struct = STRUCT.search(node) is not None
        for lab in np.unique(labels):
            comp = k.submesh([np.nonzero(labels == lab)[0]], append=True)
            lo, hi = comp.bounds
            if (hi - lo).max() < (0.25 if struct else 0.45) and "floor" not in node:
                continue
            for Tb, ext in boxes_of(comp, 0, 3 if struct else 1):
                R = Tb[:3, :3].copy()
                if np.linalg.det(R) < 0:
                    R[:, 2] *= -1
                R = A @ R @ A
                p = to_roblox(Tb[:3, 3], origin)
                size = np.maximum(ext * S, 0.2)
                rows.append([round(float(x), 3) for x in [*p, *R[:, 0], *R[:, 1], *R[:, 2], *size]] + [node])
    return rows


def shelves(model, origin, floor_y, cell=0.2):
    """書櫃表面取樣點投影到俯視 0.2 m 格子，每格高度取最高點，沿 x 合併成一排排方塊。"""
    cells = {}
    for node, m in world_meshes(model / "scene.glb"):
        if not SHELF.match(node):
            continue
        pts, _ = trimesh.sample.sample_surface_even(m, 200000)
        pts = pts[pts[:, 1] > floor_y + 0.045]
        for (i, j), y in zip(map(tuple, np.floor(pts[:, [0, 2]] / cell).astype(int)), pts[:, 1]):
            cells[(i, j)] = max(cells.get((i, j), -9), y)
    rows = {}
    for (i, j), y in cells.items():
        rows.setdefault(j, []).append((i, round(y * 4) / 4))
    boxes = []
    for j, lst in rows.items():
        lst.sort()
        start, prev, h = lst[0][0], lst[0][0], lst[0][1]
        for i, y in lst[1:] + [(None, None)]:
            if i is not None and i == prev + 1 and y == h:
                prev = i
                continue
            x0, x1, z0, z1 = start * cell, (prev + 1) * cell, j * cell, (j + 1) * cell
            p = to_roblox([(x0 + x1) / 2, (floor_y + h) / 2, (z0 + z1) / 2], origin)
            boxes.append([round(float(v), 3) for v in [*p, (x1 - x0) * S, (h - floor_y) * S, (z1 - z0) * S]])
            if i is not None:
                start, prev, h = i, i, y
    return boxes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["split", "data"])
    ap.add_argument("model", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--origin", type=float, nargs=3, help="glb 原點在 Roblox 的座標（stud）")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.cmd == "split":
        split(a.model, a.out)
        return
    origin = np.array(a.origin)
    sc = json.loads((a.model / "scene.json").read_text())
    floor_y = sc["bounds"]["min"][1] + 0.05
    (a.out / "colliders.json").write_text(json.dumps(colliders(a.model, origin), ensure_ascii=False))
    (a.out / "shelves.json").write_text(json.dumps(shelves(a.model, origin, floor_y)))
    lights = [[round(float(v), 2) for v in to_roblox(p, origin)] for p in sc["lights"]]
    (a.out / "lights.json").write_text(json.dumps(lights))
    print("ok", a.out)


if __name__ == "__main__":
    main()
