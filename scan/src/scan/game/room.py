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
from scan.game.materials import horizontal_patch, median_color, srgb_to_linear, tileable
from scan.game.mesh import Mat, Parts, slab, walls

KINDS = {"DiningTable": F.DiningTable, "ShellChair": F.ShellChair, "BarTable": F.BarTable, "Carrel": F.Carrel, "BarStool": F.BarStool,
         "Banquette": F.Banquette, "Pendant": F.Pendant}
FURNITURE_ARGS = {"length"}  # 個別項目可以覆蓋的尺寸
ABSENT_CM = 10.0  # 推測的家具擬合後，表面離掃描點的中位距離（單向）還超過這麼多，判定那裡沒有東西


def world_frames(seg_dir: Path, step: int = 3):
    """[(Seg, frames.csv 列, 相機 → scene.glb 世界 4×4)]，每 step 幀取一張。"""
    from scan.fuse import match_frames, open_segs
    from scan.rtab import camera_poses
    from scan.share import _gltf_world

    world = _gltf_world(seg_dir)
    (seg,) = open_segs([seg_dir / "raw"])
    return [(s, row, world @ T) for s, row, T in match_frames([seg], camera_poses(seg_dir / "map.db"))[::step]]


def item_world(L: Layout, it: dict):
    """清單的房間座標 → (世界 x, z, place() 用的 yaw 弧度)。家具本地 x 轉到房間方向 rot 度。"""
    x, z = to_world(np.array([it["u"], it["v"]]), L.yaw_deg)
    return float(x), float(z), -np.radians(it["rot"] + L.yaw_deg)


def build_furniture(L: Layout, spec: dict) -> list:
    out = []
    for it in spec["items"]:
        t = dict(spec["types"][it["type"]])
        cls = KINDS[t.pop("kind")]
        t.update({k: it[k] for k in FURNITURE_ARGS if k in it})
        x, z, yaw = item_world(L, it)
        out.append((it, F.place(cls(**t).parts(), x, z, yaw, L.floor_y)))
    return out


def fit_items(L: Layout, spec: dict, scan_pts, progress=print) -> dict:
    """每件家具用掃描點微調位置與朝向（吊燈不調：掃描量不到）。回傳新的清單，每項多 fit：{before_cm, after_cm, shift_cm, turn_deg}。"""
    from scan.game.fit import fit_item, presence

    spec = json.loads(json.dumps(spec))
    errs = []
    for it, parts in build_furniture(L, spec):
        if spec["types"][it["type"]]["kind"] == "Pendant":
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
    spec["removed"] = gone
    spec["items"] = [it for it in spec["items"] if it not in gone]
    progress(f"擬合：{len(errs)} 件，表面離掃描點的中位距離 {np.nanmedian(errs) * 100:.1f} cm；推測的有 {len(gone)} 件掃描裡沒有，拿掉")
    return spec


