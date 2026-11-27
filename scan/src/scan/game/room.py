"""組一間遊戲版房間：掃描量格局、照片做材質、照家具清單（instances.json）擺參數化家具 → scene.glb＋collision.glb＋scene.json。

    scan game build <段資料夾> --instances <instances.json> --out <輸出資料夾>
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import cv2
import numpy as np
import trimesh

from scan.game import furniture as F
from scan.game.layout import Layout, measure, to_room, to_world
from scan.game.materials import draw_planks, draw_speckle, median_color, plane_patch, shrinking_patch, srgb_to_linear, tileable
from scan.game.mesh import Mat, Parts, box, finish_glb, slab_geom, wall, wall_segments

KINDS = {"DiningTable": F.DiningTable, "ShellChair": F.ShellChair, "BarTable": F.BarTable, "Carrel": F.Carrel, "BarStool": F.BarStool,
         "Banquette": F.Banquette, "Pendant": F.Pendant, "WallBoard": F.WallBoard, "PhotoBox": F.PhotoBox, "Workbench": F.Workbench,
         "MetalStool": F.MetalStool, "Counter": F.Counter, "GlassWall": F.GlassWall, "Block": F.Block, "RoundTable": F.RoundTable}
KINDS.update(__import__("scan.game.props", fromlist=["discover"]).discover())
NOT_FITTED = {"Pendant", "WallBoard", "GlassWall"}  # 不用掃描點擬合：吊燈掃描量不到，白板直接貼牆


def kind_label(kind: str) -> str:
    """類別說明的第一句（「大型雷射切割機：……」→「大型雷射切割機」），給檢視器顯示；沒寫說明是 ''。"""
    cls = KINDS.get(kind)
    doc = (getattr(cls, "__doc__", None) or "").strip()
    if not cls or doc.startswith(cls.__name__ + "("):  # dataclass 自動產生的說明
        return ""
    return re.split(r"[：:。（(\n，,]", doc)[0].strip()


def fit_output(spec: dict) -> dict:
    """寫成 instances.fit.json 的樣子：片段已經合進來，不留 includes（當模組讀時會再合一次、家具變兩份）；types 帶檢視器顯示的中文名 label。"""
    out = {k: v for k, v in spec.items() if k != "includes"}
    out["types"] = {k: dict(t, label=t.get("label") or kind_label(t["kind"])) for k, t in spec["types"].items()}
    return out


def not_fitted(spec: dict, it: dict) -> bool:
    """不擬合的類別：NOT_FITTED，或類別自己宣告 no_fit = True（props 裡的吊燈、吊頂物件）。"""
    kind = spec["types"][it["type"]]["kind"]
    return kind in NOT_FITTED or getattr(KINDS.get(kind), "no_fit", False)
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


def load_spec(path: Path) -> dict:
    """讀清單；includes（相對於清單的 glob，例如 "parts/*.json"）的片段依檔名順序合進來：types、colors 補沒有的，items、doors、not_seats 接在後面，
    分區（wall_zones、floor_zones、ceiling_zones）也接在後面；remove_ids 列的 id 從清單拿掉，override_types 直接換掉同名類型的定義，walls／wall_holes（手寫牆線）蓋過清單的。
    一件物件一個片段檔，好幾個人可以同時寫不同物件。"""
    KINDS.update(__import__("scan.game.props", fromlist=["load_project"]).load_project(path))  # <專案>/家具/*.py
    spec = json.loads(path.read_text())
    drop = set()
    for pat in spec.get("includes", []):
        for f in sorted(path.parent.glob(pat)):
            part = json.loads(f.read_text())
            for key in ("types", "colors"):
                spec.setdefault(key, {})
                for k, v in part.get(key, {}).items():
                    spec[key].setdefault(k, v)
            for key in ("items", "doors", "not_seats", "ceiling_zones", "wall_zones", "floor_zones"):
                spec[key] = spec.get(key, []) + part.get(key, [])
            spec.update({k: part[k] for k in ("walls", "wall_holes") if k in part})
            spec["types"].update(part.get("override_types", {}))  # 換掉既有類型的定義（自主教室的椅子換成精修版）
            drop |= set(part.get("remove_ids", []))  # 片段做好的真物件取代主清單的佔位（照片方塊、推測的檯面）
    # 全部合完才拿掉：檔名排在前面的片段也能拿掉後面片段的物件
    spec["items"] = [it for it in spec.get("items", []) if it.get("id") not in drop]
    return spec


def place_matrix(place: dict, yaw_deg: float) -> np.ndarray:
    """模組的 "place"：{"from": [a, b], "to": [c, d]}，場景房間座標的兩點搬到另外兩點（a→c，方向 ab→cd）。回傳場景 glTF 座標的 4×4 剛體。
    掃描追蹤漂移讓模組歪掉時用：照片取景用同一個矩陣，貼片不會偏。"""
    (a, b), (c, d) = [[to_world(np.asarray(p, float), yaw_deg) for p in place[k]] for k in ("from", "to")]
    t = np.arctan2(*(d - c)[::-1]) - np.arctan2(*(b - a)[::-1])
    R = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
    M = np.eye(4)
    M[np.ix_([0, 2], [0, 2])] = R
    M[[0, 2], 3] = c - R @ a
    return M


def module_places(spec: dict, yaw_deg: float) -> dict[str, np.ndarray]:
    return {m["segment"]: place_matrix(m["place"], yaw_deg) for m in spec.get("modules", []) if "place" in m}


def scene_frames(scene_dir: Path, step: int = 3, places: dict | None = None):
    """合併場景：每段的 world_frames 再套「段 → 場景」的轉換（places：模組 place 的修正）。"""
    from scan.share import segment_to_scene

    seg_root = scene_dir.parent.parent / "段"
    return [(s, row, (places or {}).get(name, np.eye(4)) @ M @ T) for name, M in segment_to_scene(scene_dir, seg_root).items() for s, row, T in world_frames(seg_root / name, step)]


DOOR_H = 2.05
DOOR_DEPTH = 0.8  # 門口接通的地板往牆兩邊各伸多少（穿過兩道背對背的薄牆）


def door_frame(L: Layout, d: dict):
    """(門中心 xz, 沿牆方向（寬）, 開門那一側的方向)：門的本地 x 沿牆、本地 +z 是門板打開倒向的那一側。"""
    x, z, yaw = item_world(L, d)
    return np.array([x, z]), np.array([np.cos(yaw), -np.sin(yaw)]), np.array([np.sin(yaw), np.cos(yaw)])


def door_rects(L: Layout, spec: dict, depth: float = DOOR_DEPTH):
    """每扇門接通地板的長方形（世界 XZ 的 shapely）。"""
    from shapely.geometry import Polygon

    out = []
    for d in spec.get("doors", []):
        c, a, n = door_frame(L, d)
        w = d.get("width", 0.9) / 2
        out.append(Polygon([c - a * w - n * depth / 2, c + a * w - n * depth / 2, c + a * w + n * depth / 2, c - a * w + n * depth / 2]))
    return out


def door_parts(L: Layout, spec: dict, top_y: float) -> list:
    """[(材質, 網格)]：門楣（門高到天花板，蓋住整段接通的通道）＋打開 90° 的門板（鉸鏈在 hinge 那側，倒向本地 +z）。"""
    out = []
    for d, rect in zip(spec.get("doors", []), door_rects(L, spec)):
        c, a, n = door_frame(L, d)
        w, h = d.get("width", 0.9), d.get("height", DOOR_H)
        lw = d.get("leaf", w)  # 門板寬：預設＝門洞寬；門洞為了好走加寬過的，門板照實際寬（鉸鏈仍在門洞 hinge 那端）
        yaw = np.arctan2(n[0], n[1])
        for m in slab_geom(rect, L.floor_y + h, top_y):
            out.append((wall_zone(L, spec, c), m))
        side = 1.0 if d.get("hinge", "right") == "right" else -1.0
        hinge = c + a * side * (w / 2 - 0.03)
        leaf = hinge + n * (lw / 2)
        if d.get("style") in ("glass", "frosted"):  # 玻璃門：玻璃板＋四邊黑框
            lh, thick = h - 0.01, 0.04
            out.append((d["style"], box([leaf[0], L.floor_y + h / 2, leaf[1]], [0.015, lh - 0.1, lw - 0.16], yaw)))
            for dz, dy, sz, sy in (  # (沿門板偏移, 離地, 沿門板長, 高)
                (0.0, lh - 0.025, lw - 0.06, 0.05), (0.0, 0.025, lw - 0.06, 0.05), (-(lw - 0.06) / 2 + 0.04, lh / 2, 0.08, lh), ((lw - 0.06) / 2 - 0.04, lh / 2, 0.08, lh)):
                fc = hinge + n * (lw / 2 + dz)  # 框沿著門板（本地 n 方向）排
                out.append(("black_metal", box([fc[0], L.floor_y + dy, fc[1]], [thick, sy, sz], yaw)))
        else:
            out.append(("door_wood", box([leaf[0], L.floor_y + h / 2, leaf[1]], [0.04, h - 0.01, lw - 0.06], yaw)))
        grip = hinge + n * (lw - 0.12)  # 門把：橫穿門板的短棒，在離鉸鏈遠的那一端
        out.append(("black_metal", box([grip[0], L.floor_y + 1.0, grip[1]], [0.14, 0.03, 0.03], yaw)))
    return out


def merge_modules(scene_dir: Path, spec: dict, L: Layout, base: Path) -> dict:
    """合併場景的清單＝各模組（每個空間在自己那段錄影的房間座標裡寫的清單）搬到場景的房間座標，再加上場景自己的項目。
    spec["modules"]：[{"name", "segment"（段資料夾名）, "spec"（清單路徑，相對於場景清單）}]。模組清單要有 frame（yaw_deg）與 region（房間座標多邊形：
    這個空間的範圍）；模組的牆色（colors.wall）、地板色（colors.floor，沒有就用取樣點 floor_patch）、分區只套在 region 裡。類型、id 前面加模組名，不會撞名。
    模組可以帶 exclude（模組房間座標多邊形，或多邊形的清單）：這塊交給別的模組（例如走廊順便掃到的一角，那間教室另外掃了），region、牆線挖掉，裡面的物件、門拿掉；
    remove_ids：再點名拿掉模組的物件（交接處兩邊都做了的門板）。
    模組帶 "place"（見 place_matrix）＝擺正：物件一律 fixed，掃描已經不在那裡，不能再擬合。
    模組帶 "drawing"（drawing.json，路徑相對於場景清單）＝網頁畫的佈局，經 drawing.to_spec 轉成模組清單；沒有 "segment"，座標已經是場景的房間座標（M＝單位矩陣）。"""
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union

    from scan.share import segment_to_scene

    mats = segment_to_scene(scene_dir, scene_dir.parent.parent / "段")
    places = module_places(spec, L.yaw_deg)
    mats = {k: places.get(k, np.eye(4)) @ m for k, m in mats.items()}
    out = {k: v for k, v in spec.items() if k != "modules"}
    out.setdefault("types", {})
    for key in ("items", "wall_zones", "floor_zones", "ceiling_zones", "not_seats"):
        out[key] = list(spec.get(key, []))
    out["colors"] = dict(spec.get("colors", {}))
    for mod in spec["modules"]:
        if "drawing" in mod:  # 網頁畫的佈局（沒有掃描、沒有段）：房間座標已經是場景的，不用搬
            from scan.game.drawing import to_spec

            ms = to_spec(json.loads((base / mod["drawing"]).read_text()))
            ms.setdefault("floor_draw", {"kind": "wood"})  # 手畫的房間沒有照片可截
        else:
            ms = load_spec(base / mod["spec"])
        M, yaw0, name = mats[mod["segment"]] if "segment" in mod else np.eye(4), ms["frame"]["yaw_deg"], mod["name"]
        turn = np.degrees(np.arctan2(M[0, 2], M[0, 0]))  # 段 → 場景繞 Y 轉幾度（place 的 yaw 慣例）

        def tf(uv, yaw0=yaw0, M=M):
            x, z = to_world(np.asarray(uv, float), yaw0)
            q = M @ [x, 0.0, z, 1.0]
            return [round(float(c), 4) for c in to_room(np.array([q[0], q[2]]), L.yaw_deg)]

        ms["items"] = [it for it in ms["items"] if it.get("id") not in set(mod.get("remove_ids", []))]  # 交接處兩邊都做了的（門板）
        ex = mod.get("exclude", [])
        polys = ex if ex and isinstance(ex[0][0], list) else [ex]  # 一個多邊形，或好幾個（走廊兩頭各交給一個模組）
        cut = unary_union([Polygon(p) for p in polys if p])
        if not cut.is_empty:
            ms["region"] = [list(c) for c in Polygon(ms["region"]).difference(cut).exterior.coords[:-1]]
            ms["items"] = [it for it in ms["items"] if not cut.contains(Point(it["u"], it["v"]))]
            ms["doors"] = [d for d in ms.get("doors", []) if not cut.contains(Point(d["u"], d["v"]))]
        region = Polygon(ms["region"])
        for t, d in ms["types"].items():
            out["types"][f"{name}/{t}"] = {k: v for k, v in d.items() if k != "label"}  # label 是 fit.json 給檢視器的，不是家具參數
        for it in ms["items"]:
            it = dict(it, type=f"{name}/{it['type']}", rot=round(float(it["rot"] + yaw0 - turn - L.yaw_deg), 2),
                      axis=round(float(it.get("axis", 0.0) + yaw0 - turn - L.yaw_deg), 3))  # 模組的房間方向在場景座標裡轉了多少（整理用）
            it["u"], it["v"] = tf([it["u"], it["v"]])
            if "id" in it:
                it["id"] = f"{name}-{it['id']}"
            if "place" in mod:
                it["fixed"] = True
            if "fit" in it:  # 模組建置時已經擬合驗證過在場：合併的對齊有幾公分誤差，不再拿來判斷要不要刪
                it.pop("sure", None)
            out["items"].append(it)
        out["not_seats"] += [dict(n, **dict(zip("uv", tf([n["u"], n["v"]])))) for n in ms.get("not_seats", [])]
        for u0, v0, u1, v1 in ms.get("no_walls", []):  # 轉過以後長方形可能不再貼軸：取外包，no_walls 本來就要框得很窄
            (a, b), (c, d) = tf([u0, v0]), tf([u1, v1])
            out.setdefault("no_walls", []).append([min(a, c), min(b, d), max(a, c), max(b, d)])
        for d in ms.get("doors", []):
            out.setdefault("doors", []).append(dict(d, **dict(zip("uv", tf([d["u"], d["v"]]))), rot=round(float(d["rot"] + yaw0 - turn - L.yaw_deg), 2)))

        def zone(z, zone_name):
            g = Polygon(z["poly"]) if "poly" in z else Polygon([(z.get("u_min", -1e3), z.get("v_min", -1e3)), (z.get("u_max", 1e3), z.get("v_min", -1e3)),
                                                                 (z.get("u_max", 1e3), z.get("v_max", 1e3)), (z.get("u_min", -1e3), z.get("v_max", 1e3))])
            g = g.intersection(region)
            pieces = []
            for part in getattr(g, "geoms", [g]):  # exclude 把 region 切開時，分區也跟著斷成好幾塊（同一個名字、同一個材質）
                if part.geom_type != "Polygon" or part.is_empty:
                    continue
                r = {k: v for k, v in z.items() if k not in ("poly", "u_min", "u_max", "v_min", "v_max", "patch")}
                r.update(name=zone_name, poly=[tf(c) for c in np.array(part.exterior.coords)[:-1]])
                if "patch" in z:
                    r["patch"] = tf(z["patch"][:2]) + list(z["patch"][2:])
                pieces.append(r)
            return pieces

        out["wall_zones"] += [r for z in ms.get("wall_zones", []) for r in zone(z, f"{name}/{z['name']}")]
        out["floor_zones"] += [r for z in ms.get("floor_zones", []) for r in zone(z, f"{name}/{z['name']}")]
        out["ceiling_zones"] += [r for z in ms.get("ceiling_zones", []) for r in zone(z, f"{name}/{z['name']}")]
        whole = {"poly": ms["region"]}
        wall_c = ms.get("colors", {}).get("wall")
        out["wall_zones"] += zone(dict(whole, **({"srgb": wall_c["srgb"], "from": wall_c.get("from", "")} if wall_c else {})), f"{name}/wall")
        floor_c = ms.get("colors", {}).get("floor")  # 指定顏色優先：照片截的地板在合併場景裡常被別段的反光、偏色拉走；兩個都有就是照片紋理校成這個顏色
        out["floor_zones"] += zone(dict(whole, **({"srgb": floor_c["srgb"], "from": floor_c.get("from", "")} if floor_c else {}),
                                        **({"patch": ms["floor_patch"]} if "floor_patch" in ms else {}), **({"draw": ms["floor_draw"]} if "floor_draw" in ms else {})), f"{name}/floor")
        if "walls" in ms:
            walls = Polygon(ms["walls"]).buffer(0).difference(cut)
            holes = [h for h in ms.get("wall_holes", []) if not cut.contains(Polygon(h))]
            for g in getattr(walls, "geoms", [walls]):  # 挖掉 exclude 可能切成好幾塊
                out.setdefault("wall_outlines", []).append({"name": name, "region": [tf(c) for c in ms["region"]], "poly": [tf(c) for c in g.exterior.coords[:-1]],
                                                            "holes": [[tf(c) for c in h] for h in holes]})
        for k, c in ms.get("colors", {}).items():
            if k not in ("wall", "floor") and not k.startswith("ceiling"):  # 天花板是整個場景一起的，模組的不往上帶
                out["colors"].setdefault(k, c)
    return out


def apply_walls(L: Layout, spec: dict) -> None:
    """清單手寫的牆線（walls：房間座標多邊形，牆的內側；wall_holes：裡面實心的牆、柱子）蓋過自動量的格局。單段的 walls 換掉整個格局；合併場景裡模組的 walls 換掉它 region 裡的格局
    （高櫃、機台在掃描裡跟牆分不開，自動量會刻出假牆、量歪牆線）。"""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    outs = spec.get("wall_outlines", []) + ([{"poly": spec["walls"], "holes": spec.get("wall_holes", [])}] if "walls" in spec else [])
    if not outs:
        return
    world = lambda pts: Polygon(to_world(np.asarray(pts, float), L.yaw_deg)).buffer(0)
    rest = L.footprint if L.footprint is not None else Polygon(L.outline)
    for o in outs:
        rest = rest.difference(world(o["region"])) if "region" in o else Polygon()
    rest = rest.buffer(-0.15, join_style="mitre").buffer(0.15, join_style="mitre")  # 切剩的細條不要（直角保持直角）
    rooms = [world(o["poly"]).difference(unary_union([world(h) for h in o.get("holes", [])])) for o in outs]  # holes：房間裡的實心牆、柱子
    L.footprint = unary_union([rest, *rooms]).buffer(0)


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
        if not_fitted(spec, it) or it.get("wall") or it.get("fixed"):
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


SNAP_DEG = 20.0  # 跟房間方向差這麼多以內的轉角拉回 0／90／180／270
ALIGN_M = 0.12  # 同類、同方向的家具，座標差這麼多以內排成一直線


def _chain(vals: np.ndarray, gap: float) -> list[np.ndarray]:
    """一維的值依序排，相鄰差 < gap 的歸同一群；回傳每群的索引。"""
    order = np.argsort(vals)
    groups, cur = [], [order[0]]
    for a, b in zip(order[:-1], order[1:]):
        if vals[b] - vals[a] < gap:
            cur.append(b)
        else:
            groups.append(np.array(cur))
            cur = [b]
    return groups + [np.array(cur)]


def tidy(spec: dict) -> dict:
    """擬合後排整齊：轉角拉回房間方向的直角，同類同方向的家具座標相近的對成一排（擬合一件件微調，會差幾度、幾公分）。
    合併場景裡每件的 axis 是它所屬模組的房間方向（在場景座標裡）；吊燈、貼牆的、標 free_rot 或 fixed（量準的）的不動。"""
    spec = json.loads(json.dumps(spec))
    movable = [it for it in spec["items"] if not not_fitted(spec, it) and not it.get("wall") and not it.get("free_rot") and not it.get("fixed")]
    for it in movable:
        a = it.get("axis", 0.0)
        r = it["rot"] - a
        k = round(r / 90) * 90
        if abs(r - k) < SNAP_DEG:
            it["rot"] = round(a + k, 2)
    groups: dict = {}
    for it in movable:
        groups.setdefault((it["type"], it.get("axis", 0.0), round(it["rot"] - it.get("axis", 0.0)) % 180), []).append(it)
    for (_, a, _), its in groups.items():
        if len(its) < 2:
            continue
        c, s_ = np.cos(np.radians(a)), np.sin(np.radians(a))
        P = np.array([[it["u"], it["v"]] for it in its]) @ np.array([[c, -s_], [s_, c]])  # 轉到模組自己的房間方向
        for k in range(2):
            for g in _chain(P[:, k], ALIGN_M):
                P[g, k] = P[g, k].mean()
        Q = P @ np.array([[c, s_], [-s_, c]])
        for it, (u, v) in zip(its, Q):
            it["u"], it["v"] = round(float(u), 3), round(float(v), 3)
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
             for it, parts in build_furniture(L, spec) if not not_fitted(spec, it)}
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
    """掃描網格（貼圖，或合併場景快速融合的頂點色）→ (三角形中心的 KD 樹, 每個三角形的 sRGB 顏色 0–1)。"""
    from scipy.spatial import cKDTree

    vis = scan.visual.to_color() if hasattr(scan.visual, "to_color") else scan.visual
    vc = np.asarray(vis.vertex_colors, float)[:, :3] / 255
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


def solid(area):
    """shapely 幾何只留外圈、洞補滿。柱子、房間之間沒掃到的夾層四周都有牆，底下照樣鋪地板、蓋天花板：
    網頁是雙面材質看不出來，匯到遊戲引擎（背面剔除）會從縫裡看到外面。"""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    return unary_union([Polygon(g.exterior) for g in getattr(area, "geoms", [area]) if not g.is_empty])


def ceiling_pieces(L: Layout, spec: dict) -> list:
    """[(材質名, shapely 範圍, 離地高度)]：自動量的天花板層（ceiling0、ceiling1…），被清單 ceiling_zones（h：離地高度）蓋過的地方換成指定高度。
    自動量的常把中央挑高當成整片降板（跨域：中央實際 3.03 m，量成 2.36 m，吊燈、捲線器都被藏在上面）。"""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    area = solid(L.footprint if L.footprint is not None else Polygon(L.outline))
    zones = [(z["name"], zone_poly(L, z).intersection(area), float(z["h"])) for z in spec.get("ceiling_zones", [])]
    cover = unary_union([g for _, g, _ in zones]) if zones else Polygon()
    out = [(f"ceiling{k}", poly.buffer(0).difference(cover), h) for k, (poly, h) in enumerate(L.ceilings)]  # 自動量的降板可能自相交
    # 自動量的天花板沒蓋到的（牆邊、手寫牆線外推的地方、房間交界）用最高那層補滿：匯到遊戲引擎抬頭不會看到天空
    k, (_, hi) = max(enumerate(L.ceilings), key=lambda e: e[1][1], default=(0, (None, 2.6)))
    rest = area.difference(unary_union([g for _, g, _ in out + zones]))
    return [(n, g, h) for n, g, h in out + zones + [(f"ceiling{k}", rest, hi)] if not g.is_empty and g.area > 1e-4]


def floor_pieces(L: Layout, spec: dict) -> list:
    """[(材質名, shapely 範圍)]：清單 floor_zones 依序切走自己的範圍，剩下的是 floor。"""
    from shapely.geometry import Polygon

    rest = solid(L.footprint if L.footprint is not None else Polygon(L.outline))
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


def photo_box_mats(L: Layout, spec: dict, frames, tex_dir: Path, lookup=None, progress=print) -> dict:
    """照片方塊的材質：正面截最正對的照片整張貼上，側面用照片中位色；截不到就整個用掃描色（沒給 lookup 用灰色）。"""
    mats = {}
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
        near = frames if pb.pick is None else [f for f in frames if abs(f[1].idx - pb.pick) <= 6]  # 指定幀：牆後空間的背板要挑沒人、沒反光的那張
        img, score = plane_patch(near, c, e1, e2, pb.width, px=max(8, int(pb.width * ppm)), size_v=pb.height, px_v=max(8, int(pb.height * ppm)),
                                 max_dist=max(2.6, 1.3 * max(pb.width, pb.height) + 0.8) if pb.pick is None else 8.0, tol=pb.tol, min_front=pb.min_front)
        if img is None:
            col = scan_color([m for _, m in parts_], lookup) if lookup is not None else None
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

    return mats


def recolor(img: np.ndarray, srgb) -> np.ndarray:
    """BGR 照片逐通道縮放，平均色變成 srgb（0–1）：留紋理、換顏色。"""
    gain = np.asarray(srgb, float)[::-1] * 255 / np.maximum(img.reshape(-1, 3).mean(0), 1)
    return np.clip(img * gain, 0, 255).astype(np.uint8)


def make_materials(L: Layout, spec: dict, frames, tex_dir: Path, floor_pts, floor_nrm, parts: Parts, lookup, progress=print) -> dict[str, Mat]:
    tex_dir.mkdir(parents=True, exist_ok=True)
    mats = {"black_metal": Mat((0.02, 0.02, 0.02), roughness=0.45, metallic=0.7), "gold": Mat((0.75, 0.55, 0.2), roughness=0.3, metallic=1.0),
            "glass": Mat((0.75, 0.85, 0.85), roughness=0.05, alpha=0.18),
            "frosted": Mat((0.9, 0.92, 0.92), roughness=0.4, alpha=0.8),
            "lamp_glow": Mat((1.0, 1.0, 1.0), emissive=(1.0, 0.95, 0.85))}

    def patch(name, center_xz, y, size, tile, srgb=None):
        img, score, used = shrinking_patch(frames, center_xz, y, size, L.yaw_deg)
        size, tile = used, tile * used / size  # 縮小了，貼圖鋪的邊長跟著縮
        if img is None:
            progress(f"材質 {name}：找不到合適的照片，用顏色")
            return None
        if srgb is not None:  # 紋理照片、顏色照清單：照片常被窗光、白平衡帶得偏灰偏藍
            img = recolor(img, srgb)
        p = tex_dir / f"{name.replace('/', '_')}.jpg"
        cv2.imwrite(str(p), tileable(img), [cv2.IMWRITE_JPEG_QUALITY, 90])
        progress(f"材質 {name}：從照片截 {size} m 見方（分數 {score:.0f}）" + (f"，平均色校成 {srgb}" if srgb is not None else ""))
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
    floor_c = spec.get("colors", {}).get("floor")  # 指定顏色優先（同合併場景）：反光、偏色的地板截不到好照片；也有 floor_patch 就用照片紋理、校成這個顏色
    if floor_c and "floor_patch" not in spec:
        progress(f"材質 floor：清單指定 {floor_c['srgb']}（{floor_c.get('from', '')}）")
        mats["floor"] = Mat(tuple(srgb_to_linear(floor_c["srgb"])))
    else:
        mats["floor"] = patch("floor", to_world(free, L.yaw_deg), L.floor_y, 0.8, 0.8, floor_c and floor_c["srgb"]) or Mat((0.7, 0.68, 0.64))
    tables = [it for it in spec["items"] if spec["types"][it["type"]]["kind"] == "DiningTable"]  # 木紋從第一張餐桌的桌面截（合併場景的類型名有模組前綴）
    th = spec["types"][tables[0]["type"]].get("height", 0.74) if tables else 0.0
    mats["wood"] = (patch("wood", item_world(L, tables[0])[:2], L.floor_y + th, 0.5, 0.5) if tables else None) or Mat((0.72, 0.56, 0.38))

    def drawn(name, z):
        """分區 draw：照片截不到地板時用程式畫，wood 木地板（寬 width、長 length，順 u 方向）、speckle 地毯。"""
        d, srgb = z["draw"], z.get("srgb", (0.7, 0.68, 0.64))
        tile = 1.6 if d["kind"] == "speckle" else 4.8
        seed = sum(name.encode())  # 分區各畫各的，重建結果不變
        img = draw_speckle(srgb, seed=seed) if d["kind"] == "speckle" else draw_planks(srgb, d.get("width", 0.15), d.get("length", 1.5), seed=seed)
        pth = tex_dir / f"{name.replace('/', '_')}.jpg"
        cv2.imwrite(str(pth), img, [cv2.IMWRITE_JPEG_QUALITY, 88])
        progress(f"材質 {name}：程式畫 {d['kind']}，平均色 {srgb}")
        return Mat((1.0, 1.0, 1.0), texture=pth, tile=tile, uv_yaw=L.yaw_deg)

    # 分區：清單指定從照片截一塊（patch）、程式畫（draw）或指定顏色（srgb）；都沒有就跟一般地板／牆一樣
    for kind, zones in (("floor", spec.get("floor_zones", [])), ("wall", spec.get("wall_zones", []))):
        for z in zones:
            name = z["name"]
            if "draw" in z:
                mats[name] = drawn(name, z)
                continue
            if "patch" in z:
                size = z.get("size", 0.8)
                if kind == "floor":
                    m = patch(name, to_world(np.array(z["patch"][:2]), L.yaw_deg), L.floor_y, size, size, z.get("srgb"))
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

    mats.update(photo_box_mats(L, spec, frames, tex_dir, lookup, progress))

    # 布料、皮革、長椅、牆、天花板：遊戲版表面附近的掃描顏色（掃描貼圖已處理遮擋，比直接拿照片取色穩；
    # 牆用照片正射截圖會截到長椅軟墊，先用單色）
    fallback = {"fabric_green": (0.6, 0.65, 0.63), "leather_tan": (0.5, 0.42, 0.33), "fabric_light": (0.78, 0.8, 0.76), "wall": (0.6, 0.58, 0.58), "board_white": (0.88, 0.9, 0.9), "bench_wood": (0.55, 0.42, 0.3), "door_wood": (0.62, 0.5, 0.38),
                "ceiling0": (0.86, 0.86, 0.84), "ceiling1": (0.16, 0.22, 0.26)}
    picked = dict(spec.get("colors", {}))  # 清單裡看照片定的顏色優先（掃描與照片自動取色都會被陰影、背光帶偏）
    for z in spec.get("wall_zones", []) + spec.get("floor_zones", []) + spec.get("ceiling_zones", []):  # 分區顏色：沒指定就跟一般牆一樣從掃描取
        fallback.setdefault(z["name"], fallback["wall"])
        if "srgb" in z:
            picked.setdefault(z["name"], {"srgb": z["srgb"], "from": z.get("from", "")})
    for name in parts.meshes:
        if name in mats:
            continue
        fb = fallback.get(name, (0.6, 0.6, 0.6))
        if name in picked:  # 清單顏色可以帶 alpha（< 1 半透明，例如煙色玻璃上蓋）、emissive（sRGB 發光，例如窗外天空）
            mats[name] = Mat(tuple(srgb_to_linear(picked[name]["srgb"])), alpha=float(picked[name].get("alpha", 1.0)),
                             emissive=tuple(srgb_to_linear(picked[name].get("emissive", (0.0, 0.0, 0.0)))))
            progress(f"材質 {name}：清單指定 {picked[name]['srgb']}（{picked[name].get('from', '')}）")
            continue
        c = scan_color(parts.meshes[name], lookup)
        progress(f"材質 {name}：" + (f"掃描色 {np.round(c, 2).tolist()}（sRGB）" if c is not None else "附近沒有掃描，用預設色"))
        mats[name] = Mat(tuple(srgb_to_linear(c if c is not None else fb)))
    return mats


def no_wall(L: Layout, spec: dict, a, b) -> bool:
    """牆段兩端都在 spec["no_walls"]（房間座標的 [u0, v0, u1, v1] 清單）裡：不長牆。門洞接到整組搬進來的舊模型時，尾端不要封死。"""
    p, q = to_room(np.array([a, b]), L.yaw_deg)
    return any(min(p[0], q[0]) > u0 and max(p[0], q[0]) < u1 and min(p[1], q[1]) > v0 and max(p[1], q[1]) < v1 for u0, v0, u1, v1 in spec.get("no_walls", []))


def attach_transform(yaw_from: float, yaw_to: float, du: float, dv: float, dy: float) -> np.ndarray:
    """舊遊戲版世界 → 這個場景世界的 4×4：舊房間座標＋(du, dv)＝這個場景的房間座標，高度差 dy。"""

    def g(p):
        x, z = to_world(to_room(np.array([p[0], p[2]]), yaw_from) + [du, dv], yaw_to)
        return np.array([x, p[1] + dy, z])

    T = np.eye(4)
    T[:3, 3] = g(np.zeros(3))
    for i in range(3):
        T[:3, i] = g(np.eye(3)[i]) - T[:3, 3]
    return T


def attach_models(L: Layout, spec: dict, base: Path, sc: trimesh.Scene) -> tuple[list, list]:
    """spec["attach"]：[{"game"（遊戲版資料夾，相對於清單）, "du", "dv", "carve"}]。原始錄影已經不在、不能重建的遊戲版，把建好的模型整組搬進 sc（材質、貼圖照舊）。
    carve：舊房間座標的 [u0, v0, u1, v1] 清單，整面落在框裡的直立面拿掉（舊模型的門洞當時外面沒東西，兩頭是封死的）。回傳 (碰撞網格, 燈)。"""

    def carved(m, frame, boxes):
        uv, y = to_room(m.vertices[:, [0, 2]], frame["yaw_deg"])[m.faces], m.vertices[m.faces][:, :, 1] - frame["floor_y"]
        drop = np.zeros(len(m.faces), bool)
        for u0, v0, u1, v1 in boxes:
            drop |= (uv[:, :, 0].min(1) > u0) & (uv[:, :, 0].max(1) < u1) & (uv[:, :, 1].min(1) > v0) & (uv[:, :, 1].max(1) < v1) & (y.max(1) > 0.05) & (y.min(1) < 2.0)
        m.update_faces(~drop)
        return m

    cols, lights = [], []
    for a in spec.get("attach", []):
        game = base / a["game"]
        frame = json.loads((game / "instances.fit.json").read_text())["frame"]
        T = attach_transform(frame["yaw_deg"], L.yaw_deg, a["du"], a["dv"], L.floor_y - frame["floor_y"])
        old = trimesh.load(game / "模型" / "scene.glb")
        for node in old.graph.nodes_geometry:
            M, g = old.graph[node]
            m = old.geometry[g].copy()
            m.apply_transform(M)
            carved(m, frame, a.get("carve", []))
            m.apply_transform(T)
            sc.add_geometry(m, geom_name=f"{game.name}/{g}", node_name=f"{game.name}/{node}")
        c = carved(trimesh.load(game / "模型" / "collision.glb", force="mesh"), frame, a.get("carve", []))
        c.apply_transform(T)
        cols.append(c)
        info = json.loads((game / "模型" / "scene.json").read_text())
        lights += [[round(float(x), 3) for x in (T @ [*p, 1.0])[:3]] for p in info["lights"]]
    return cols, lights


def build(seg_dir: Path, instances: Path, out: Path, progress=print) -> Path:
    """seg_dir：段資料夾，或合併場景資料夾（有 場景.json：多房間格局、照片從每段錄影取）。"""
    from shapely.geometry import MultiPolygon, Point

    spec = load_spec(instances)
    multi = (seg_dir / "場景.json").exists()
    progress("讀掃描、量格局")
    scan = trimesh.load(seg_dir / "模型" / "scene.glb", force="mesh")
    L = measure(scan, multi=multi)
    if not multi and "yaw_deg" in spec.get("frame", {}):  # 房間座標以清單為準：掃描重建後自動量的方向會差零點幾度，清單裡的座標不能跟著轉
        if abs(spec["frame"]["yaw_deg"] - L.yaw_deg) > 0.01:
            progress(f"房間方向用清單的 {spec['frame']['yaw_deg']}°（這次量到 {L.yaw_deg}°）")
        L.yaw_deg = spec["frame"]["yaw_deg"]
    from scan.game.layout import sample

    spts, snrm = sample(scan, 4_000_000 if multi else 1_500_000)
    progress(f"地板 y={L.floor_y:.3f}、主方向 {L.yaw_deg:.1f}°、牆 {len(L.outline)} 段、天花板 {[round(h, 2) for _, h in L.ceilings]} m")
    frames = scene_frames(seg_dir, places=module_places(spec, L.yaw_deg)) if multi else world_frames(seg_dir)
    out.mkdir(parents=True, exist_ok=True)
    if "modules" in spec:
        spec = merge_modules(seg_dir, spec, L, instances.parent)
        progress(f"模組：{', '.join(m['name'] for m in json.loads(instances.read_text())['modules'])} → {len(spec['items'])} 件")
    apply_walls(L, spec)

    spec = fit_items(L, spec, spts, progress)
    spec = tidy(fit_items(L, add_seats(L, spec, spts, snrm, progress), spts, progress))
    spec["frame"] = {"yaw_deg": L.yaw_deg, "floor_y": L.floor_y}  # 房間座標的定義：合併場景把這份當模組時用
    (out.parent / "instances.fit.json").write_text(json.dumps(fit_output(spec), ensure_ascii=False, indent=1))

    P = Parts()
    ceils = ceiling_pieces(L, spec)
    top = max(h for _, _, h in ceils) if ceils else 2.6
    if spec.get("doors"):  # 門口：地板接通一塊（牆會沿著它長出門框兩側），上面補門楣、放打開的門板
        from shapely.geometry import Polygon as _Poly
        from shapely.ops import unary_union

        L.footprint = unary_union([L.footprint if L.footprint is not None else _Poly(L.outline), *door_rects(L, spec)]).buffer(0)
    for name, piece in floor_pieces(L, spec):
        for m in slab_geom(piece, L.floor_y - 0.05, L.floor_y):
            P.add(name, m)
    area = L.footprint if L.footprint is not None else L.outline
    for mat, m in door_parts(L, spec, L.floor_y + top + 0.05):
        P.add(mat, m)
    for a, b, n in wall_segments(area):
        if not no_wall(L, spec, a, b):
            P.add(wall_zone(L, spec, (a + b) / 2), wall(a, b, n, L.floor_y, L.floor_y + top + 0.05))
    for name, poly, h in ceils:
        for m in slab_geom(poly, L.floor_y + h, L.floor_y + top + 0.05):  # 低的那層是一圈實心降板
            P.add(name, m)
    for it, parts in build_furniture(L, spec):
        for mat, m in parts:
            P.add(mat, m)
    mats = make_materials(L, spec, frames, out / "textures", spts, snrm, P, scan_color_lookup(scan), progress)
    sc = P.scene(mats)
    extra_col, extra_lights = attach_models(L, spec, instances.parent, sc)
    sc.export(out / "scene.glb")
    col = trimesh.util.concatenate([P.collision(), *extra_col])
    col.export(out / "collision.glb")
    lo, hi = col.bounds
    # 燈：每 2.5 m 一盞，離「那裡的」天花板 0.5 m（照最高天花板放，降板會在燈上面、背光變黑）
    def light_h(x, z):
        hs = [h for _, g, h in ceils if g.contains(Point(x, z))]
        return (min(hs) if hs else top) - 0.5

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
        "lights": [[round(float(x), 3), round(L.floor_y + light_h(x, z), 3), round(float(z), 3)] for x, z in lights] + extra_lights,
        "spawn": {"position": [round(float(center[0]), 3), round(L.floor_y + 1.5, 3), round(float(center[1]), 3)], "yaw": 0.0},
        "bounds": {"min": [round(float(v), 4) for v in lo], "max": [round(float(v), 4) for v in hi]},
        "tiles": [],
        "stats": {"renderFaces": int(sum(len(g.faces) for g in sc.geometry.values())), "items": len(spec["items"])},
    }
    (out / "scene.json").write_text(json.dumps(info, ensure_ascii=False, indent=2))
    finish_glb(out / "scene.glb", info["lights"])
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
    from scan.game.tour import add_parser as tour_parser

    tour_parser(s)
    from scan.game.ai import add_parser as ai_parser

    ai_parser(s)
