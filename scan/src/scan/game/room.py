"""組一間遊戲版房間：掃描量格局、照片做材質、照家具清單（instances.json）擺參數化家具 → scene.glb＋collision.glb＋scene.json。

    scan game build <段資料夾> --instances <instances.json> --out <輸出資料夾>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
import trimesh

from scan.game import furniture as F
from scan.game.layout import Layout, measure, to_room, to_world
from scan.game.materials import horizontal_patch, median_color, plane_patch, srgb_to_linear, tileable
from scan.game.mesh import Mat, Parts, slab_geom, wall, wall_segments

KINDS = {"DiningTable": F.DiningTable, "ShellChair": F.ShellChair, "BarTable": F.BarTable, "Carrel": F.Carrel, "BarStool": F.BarStool,
         "Banquette": F.Banquette, "Pendant": F.Pendant, "WallBoard": F.WallBoard, "PhotoBox": F.PhotoBox, "Workbench": F.Workbench,
         "MetalStool": F.MetalStool, "Counter": F.Counter, "GlassWall": F.GlassWall, "Block": F.Block, "RoundTable": F.RoundTable}
NOT_FITTED = {"Pendant", "WallBoard", "GlassWall"}  # 不用掃描點擬合：吊燈掃描量不到，白板直接貼牆
FURNITURE_ARGS = {"length", "width", "depth", "height", "y0", "seats", "mat", "top", "body"}  # 個別項目可以覆蓋的尺寸、材質
ABSENT_CM = 10.0  # 推測的家具擬合後，表面離掃描點的中位距離（單向）還超過這麼多，判定那裡沒有東西


def world_frames(seg_dir: Path, step: int = 3):
    """[(Seg, frames.csv 列, 相機 → scene.glb 世界 4×4)]，每 step 幀取一張。"""
    from scan.fuse import match_frames, open_segs
    from scan.rtab import camera_poses
    from scan.share import _gltf_world

    world = _gltf_world(seg_dir)
    (seg,) = open_segs([seg_dir / "raw"])
    return [(s, row, world @ T) for s, row, T in match_frames([seg], camera_poses(seg_dir / "map.db"))[::step]]


def scene_frames(scene_dir: Path, step: int = 3):
    """合併場景：每段的 world_frames 再套「段 → 場景」的轉換。"""
    from scan.share import segment_to_scene

    seg_root = scene_dir.parent.parent / "段"
    return [(s, row, M @ T) for name, M in segment_to_scene(scene_dir, seg_root).items() for s, row, T in world_frames(seg_root / name, step)]


def merge_modules(scene_dir: Path, spec: dict, L: Layout, base: Path) -> dict:
    """合併場景的清單＝各模組（每個空間在自己那段錄影的房間座標裡寫的清單）搬到場景的房間座標，再加上場景自己的項目。
    spec["modules"]：[{"name", "segment"（段資料夾名）, "spec"（清單路徑，相對於場景清單）}]。模組清單要有 frame（yaw_deg）與 region（房間座標多邊形：
    這個空間的範圍）；模組的牆色（colors.wall）、地板取樣點（floor_patch）、分區只套在 region 裡。類型、id 前面加模組名，不會撞名。"""
    from shapely.geometry import Polygon

    from scan.share import segment_to_scene

    mats = segment_to_scene(scene_dir, scene_dir.parent.parent / "段")
    out = {k: v for k, v in spec.items() if k != "modules"}
    out.setdefault("types", {})
    for key in ("items", "wall_zones", "floor_zones", "not_seats"):
        out[key] = list(spec.get(key, []))
    out["colors"] = dict(spec.get("colors", {}))
    for mod in spec["modules"]:
        ms = json.loads((base / mod["spec"]).read_text())
        M, yaw0, name = mats[mod["segment"]], ms["frame"]["yaw_deg"], mod["name"]
        turn = np.degrees(np.arctan2(M[0, 2], M[0, 0]))  # 段 → 場景繞 Y 轉幾度（place 的 yaw 慣例）

        def tf(uv, yaw0=yaw0, M=M):
            x, z = to_world(np.asarray(uv, float), yaw0)
            q = M @ [x, 0.0, z, 1.0]
            return [round(float(c), 4) for c in to_room(np.array([q[0], q[2]]), L.yaw_deg)]

        region = Polygon(ms["region"])
        for t, d in ms["types"].items():
            out["types"][f"{name}/{t}"] = d
        for it in ms["items"]:
            it = dict(it, type=f"{name}/{it['type']}", rot=round(float(it["rot"] + yaw0 - turn - L.yaw_deg), 2))
            it["u"], it["v"] = tf([it["u"], it["v"]])
            if "id" in it:
                it["id"] = f"{name}-{it['id']}"
            out["items"].append(it)
        out["not_seats"] += [dict(n, **dict(zip("uv", tf([n["u"], n["v"]])))) for n in ms.get("not_seats", [])]

        def zone(z, zone_name):
            g = Polygon(z["poly"]) if "poly" in z else Polygon([(z.get("u_min", -1e3), z.get("v_min", -1e3)), (z.get("u_max", 1e3), z.get("v_min", -1e3)),
                                                                 (z.get("u_max", 1e3), z.get("v_max", 1e3)), (z.get("u_min", -1e3), z.get("v_max", 1e3))])
            g = g.intersection(region)
            r = {k: v for k, v in z.items() if k not in ("poly", "u_min", "u_max", "v_min", "v_max", "patch")}
            r.update(name=zone_name, poly=[tf(c) for c in np.array(g.exterior.coords)[:-1]])
            if "patch" in z:
                r["patch"] = tf(z["patch"][:2]) + list(z["patch"][2:])
            return r

        out["wall_zones"] += [zone(z, f"{name}/{z['name']}") for z in ms.get("wall_zones", [])]
        out["floor_zones"] += [zone(z, f"{name}/{z['name']}") for z in ms.get("floor_zones", [])]
        whole = {"poly": ms["region"]}
        wall_c = ms.get("colors", {}).get("wall")
        out["wall_zones"].append(zone(dict(whole, **({"srgb": wall_c["srgb"], "from": wall_c.get("from", "")} if wall_c else {})), f"{name}/wall"))
        out["floor_zones"].append(zone(dict(whole, **({"patch": ms["floor_patch"]} if "floor_patch" in ms else {})), f"{name}/floor"))
        for k, c in ms.get("colors", {}).items():
            if k != "wall" and not k.startswith("ceiling"):  # 天花板是整個場景一起的，模組的不往上帶
                out["colors"].setdefault(k, c)
    return out


def item_world(L: Layout, it: dict):
    """清單的房間座標 → (世界 x, z, place() 用的 yaw 弧度)。家具本地 x 轉到房間方向 rot 度。"""
    x, z = to_world(np.array([it["u"], it["v"]]), L.yaw_deg)
    return float(x), float(z), -np.radians(it["rot"] + L.yaw_deg)


def snap_to_wall(L: Layout, x: float, z: float) -> tuple[float, float, float]:
    """(x, z) 投影到最近那面牆上；回傳 (x, z, place() 的 yaw)，家具本地 +z 朝房間裡。"""
    p = np.array([x, z])
    best = None
    for a, b, n in wall_segments(L.footprint if L.footprint is not None else L.outline):
        d = b - a
        q = a + np.clip((p - a) @ d / (d @ d), 0, 1) * d
        if best is None or np.linalg.norm(p - q) < best[0]:
            best = (np.linalg.norm(p - q), q, n)
    _, q, n = best
    return float(q[0]), float(q[1]), float(np.arctan2(n[0], n[1]))


def placement(L: Layout, it: dict, cls, depth: float = 0.0) -> tuple[float, float, float]:
    """(x, z, place() 的 yaw)。貼牆的（類別 on_wall 或清單 "wall": true）貼到最近的牆上；有厚度的往房間裡推半個厚度（中心在家具中間的，例如照片方塊）。"""
    x, z, yaw = item_world(L, it)
    if getattr(cls, "on_wall", False) or it.get("wall"):
        x, z, yaw = snap_to_wall(L, x, z)
        x, z = x + np.sin(yaw) * depth / 2, z + np.cos(yaw) * depth / 2
    return x, z, yaw


def build_furniture(L: Layout, spec: dict) -> list:
    out = []
    for it in spec["items"]:
        t = dict(spec["types"][it["type"]])
        cls = KINDS[t.pop("kind")]
        t.update({k: it[k] for k in FURNITURE_ARGS if k in it})
        if cls is F.PhotoBox:
            t["key"] = f"photo_{it['id']}"
        obj = cls(**t)
        x, z, yaw = placement(L, it, cls, getattr(obj, "depth", 0.0) if cls is F.PhotoBox else 0.0)
        out.append((it, F.place(obj.parts(), x, z, yaw, L.floor_y)))
    return out


def fit_items(L: Layout, spec: dict, scan_pts, progress=print) -> dict:
    """每件家具用掃描點微調位置與朝向（吊燈不調：掃描量不到）。回傳新的清單，每項多 fit：{before_cm, after_cm, shift_cm, turn_deg}。"""
    from scan.game.fit import fit_item, presence

    spec = json.loads(json.dumps(spec))
    errs = []
    for it, parts in build_furniture(L, spec):
        if spec["types"][it["type"]]["kind"] in NOT_FITTED or it.get("wall") or it.get("fixed"):
            continue
        mesh = trimesh.util.concatenate([m for _, m in parts])
        c = trimesh.sample.sample_surface_even(mesh, 3000, seed=0)[0][:, [0, 2]].mean(0)

        def apply(dx, dz, ang):
            R = np.array([[np.cos(ang), -np.sin(ang)], [np.sin(ang), np.cos(ang)]])
            T = np.eye(4)
            T[[0, 0, 2, 2], [0, 2, 0, 2]] = R.ravel()
            T[[0, 2], 3] = c + [dx, dz] - R @ c
            return mesh.copy().apply_transform(T), R

        # 雙向、單向各擬合一次，留下「表面附近有掃描點」（單向距離）比較好的
        best = None
        for both in (True, False):
            dx, dz, ang, before, after = fit_item(mesh, scan_pts, L.floor_y, both_ways=both)
            moved, R = apply(dx, dz, ang)
            pres = presence(moved, scan_pts, L.floor_y)
            if best is None or pres < best[-1]:
                best = (dx, dz, ang, before, after, R, pres)
        dx, dz, ang, before, after, R, pres = best
        x, z, _ = item_world(L, it)
        o = R @ (np.array([x, z]) - c) + c + np.array([dx, dz])
        it["u"], it["v"] = (round(float(v), 3) for v in to_room(o, L.yaw_deg))
        it["rot"] = round(float(it["rot"] + np.degrees(ang)), 2)
        it["fit"] = {"before_cm": round(before * 100, 1), "after_cm": round(after * 100, 1), "shift_cm": round(float(np.hypot(*(o - [x, z]))) * 100, 1),
                     "turn_deg": round(float(np.degrees(ang)), 1), "presence_cm": round(pres * 100, 1)}
        errs.append(after)
    # 推測的家具擬合後還差很遠：掃描裡那裡沒有東西，拿掉
    gone = [it for it in spec["items"] if it.get("sure") is False and it.get("fit", {}).get("presence_cm", 0) > ABSENT_CM]
    spec["removed"] = spec.get("removed", []) + gone
    spec["items"] = [it for it in spec["items"] if it not in gone]
    progress(f"擬合：{len(errs)} 件，表面離掃描點的中位距離 {np.nanmedian(errs) * 100:.1f} cm；推測的有 {len(gone)} 件掃描裡沒有，拿掉")
    return spec


SEAT_BANDS = {"stool": (0.62, 0.80), "chair": (0.42, 0.52)}  # 座面高度（離地公尺）
DESKS = {"table", "island", "carrel", "bar_table"}


def add_seats(L: Layout, spec: dict, scan_pts, scan_nrm, progress=print) -> dict:
    """掃描裡座面高度的小水平面（≤ 60 cm、不在已擺的家具範圍內）自動加成椅子（推測，之後擬合驗證），面向最近的桌子。"""
    from shapely.geometry import MultiPoint, Point
    from shapely.ops import unary_union

    from scan.game.detect import blobs

    spec = json.loads(json.dumps(spec))
    hulls = {id(it): MultiPoint(np.vstack([m.vertices[:, [0, 2]] for _, m in parts])).convex_hull.buffer(0.05)
             for it, parts in build_furniture(L, spec) if spec["types"][it["type"]]["kind"] not in NOT_FITTED}
    desks = [it for it in spec["items"] if it["type"] in DESKS]
    added = 0
    # 只排除同高度會撞到的：高腳椅塞在自習桌下面（座面在桌子範圍裡），所以找高腳椅時不排除自習桌
    blocks = {"stool": {"stool", "chair", "table"}, "chair": {"stool", "chair", "bench"}}
    for t, (lo, hi) in SEAT_BANDS.items():
        if t not in spec["types"]:
            continue
        taken = unary_union([hulls[id(it)] for it in spec["items"] if id(it) in hulls and it["type"] in blocks[t]])
        for b in blobs(scan_pts, scan_nrm, L.floor_y, L.yaw_deg, lo, hi, min_area=0.03, close_px=3):
            if b.size[0] > 0.6 or b.area > 0.3 or taken.contains(Point(*b.center)):
                continue
            u, v = to_room(b.center, L.yaw_deg)
            if any(np.hypot(u - q["u"], v - q["v"]) < 0.3 for q in spec.get("not_seats", [])):  # 清單標明不是椅子的（垃圾桶等）
                continue
            d = min(desks, key=lambda it: np.hypot(it["u"] - u, it["v"] - v)) if desks else None
            # 面向最近的桌子：家具本地 +z 是正面，room 方向 (−sin θ, cos θ)
            rot = float(np.degrees(np.arctan2(-(d["u"] - u), d["v"] - v))) if d else 0.0
            spec["items"].append({"type": t, "u": round(float(u), 3), "v": round(float(v), 3), "rot": round(rot, 1), "sure": False,
                                  "from": f"自動：掃描 {lo}–{hi} m 的小水平面 {b.size[0]:.2f}×{b.size[1]:.2f}"})
            taken = taken.union(Point(*b.center).buffer(0.3))
            added += 1
    progress(f"從掃描補了 {added} 張椅子（推測，擬合驗證）")
    return spec


SCAN_COLOR_M = 0.04  # 遊戲版表面這麼近的掃描三角形，取它的顏色


def scan_color_lookup(scan: trimesh.Trimesh):
    """掃描網格（貼圖）→ (三角形中心的 KD 樹, 每個三角形的 sRGB 顏色 0–1)。"""
    from scipy.spatial import cKDTree

    vc = np.asarray(scan.visual.to_color().vertex_colors, float)[:, :3] / 255
    return cKDTree(scan.triangles_center), vc[scan.faces].mean(1)


def scan_color(meshes, lookup, n: int = 2000):
    """遊戲版某個材質的所有表面取樣，附近（SCAN_COLOR_M 內）掃描三角形顏色的中位數（sRGB）；附近沒有掃描回 None。"""
    tree, cols = lookup
    m = trimesh.util.concatenate(meshes)
    pts = trimesh.sample.sample_surface_even(m, n, seed=0)[0]
    d, j = tree.query(pts)
    near = d < SCAN_COLOR_M
    return np.median(cols[j[near]], 0) if near.sum() > 50 else None


def wall_points(L: Layout) -> list:
    """輪廓每段中點往內 5 cm、離地 1.6 m（取牆的顏色用）。"""
    out = []
    n = len(L.outline)
    for i in range(n):
        a, b = L.outline[i], L.outline[(i + 1) % n]
        mid = (a + b) / 2
        inward = np.mean(L.outline, 0) - mid
        p = mid + inward / np.linalg.norm(inward) * 0.05
        out.append([p[0], L.floor_y + 1.6, p[1]])
    return out


def zone_poly(L: Layout, z: dict):
    """分區範圍（世界 XZ 的 shapely）：poly（房間座標的多邊形）或 u_min/u_max/v_min/v_max（沒給的那邊不限）。"""
    from shapely import affinity
    from shapely.geometry import Polygon, box as sbox

    g = Polygon(z["poly"]) if "poly" in z else sbox(z.get("u_min", -1e3), z.get("v_min", -1e3), z.get("u_max", 1e3), z.get("v_max", 1e3))
    return affinity.rotate(g, L.yaw_deg, origin=(0, 0), use_radians=False)


def wall_zone(L: Layout, spec: dict, mid_xz) -> str:
    """牆段中點落在清單 wall_zones 哪一區，就用那區的材質名；都不在用 wall。"""
    from shapely.geometry import Point

    for z in spec.get("wall_zones", []):
        if zone_poly(L, z).contains(Point(*np.asarray(mid_xz, float))):
            return z["name"]
    return "wall"


def floor_pieces(L: Layout, spec: dict) -> list:
    """[(材質名, shapely 範圍)]：清單 floor_zones 依序切走自己的範圍，剩下的是 floor。"""
    from shapely.geometry import Polygon

    rest = L.footprint if L.footprint is not None else Polygon(L.outline)
    out = []
    for z in spec.get("floor_zones", []):
        zp = zone_poly(L, z)
        piece = rest.intersection(zp)
        rest = rest.difference(zp)
        if not piece.is_empty:
            out.append((z["name"], piece))
    return out + ([("floor", rest)] if not rest.is_empty else [])


def wall_patch_frame(L: Layout, u: float, v: float, h: float):
    """離 (u, v) 最近的牆面上、離地 h 的點，與 plane_patch 用的 (中心, e1, e2)（正面朝房間）。"""
    p = to_world(np.array([u, v]), L.yaw_deg)
    best = None
    for a, b, n in wall_segments(L.footprint if L.footprint is not None else L.outline):
        d = b - a
        q = a + np.clip((p - a) @ d / (d @ d), 0, 1) * d
        if best is None or np.linalg.norm(p - q) < best[0]:
            best = (np.linalg.norm(p - q), q, n, d / np.linalg.norm(d))
    _, q, n, d = best
    e1, e2 = np.array([d[0], 0, d[1]]), np.array([0, -1.0, 0])
    if (-np.cross(e1, e2))[[0, 2]] @ n < 0:
        e1 = -e1
    return np.array([q[0] + n[0] * 0.01, L.floor_y + h, q[1] + n[1] * 0.01]), e1, e2


WALL_TEX_H = 1.4  # 牆面材質取離地這個高度（高過長椅椅背）
WALL_TEX_M = 0.8


def wall_texture(L: Layout, frames, tex_dir: Path, progress=print):
    """從最長的牆段開始，在牆面中段正射截一塊壁紙做成可平鋪貼圖；截不到回 None。"""
    from shapely.geometry import Point, Polygon

    room = Polygon(L.outline)
    n = len(L.outline)
    segs = sorted(((L.outline[i], L.outline[(i + 1) % n]) for i in range(n)), key=lambda ab: -np.linalg.norm(ab[1] - ab[0]))
    for a, b in segs[:6]:
        d = (b - a) / np.linalg.norm(b - a)
        e1, e2 = np.array([d[0], 0, d[1]]), np.array([0, -1.0, 0])
        face = -np.cross(e1, e2)
        mid = (a + b) / 2
        if not room.contains(Point(*(mid + face[[0, 2]] * 0.05))):  # 正面要朝房間裡
            e1 = -e1
        img, score = plane_patch(frames, [mid[0], L.floor_y + WALL_TEX_H, mid[1]], e1, e2, WALL_TEX_M)
        if img is not None:
            p = tex_dir / "wall.jpg"
            cv2.imwrite(str(p), tileable(img), [cv2.IMWRITE_JPEG_QUALITY, 90])
            progress(f"材質 wall：從照片截 {WALL_TEX_M} m 見方的牆面（分數 {score:.0f}）")
            return Mat((1.0, 1.0, 1.0), texture=p, tile=WALL_TEX_M)
    progress("材質 wall：找不到合適的照片，用顏色")
    return None


def make_materials(L: Layout, spec: dict, frames, tex_dir: Path, floor_pts, floor_nrm, parts: Parts, lookup, progress=print) -> dict[str, Mat]:
    tex_dir.mkdir(parents=True, exist_ok=True)
    mats = {"black_metal": Mat((0.02, 0.02, 0.02), roughness=0.45, metallic=0.7), "gold": Mat((0.75, 0.55, 0.2), roughness=0.3, metallic=1.0),
            "glass": Mat((0.75, 0.85, 0.85), roughness=0.05, alpha=0.18),
            "lamp_glow": Mat((1.0, 1.0, 1.0), emissive=(1.0, 0.95, 0.85))}

    def patch(name, center_xz, y, size, tile):
        img, score = horizontal_patch(frames, center_xz, y, size, L.yaw_deg)
        if img is None:
            progress(f"材質 {name}：找不到合適的照片，用顏色")
            return None
        p = tex_dir / f"{name.replace('/', '_')}.jpg"
        cv2.imwrite(str(p), tileable(img), [cv2.IMWRITE_JPEG_QUALITY, 90])
        progress(f"材質 {name}：從照片截 {size} m 見方（分數 {score:.0f}）")
        return Mat((1.0, 1.0, 1.0), texture=p, tile=tile)

    def items(t):
        return [it for it in spec["items"] if it["type"] == t]

    # 地板：掃描確實有地板（附近 0.5 m 內地板點夠密）的格點裡，離家具最遠的
    occupied = np.array([[it["u"], it["v"]] for it in spec["items"]] or [[1e3, 1e3]])
    room_uv = to_room(L.outline, L.yaw_deg)
    gu, gv = np.meshgrid(np.linspace(room_uv[:, 0].min() + 0.6, room_uv[:, 0].max() - 0.6, 30), np.linspace(room_uv[:, 1].min() + 0.6, room_uv[:, 1].max() - 0.6, 30))
    g = np.c_[gu.ravel(), gv.ravel()]
    up = (floor_nrm[:, 1] > 0.95) & (np.abs(floor_pts[:, 1] - L.floor_y) < 0.03)
    from scipy.spatial import cKDTree

    density = np.array([len(x) for x in cKDTree(to_room(floor_pts[up][:, [0, 2]], L.yaw_deg)).query_ball_point(g, 0.5)])
    ok = density > np.percentile(density, 60)
    g = g[ok]
    free = np.asarray(spec["floor_patch"], float) if "floor_patch" in spec else g[np.argmax(np.min(np.linalg.norm(g[:, None] - occupied[None], axis=2), 1))]
    mats["floor"] = patch("floor", to_world(free, L.yaw_deg), L.floor_y, 0.8, 0.8) or Mat((0.7, 0.68, 0.64))
    tables = [it for it in spec["items"] if spec["types"][it["type"]]["kind"] == "DiningTable"]  # 木紋從第一張餐桌的桌面截（合併場景的類型名有模組前綴）
    th = spec["types"][tables[0]["type"]].get("height", 0.74) if tables else 0.0
    mats["wood"] = (patch("wood", item_world(L, tables[0])[:2], L.floor_y + th, 0.5, 0.5) if tables else None) or Mat((0.72, 0.56, 0.38))

    # 分區：清單指定從照片截一塊（patch）或指定顏色（srgb）；都沒有就跟一般地板／牆一樣
    for kind, zones in (("floor", spec.get("floor_zones", [])), ("wall", spec.get("wall_zones", []))):
        for z in zones:
            name = z["name"]
            if "patch" in z:
                size = z.get("size", 0.8)
                if kind == "floor":
                    m = patch(name, to_world(np.array(z["patch"][:2]), L.yaw_deg), L.floor_y, size, size)
                else:
                    c, e1, e2 = wall_patch_frame(L, *z["patch"][:3])
                    img, score = plane_patch(frames, c, e1, e2, size, tol=z.get("depth_tol"))
                    m = None
                    if img is not None:
                        pth = tex_dir / f"{name.replace('/', '_')}.jpg"
                        cv2.imwrite(str(pth), tileable(img), [cv2.IMWRITE_JPEG_QUALITY, 90])
                        progress(f"材質 {name}：從照片截牆面 {size} m 見方（分數 {score:.0f}）")
                        m = Mat((1.0, 1.0, 1.0), texture=pth, tile=size)
                if m is not None:
                    mats[name] = m
                    continue
            if kind == "floor" and "srgb" not in z:
                mats[name] = mats["floor"]

    # 照片方塊：正面截最正對的照片整張貼上，側面用照片中位色；截不到就整個用掃描色
    for it, parts_ in build_furniture(L, spec):
        if spec["types"][it["type"]]["kind"] != "PhotoBox":
            continue
        t = dict(spec["types"][it["type"]])
        t.pop("kind")
        t.update({k: it[k] for k in FURNITURE_ARGS if k in it})
        pb = F.PhotoBox(**t, key=f"photo_{it['id']}")
        x, z, yaw = placement(L, it, F.PhotoBox, pb.depth)
        T = trimesh.transformations.rotation_matrix(yaw, [0, 1, 0])
        T[:3, 3] = [x, L.floor_y, z]
        c, e1, e2 = pb.front()
        c, e1, e2 = T[:3, :3] @ c + T[:3, 3], T[:3, :3] @ e1, T[:3, :3] @ e2
        ppm = min(300, 1200 / max(pb.width, pb.height))
        img, score = plane_patch(frames, c, e1, e2, pb.width, px=max(8, int(pb.width * ppm)), size_v=pb.height, px_v=max(8, int(pb.height * ppm)),
                                 max_dist=max(2.6, 1.3 * max(pb.width, pb.height) + 0.8))
        if img is None:
            col = scan_color([m for _, m in parts_], lookup)
            col = np.asarray(it.get("srgb", col if col is not None else (0.6, 0.6, 0.6)))
            mats[pb.key] = mats[f"{pb.key}_side"] = Mat(tuple(srgb_to_linear(col)))
            progress(f"照片方塊 {it['id']}：找不到正對的照片，用顏色 {np.round(col, 2).tolist()}")
            continue
        pth = tex_dir / f"{pb.key.replace('/', '_')}.jpg"
        cv2.imwrite(str(pth), img, [cv2.IMWRITE_JPEG_QUALITY, 88])
        mats[pb.key] = Mat((1.0, 1.0, 1.0), texture=pth, uv_frame=(c - e1 * pb.width / 2 + e2 * pb.height / 2, e1, -e2, pb.width, pb.height))
        side = np.asarray(it.get("srgb", np.median(img.reshape(-1, 3), 0)[::-1] / 255))
        mats[f"{pb.key}_side"] = Mat(tuple(srgb_to_linear(side)))
        progress(f"照片方塊 {it['id']}：正面 {pb.width:.2f}×{pb.height:.2f} m 從照片截（分數 {score:.0f}）")

    # 布料、皮革、長椅、牆、天花板：遊戲版表面附近的掃描顏色（掃描貼圖已處理遮擋，比直接拿照片取色穩；
    # 牆用照片正射截圖會截到長椅軟墊，先用單色）
    fallback = {"fabric_green": (0.6, 0.65, 0.63), "leather_tan": (0.5, 0.42, 0.33), "fabric_light": (0.78, 0.8, 0.76), "wall": (0.6, 0.58, 0.58), "board_white": (0.88, 0.9, 0.9), "bench_wood": (0.55, 0.42, 0.3),
                "ceiling0": (0.86, 0.86, 0.84), "ceiling1": (0.16, 0.22, 0.26)}
    picked = dict(spec.get("colors", {}))  # 清單裡看照片定的顏色優先（掃描與照片自動取色都會被陰影、背光帶偏）
    for z in spec.get("wall_zones", []) + spec.get("floor_zones", []):  # 分區顏色：沒指定就跟一般牆一樣從掃描取
        fallback.setdefault(z["name"], fallback["wall"])
        if "srgb" in z:
            picked.setdefault(z["name"], {"srgb": z["srgb"], "from": z.get("from", "")})
    for name in parts.meshes:
        if name in mats:
            continue
        fb = fallback.get(name, (0.6, 0.6, 0.6))
        if name in picked:
            mats[name] = Mat(tuple(srgb_to_linear(picked[name]["srgb"])))
            progress(f"材質 {name}：清單指定 {picked[name]['srgb']}（{picked[name].get('from', '')}）")
            continue
        c = scan_color(parts.meshes[name], lookup)
        progress(f"材質 {name}：" + (f"掃描色 {np.round(c, 2).tolist()}（sRGB）" if c is not None else "附近沒有掃描，用預設色"))
        mats[name] = Mat(tuple(srgb_to_linear(c if c is not None else fb)))
    return mats


def build(seg_dir: Path, instances: Path, out: Path, progress=print) -> Path:
    """seg_dir：段資料夾，或合併場景資料夾（有 場景.json：多房間格局、照片從每段錄影取）。"""
    from shapely.geometry import MultiPolygon, Point

    spec = json.loads(instances.read_text())
    multi = (seg_dir / "場景.json").exists()
    progress("讀掃描、量格局")
    scan = trimesh.load(seg_dir / "模型" / "scene.glb", force="mesh")
    L = measure(scan, multi=multi)
    from scan.game.layout import sample

    spts, snrm = sample(scan, 4_000_000 if multi else 1_500_000)
    progress(f"地板 y={L.floor_y:.3f}、主方向 {L.yaw_deg:.1f}°、牆 {len(L.outline)} 段、天花板 {[round(h, 2) for _, h in L.ceilings]} m")
    frames = scene_frames(seg_dir) if multi else world_frames(seg_dir)
    out.mkdir(parents=True, exist_ok=True)
    if "modules" in spec:
        spec = merge_modules(seg_dir, spec, L, instances.parent)
        progress(f"模組：{', '.join(m['name'] for m in json.loads(instances.read_text())['modules'])} → {len(spec['items'])} 件")

    spec = fit_items(L, spec, spts, progress)
    spec = fit_items(L, add_seats(L, spec, spts, snrm, progress), spts, progress)
    spec["frame"] = {"yaw_deg": L.yaw_deg, "floor_y": L.floor_y}  # 房間座標的定義：合併場景把這份當模組時用
    (out.parent / "instances.fit.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1))

    P = Parts()
    top = max(h for _, h in L.ceilings) if L.ceilings else 2.6
    for name, piece in floor_pieces(L, spec):
        for m in slab_geom(piece, L.floor_y - 0.05, L.floor_y):
            P.add(name, m)
    area = L.footprint if L.footprint is not None else L.outline
    for a, b, n in wall_segments(area):
        P.add(wall_zone(L, spec, (a + b) / 2), wall(a, b, n, L.floor_y, L.floor_y + top + 0.05))
    for k, (poly, h) in enumerate(L.ceilings):
        for m in slab_geom(poly, L.floor_y + h, L.floor_y + top + 0.05):  # 低的那層是一圈實心降板
            P.add(f"ceiling{k}", m)
    for it, parts in build_furniture(L, spec):
        for mat, m in parts:
            P.add(mat, m)
    mats = make_materials(L, spec, frames, out / "textures", spts, snrm, P, scan_color_lookup(scan), progress)
    sc = P.scene(mats)
    sc.export(out / "scene.glb")
    col = P.collision()
    col.export(out / "collision.glb")
    lo, hi = col.bounds
    # 燈：每 2.5 m 一盞，離天花板 0.5 m
    uv = to_room(L.outline, L.yaw_deg)
    if multi:
        from shapely import affinity

        ruv = affinity.rotate(L.footprint, -L.yaw_deg, origin=(0, 0), use_radians=False)
        u0, v0, u1, v1 = ruv.bounds
        grid = [np.array([u, v]) for u in np.arange(u0 + 1.2, u1, 2.5) for v in np.arange(v0 + 1.2, v1, 2.5)]
        lights = [to_world(g, L.yaw_deg) for g in grid if ruv.contains(Point(*g))]
        sp = json.loads((seg_dir / "模型" / "scene.json").read_text())["spawn"]["position"]  # 掃描模型的出生點（錄影起點，一定在地板上）
        center = np.array([sp[0], sp[2]])
    else:
        lights = [to_world(np.array([u, v]), L.yaw_deg) for u in np.arange(uv[:, 0].min() + 1.2, uv[:, 0].max(), 2.5) for v in np.arange(uv[:, 1].min() + 1.2, uv[:, 1].max(), 2.5)]
        center = to_world(uv.mean(0), L.yaw_deg)
    info = {
        "version": 1, "name": spec.get("name", out.parent.name), "up": "+Y", "unit": "m",
        "render": "scene.glb", "collision": "collision.glb", "shading": "lit",
        "source": f"{seg_dir.parent.name}/{seg_dir.name}",  # 用哪個掃描做的（專案裡的 段/<名> 或 場景/<名>），UI 切換掃描版用
        "lights": [[round(float(x), 3), round(L.floor_y + top - 0.5, 3), round(float(z), 3)] for x, z in lights],
        "spawn": {"position": [round(float(center[0]), 3), round(L.floor_y + 1.5, 3), round(float(center[1]), 3)], "yaw": 0.0},
        "bounds": {"min": [round(float(v), 4) for v in lo], "max": [round(float(v), 4) for v in hi]},
        "tiles": [],
        "stats": {"renderFaces": int(sum(len(g.faces) for g in sc.geometry.values())), "items": len(spec["items"])},
    }
    (out / "scene.json").write_text(json.dumps(info, ensure_ascii=False, indent=2))
    progress(f"完成：{out}（{info['stats']['renderFaces']} 面、{len(spec['items'])} 件家具）")
    return out


def add_parser(sub) -> None:
    p = sub.add_parser("game", help="遊戲版場景（掃描當參考，重建成方塊格局＋參數化家具＋照片材質）")
    s = p.add_subparsers(dest="game_cmd", required=True)
    a = s.add_parser("build", help="照家具清單組一間房")
    a.add_argument("segment", type=Path, help="段資料夾（要有正式模型與 map.db），或合併場景資料夾（場景/<名稱>）")
    a.add_argument("--instances", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.set_defaults(run=lambda args: build(args.segment, args.instances, args.out, progress=lambda m: print(m, flush=True)) and 0)