def make_materials(L: Layout, spec: dict, frames, tex_dir: Path, floor_pts, floor_nrm, progress=print) -> dict[str, Mat]:
    tex_dir.mkdir(parents=True, exist_ok=True)
    mats = {"black_metal": Mat((0.02, 0.02, 0.02), roughness=0.45, metallic=0.7), "gold": Mat((0.75, 0.55, 0.2), roughness=0.3, metallic=1.0),
            "lamp_glow": Mat((1.0, 1.0, 1.0), emissive=(1.0, 0.95, 0.85))}

    def patch(name, center_xz, y, size, tile):
        img, score = horizontal_patch(frames, center_xz, y, size, L.yaw_deg)
        if img is None:
            progress(f"材質 {name}：找不到合適的照片，用顏色")
            return None
        p = tex_dir / f"{name}.jpg"
        cv2.imwrite(str(p), tileable(img), [cv2.IMWRITE_JPEG_QUALITY, 90])
        progress(f"材質 {name}：從照片截 {size} m 見方（分數 {score:.0f}）")
        return Mat((1.0, 1.0, 1.0), texture=p, tile=tile)

    def items(t):
        return [it for it in spec["items"] if it["type"] == t]

    # 地板：掃描確實有地板（附近 0.5 m 內地板點夠密）的格點裡，離家具最遠的
    occupied = np.array([[it["u"], it["v"]] for it in spec["items"]])
    room_uv = to_room(L.outline, L.yaw_deg)
    gu, gv = np.meshgrid(np.linspace(room_uv[:, 0].min() + 0.6, room_uv[:, 0].max() - 0.6, 30), np.linspace(room_uv[:, 1].min() + 0.6, room_uv[:, 1].max() - 0.6, 30))
    g = np.c_[gu.ravel(), gv.ravel()]
    up = (floor_nrm[:, 1] > 0.95) & (np.abs(floor_pts[:, 1] - L.floor_y) < 0.03)
    from scipy.spatial import cKDTree

    density = np.array([len(x) for x in cKDTree(to_room(floor_pts[up][:, [0, 2]], L.yaw_deg)).query_ball_point(g, 0.5)])
    ok = density > np.percentile(density, 60)
    g = g[ok]
    free = g[np.argmax(np.min(np.linalg.norm(g[:, None] - occupied[None], axis=2), 1))]
    mats["floor"] = patch("floor", to_world(free, L.yaw_deg), L.floor_y, 0.8, 0.8) or Mat((0.7, 0.68, 0.64))
    t0 = items("table")[0]
    th = spec["types"]["table"]["height"]
    mats["wood"] = patch("wood", item_world(L, t0)[:2], L.floor_y + th, 0.5, 0.5) or Mat((0.72, 0.56, 0.38))

    def color(name, pts, fallback):
        if not len(pts):
            return Mat(fallback)
        c = srgb_to_linear(median_color(frames, np.asarray(pts)))
        progress(f"材質 {name}：照片中位色 {np.round(c, 3).tolist()}（線性）")
        return Mat(tuple(c))

    def seat_pts(t, h):
        return [[x, L.floor_y + h, z] for x, z, _ in (item_world(L, it) for it in items(t))]

    mats["fabric_green"] = color("fabric_green", seat_pts("chair", 0.47), (0.45, 0.52, 0.5))
    mats["leather_tan"] = color("leather_tan", seat_pts("stool", spec["types"]["stool"].get("seat_h", 0.72) + 0.01), (0.45, 0.35, 0.25))
    mats["fabric_light"] = color("fabric_light", seat_pts("bench", spec["types"]["bench"].get("seat_h", 0.47) + 0.01), (0.75, 0.78, 0.74))
    # 牆：輪廓每段中點往內 5 cm、離地 1.6 m
    wall_pts = []
    n = len(L.outline)
    for i in range(n):
        a, b = L.outline[i], L.outline[(i + 1) % n]
        mid = (a + b) / 2
        inward = np.mean(L.outline, 0) - mid
        p = mid + inward / np.linalg.norm(inward) * 0.05
        wall_pts.append([p[0], L.floor_y + 1.6, p[1]])
    mats["wall"] = color("wall", wall_pts, (0.6, 0.58, 0.58))
    # 天花板：照片裡多半是背光、又常是燈，取色不準；用看照片定的顏色（降板白、挑高深藍灰），之後再換成取色
    mats["ceiling0"] = Mat(tuple(srgb_to_linear([0.86, 0.86, 0.84])))
    for k in range(1, len(L.ceilings)):
        mats[f"ceiling{k}"] = Mat(tuple(srgb_to_linear([0.16, 0.22, 0.26])))
    return mats


def build(seg_dir: Path, instances: Path, out: Path, progress=print) -> Path:
    from shapely.geometry import MultiPolygon

    spec = json.loads(instances.read_text())
    progress("讀掃描、量格局")
    scan = trimesh.load(seg_dir / "模型" / "scene.glb", force="mesh")
    L = measure(scan)
    from scan.game.layout import sample

    spts, snrm = sample(scan, 1_500_000)
    progress(f"地板 y={L.floor_y:.3f}、主方向 {L.yaw_deg:.1f}°、牆 {len(L.outline)} 段、天花板 {[round(h, 2) for _, h in L.ceilings]} m")
    frames = world_frames(seg_dir)
    out.mkdir(parents=True, exist_ok=True)
    mats = make_materials(L, spec, frames, out / "textures", spts, snrm, progress)

    spec = fit_items(L, spec, spts, progress)
    (out.parent / "instances.fit.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1))

    P = Parts()
    top = max(h for _, h in L.ceilings) if L.ceilings else 2.6
    P.add("floor", slab(L.outline, L.floor_y - 0.05, L.floor_y))
    for w in walls(L.outline, L.floor_y, L.floor_y + top + 0.05):
        P.add("wall", w)
    for k, (poly, h) in enumerate(L.ceilings):
        for g in (poly.geoms if isinstance(poly, MultiPolygon) else [poly]):
            ring = np.array(g.exterior.coords)[:-1]
            if len(ring) < 3:
                continue
            P.add(f"ceiling{k}", slab(ring, L.floor_y + h, L.floor_y + top + 0.05))  # 低的那層是一圈實心降板
    for it, parts in build_furniture(L, spec):
        for mat, m in parts:
            P.add(mat, m)
    sc = P.scene(mats)
    sc.export(out / "scene.glb")
    col = P.collision()
    col.export(out / "collision.glb")
    lo, hi = col.bounds
    # 燈：每 2.5 m 一盞，離天花板 0.5 m
    uv = to_room(L.outline, L.yaw_deg)
    lights = [to_world(np.array([u, v]), L.yaw_deg) for u in np.arange(uv[:, 0].min() + 1.2, uv[:, 0].max(), 2.5) for v in np.arange(uv[:, 1].min() + 1.2, uv[:, 1].max(), 2.5)]
    center = to_world(uv.mean(0), L.yaw_deg)
    info = {
        "version": 1, "name": spec.get("name", out.parent.name), "up": "+Y", "unit": "m",
        "render": "scene.glb", "collision": "collision.glb", "shading": "lit",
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
    a.add_argument("segment", type=Path, help="段資料夾（要有正式模型與 map.db）")
    a.add_argument("--instances", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.set_defaults(run=lambda args: build(args.segment, args.instances, args.out, progress=lambda m: print(m, flush=True)) and 0)
