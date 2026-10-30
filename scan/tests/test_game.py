import json
import math
import numpy as np
import pytest
import trimesh

from scan.game import furniture as F
from scan.game.fit import fit_item
from scan.game.layout import regularize, to_room, to_world
from scan.game.materials import tileable
from scan.game.mesh import Mat, Parts, box, slab, walls


def test_room_world_roundtrip():
    xz = np.array([[1.0, 2.0], [-3.0, 0.5]])
    assert to_world(to_room(xz, 37.0), 37.0) == pytest.approx(xz)


def test_regularize_snaps_near_axis_edges_and_keeps_jogs():
    # 歪歪的長方形，右邊有一個 30 cm 的凹
    poly = np.array([[0, 0], [4, 0.05], [4.02, 1.5], [3.7, 1.52], [3.71, 3], [0.03, 3.02]], float)
    out = regularize(poly)
    d = np.diff(np.vstack([out, out[:1]]), axis=0)
    assert np.all(np.isclose(d, 0, atol=1e-9).any(1))  # 每條邊都是水平或垂直
    assert sorted({round(x, 1) for x in out[:, 0]}) == [0.0, 3.7, 4.0]  # 凹進去那段保留


def test_walls_grow_outward_for_both_orientations():
    from shapely.geometry import Point, Polygon

    sq = np.array([[0, 0], [4, 0], [4, 3], [0, 3]], float)
    for poly in (sq, sq[::-1]):
        room = Polygon(poly)
        for w in walls(poly, 0, 2.5, thick=0.1):
            assert not room.contains(Point(w.centroid[0], w.centroid[2]))


def test_slab_maps_xz_polygon_to_y_range():
    m = slab(np.array([[0, 0], [2, 0], [2, 1], [0, 1]], float), -0.05, 0)
    assert np.allclose(m.bounds, [[0, -0.05, 0], [2, 0, 1]])


@pytest.mark.parametrize("item,top", [(F.DiningTable(height=0.74), 0.74), (F.ShellChair(back_h=0.88), 0.9), (F.Carrel(height=1.05, divider_h=0.3), 1.35),
                                      (F.BarStool(seat_h=0.72), 0.99), (F.Banquette(back_h=0.95), 0.95)])
def test_furniture_stands_on_floor_with_expected_height(item, top):
    m = trimesh.util.concatenate([p for _, p in item.parts()])
    assert m.bounds[0][1] == pytest.approx(0, abs=0.03)
    assert m.bounds[1][1] == pytest.approx(top, abs=0.06)


def test_place_rotates_local_x_to_requested_yaw():
    (_, m), = F.place([("wood", box([1, 0, 0], [0.1, 0.1, 0.1]))], 5, 6, -np.pi / 2, 0)
    assert m.centroid == pytest.approx([5, 0, 7], abs=1e-6)  # 本地 +x 轉 −90°（yaw）後朝 +z


def test_fit_item_recovers_offset_and_turn():
    scan_mesh = trimesh.util.concatenate([p for _, p in F.place(F.DiningTable().parts(), 0, 0, 0.0, 0)])
    scan = trimesh.sample.sample_surface_even(scan_mesh, 30000, seed=1)[0]
    guess = trimesh.util.concatenate([p for _, p in F.place(F.DiningTable().parts(), 0.12, -0.08, np.radians(8), 0)])
    dx, dz, ang, before, after = fit_item(guess, scan, 0.0)
    assert after < before and after < 0.01
    assert abs(np.degrees(ang)) == pytest.approx(8, abs=3)  # 轉回來約 8°（點對點對齊在平面上收斂慢；方向依 (x, z) 平面的慣例）
    assert np.hypot(dx, dz) > 0.08


def test_tileable_wraps_seamlessly():
    rng = np.random.default_rng(0)
    img = (rng.random((64, 64, 3)) * 255).astype(np.uint8)
    t = tileable(img).astype(float)
    inner = np.abs(np.diff(t, axis=1)).mean()
    seam = np.abs(t[:, 0] - t[:, -1]).mean()
    assert seam < inner * 1.5  # 左右接起來的落差跟圖裡相鄰像素差不多


def test_parts_export_glb(tmp_path):
    P = Parts()
    P.add("wood", box([0, 0.5, 0], [1, 1, 1]))
    P.add("lamp", box([2, 0.5, 0], [0.2, 0.2, 0.2]))
    sc = P.scene({"wood": Mat((0.7, 0.5, 0.3)), "lamp": Mat(emissive=(1, 1, 1))})
    sc.export(tmp_path / "s.glb")
    back = trimesh.load(tmp_path / "s.glb")
    assert len(back.geometry) == 2



def test_wallboard_snaps_to_nearest_wall_facing_inside():
    from scan.game.layout import Layout
    from scan.game.room import snap_to_wall

    L = Layout(floor_y=0.0, yaw_deg=0.0, outline=np.array([[0, 0], [4, 0], [4, 3], [0, 3]], float), ceilings=[])
    x, z, yaw = snap_to_wall(L, 2.0, 0.3)  # 靠近 z = 0 那面
    assert (x, z) == pytest.approx((2.0, 0.0))
    (_, m), *_ = F.place(F.WallBoard().parts(), x, z, yaw, 0.0)
    assert m.bounds[0][2] == pytest.approx(0.0, abs=1e-6) and m.bounds[1][2] > 0  # 背面貼牆、往房間裡長


def test_wall_zone_picks_material_by_room_region():
    from scan.game.layout import Layout
    from scan.game.room import wall_zone

    L = Layout(floor_y=0.0, yaw_deg=0.0, outline=np.zeros((0, 2)), ceilings=[])
    spec = {"wall_zones": [{"name": "wall_study", "v_min": 0.6}]}
    assert wall_zone(L, spec, [0.0, 2.0]) == "wall_study"
    assert wall_zone(L, spec, [0.0, -1.0]) == "wall"
    assert wall_zone(L, {}, [0.0, 2.0]) == "wall"


def test_merge_modules_moves_items_like_the_segment_transform(tmp_path, monkeypatch):
    import json

    import scan.share
    from scan.game.layout import Layout
    from scan.game.room import item_world, merge_modules

    phi = np.radians(30)
    M = trimesh.transformations.rotation_matrix(phi, [0, 1, 0])
    M[:3, 3] = [2.0, 0.1, -1.0]
    monkeypatch.setattr(scan.share, "segment_to_scene", lambda *a: {"段A": M})
    mod = {"frame": {"yaw_deg": 20.0}, "region": [[-3, -3], [3, -3], [3, 3], [-3, 3]], "types": {"t": {"kind": "DiningTable", "label": "木紋方桌"}},
           "items": [{"type": "t", "u": 1.0, "v": 0.5, "rot": 15.0, "id": "a"}], "colors": {"wall": {"srgb": [0.5, 0.5, 0.5]}}, "floor_patch": [0.0, 0.0]}
    (tmp_path / "m.json").write_text(json.dumps(mod))
    Ls = Layout(floor_y=0.0, yaw_deg=-10.0, outline=np.zeros((0, 2)))
    spec = merge_modules(tmp_path, {"modules": [{"name": "A", "segment": "段A", "spec": "m.json"}]}, Ls, tmp_path)
    (it,) = spec["items"]
    assert it["type"] == "A/t" and it["id"] == "A-a" and "label" not in spec["types"]["A/t"]
    x0, z0, yaw0 = item_world(Layout(0.0, 20.0, np.zeros((0, 2))), mod["items"][0])
    x1, z1, yaw1 = item_world(Ls, it)
    q = M @ [x0, 0, z0, 1]
    assert (x1, z1) == pytest.approx((q[0], q[2]), abs=1e-3)
    assert np.cos(yaw1 - (yaw0 + phi)) == pytest.approx(1.0, abs=1e-6)  # 朝向也跟著轉
    assert [z["name"] for z in spec["wall_zones"]] == ["A/wall"] and spec["wall_zones"][0]["srgb"] == [0.5, 0.5, 0.5]
    assert spec["floor_zones"][0]["name"] == "A/floor" and len(spec["floor_zones"][0]["patch"]) == 2

    mod["colors"]["floor"] = {"srgb": [0.7, 0.6, 0.5]}  # 地板色＋取樣點：照片紋理校成這個顏色
    (tmp_path / "m.json").write_text(json.dumps(mod))
    spec = merge_modules(tmp_path, {"modules": [{"name": "A", "segment": "段A", "spec": "m.json"}]}, Ls, tmp_path)
    assert spec["floor_zones"][0]["srgb"] == [0.7, 0.6, 0.5] and len(spec["floor_zones"][0]["patch"]) == 2 and "floor" not in spec["colors"]

    del mod["floor_patch"]  # 只有顏色：純色
    (tmp_path / "m.json").write_text(json.dumps(mod))
    spec = merge_modules(tmp_path, {"modules": [{"name": "A", "segment": "段A", "spec": "m.json"}]}, Ls, tmp_path)
    assert spec["floor_zones"][0]["srgb"] == [0.7, 0.6, 0.5] and "patch" not in spec["floor_zones"][0]


def test_merge_modules_exclude_hands_an_area_to_another_module(tmp_path, monkeypatch):
    import json

    import scan.share
    from scan.game.layout import Layout
    from scan.game.room import merge_modules

    monkeypatch.setattr(scan.share, "segment_to_scene", lambda *a: {"段A": np.eye(4)})
    mod = {"frame": {"yaw_deg": 0.0}, "region": [[0, 0], [10, 0], [10, 4], [0, 4]], "walls": [[0, 0], [10, 0], [10, 4], [0, 4]], "types": {"t": {"kind": "DiningTable"}},
           "items": [{"type": "t", "u": 2.0, "v": 2.0, "rot": 0, "id": "keep"}, {"type": "t", "u": 8.0, "v": 2.0, "rot": 0, "id": "gone"}],
           "doors": [{"u": 9.0, "v": 0.0, "rot": 0, "width": 0.8}], "colors": {}}
    (tmp_path / "m.json").write_text(json.dumps(mod))
    L = Layout(floor_y=0.0, yaw_deg=0.0, outline=np.zeros((0, 2)))
    spec = merge_modules(tmp_path, {"modules": [{"name": "A", "segment": "段A", "spec": "m.json", "exclude": [[6, -1], [11, -1], [11, 5], [6, 5]]}]}, L, tmp_path)
    assert [it["id"] for it in spec["items"]] == ["A-keep"] and not spec.get("doors")
    (o,) = spec["wall_outlines"]
    assert max(u for u, _ in o["poly"]) == pytest.approx(6.0) and max(u for u, _ in o["region"]) == pytest.approx(6.0)
    spec = merge_modules(tmp_path, {"modules": [{"name": "A", "segment": "段A", "spec": "m.json", "remove_ids": ["keep"]}]}, L, tmp_path)
    assert [it["id"] for it in spec["items"]] == ["A-gone"]

def test_tidy_squares_rotations_and_lines_up_rows():
    from scan.game.room import tidy

    spec = {"types": {"chair": {"kind": "ShellChair"}, "lamp": {"kind": "Pendant"}},
            "items": [{"type": "chair", "u": 1.0, "v": 0.0, "rot": 87.0}, {"type": "chair", "u": 1.08, "v": 0.6, "rot": 93.5},
                      {"type": "chair", "u": 3.0, "v": 0.05, "rot": 45.0, "free_rot": True}, {"type": "lamp", "u": 0.0, "v": 0.0, "rot": 7.0},
                      {"type": "chair", "u": 5.0, "v": 2.0, "rot": 33.0, "axis": 30.0}]}
    out = tidy(spec)["items"]
    assert out[0]["rot"] == 90 and out[1]["rot"] == 90
    assert out[0]["u"] == out[1]["u"] == pytest.approx(1.04)  # 同一排
    assert out[2]["rot"] == 45.0 and out[3]["rot"] == 7.0  # free_rot、吊燈不動
    assert out[4]["rot"] == 30.0  # 依自己模組的方向拉直


def test_door_opens_floor_and_hangs_open_leaf():
    from shapely.geometry import Point, Polygon

    from scan.game.layout import Layout
    from scan.game.room import door_parts, door_rects

    L = Layout(floor_y=0.0, yaw_deg=0.0, outline=np.array([[0, 0], [4, 0], [4, 3], [0, 3]], float))
    spec = {"doors": [{"u": 2.0, "v": 0.0, "rot": 0, "width": 0.9}]}  # 牆 z = 0 上，本地 +z 朝房間裡
    (rect,) = door_rects(L, spec)
    assert rect.contains(Point(2.0, -0.3)) and rect.contains(Point(2.0, 0.3))  # 穿過牆接到外面
    parts = door_parts(L, spec, 2.6)
    leaf = [m for mat, m in parts if mat == "door_wood"][0]
    ext = leaf.bounds[1] - leaf.bounds[0]
    assert ext[0] < 0.06 and ext[2] > 0.8  # 打開 90°：垂直於牆、倒進房間
    assert leaf.bounds[0][2] > -0.01
    lintel = [m for mat, m in parts if mat == "wall"][0]
    assert lintel.bounds[0][1] == pytest.approx(2.05) and lintel.bounds[1][1] == pytest.approx(2.6)


def test_load_spec_merges_part_files_and_removes_placeholders(tmp_path):
    import json

    from scan.game.room import load_spec

    (tmp_path / "parts").mkdir()
    (tmp_path / "i.json").write_text(json.dumps({"includes": ["parts/*.json"], "types": {"box": {"kind": "PhotoBox"}},
                                                 "items": [{"type": "box", "id": "laser"}, {"type": "box", "id": "keep"}], "colors": {"a": {"srgb": [1, 0, 0]}}}))
    (tmp_path / "parts" / "laser.json").write_text(json.dumps({"types": {"laser": {"kind": "Block"}}, "items": [{"type": "laser", "id": "laser_real"}],
                                                               "colors": {"a": {"srgb": [0, 1, 0]}, "b": {"srgb": [0, 0, 1]}}, "remove_ids": ["laser"]}))
    spec = load_spec(tmp_path / "i.json")
    assert [it["id"] for it in spec["items"]] == ["keep", "laser_real"]
    assert spec["colors"]["a"]["srgb"] == [1, 0, 0] and "b" in spec["colors"] and "laser" in spec["types"]
    # 檔名排前面的片段也能拿掉後面片段的物件
    (tmp_path / "parts" / "a_fix.json").write_text(json.dumps({"remove_ids": ["laser_real"]}))
    assert [it["id"] for it in load_spec(tmp_path / "i.json")["items"]] == ["keep"]


def test_ceiling_zones_override_measured_heights():
    from shapely.geometry import box as sbox

    from scan.game.layout import Layout
    from scan.game.room import ceiling_pieces

    L = Layout(floor_y=0.0, yaw_deg=0.0, outline=np.array([[0, 0], [6, 0], [6, 4], [0, 4]], float), ceilings=[(sbox(0, 0, 6, 4), 2.36)])
    out = ceiling_pieces(L, {"ceiling_zones": [{"name": "high", "u_min": 1, "u_max": 5, "v_min": 1, "v_max": 3, "h": 3.03}]})
    names = {n: (g.area, h) for n, g, h in out}
    assert names["high"] == (pytest.approx(8.0), 3.03)
    assert names["ceiling0"] == (pytest.approx(24.0 - 8.0), 2.36)  # 降板只剩外圈


def test_floor_and_ceiling_are_sealed_for_game_engines():
    from shapely.geometry import Polygon
    from shapely.geometry import box as sbox

    from scan.game.layout import Layout
    from scan.game.room import ceiling_pieces, floor_pieces

    hole = [[2, 1], [3, 1], [3, 2], [2, 2]]  # 柱子：四周有牆，底下也要鋪地板、蓋天花板
    L = Layout(floor_y=0.0, yaw_deg=0.0, outline=np.array([[0, 0], [6, 0], [6, 4], [0, 4]], float),
               ceilings=[(sbox(0, 0, 3, 4), 2.4), (sbox(3, 0, 5, 4), 2.9)])
    L.footprint = Polygon([[0, 0], [6, 0], [6, 4], [0, 4]], [hole])
    assert sum(g.area for _, g in floor_pieces(L, {})) == pytest.approx(24.0)
    out = ceiling_pieces(L, {})
    assert sum(g.area for _, g, _ in out) == pytest.approx(24.0)
    assert [(n, h) for n, g, h in out if g.bounds[0] >= 5 - 1e-6] == [("ceiling1", 2.9)]  # 沒量到的補最高那層


def test_recolor_keeps_texture_and_matches_color():
    from scan.game.room import recolor

    rng = np.random.default_rng(0)
    img = np.clip(rng.normal([150, 140, 130], 10, (64, 64, 3)), 0, 255).astype(np.uint8)  # BGR，偏藍灰
    out = recolor(img, [0.76, 0.72, 0.66])
    assert np.allclose(out.reshape(-1, 3).mean(0)[::-1] / 255, [0.76, 0.72, 0.66], atol=0.01)
    assert out[..., 1].std() > 5  # 紋理還在


def test_finish_glb_double_sided_and_lights(tmp_path):
    import json
    import struct

    from scan.game.mesh import Mat, Parts, box, finish_glb

    P = Parts()
    P.add("a", box([0, 0, 0], [1, 1, 1]))
    P.scene({"a": Mat()}).export(tmp_path / "s.glb")
    finish_glb(tmp_path / "s.glb", [[1, 2.5, 3], [4, 2.5, 6]])
    b = (tmp_path / "s.glb").read_bytes()
    assert struct.unpack_from("<I", b, 8)[0] == len(b)
    doc = json.loads(b[20:20 + struct.unpack_from("<I", b, 12)[0]])
    assert all(m["doubleSided"] for m in doc["materials"])
    lights = [n for n in doc["nodes"] if "extensions" in n]
    assert [n["translation"] for n in lights] == [[1, 2.5, 3], [4, 2.5, 6]]
    assert len(trimesh.load(tmp_path / "s.glb").geometry) == 1  # 讀得回來


def test_class_can_opt_out_of_fitting():
    from scan.game.room import KINDS, not_fitted

    class Hanging:
        no_fit = True

        def parts(self):
            return []

    KINDS["_TestHanging"] = Hanging
    try:
        spec = {"types": {"lamp": {"kind": "_TestHanging"}, "chair": {"kind": "ShellChair"}, "p": {"kind": "Pendant"}}}
        assert not_fitted(spec, {"type": "lamp"})
        assert not_fitted(spec, {"type": "p"})
        assert not not_fitted(spec, {"type": "chair"})
    finally:
        del KINDS["_TestHanging"]


def test_walls_override_layout_inside_module_region():
    from shapely.geometry import Polygon

    from scan.game.layout import Layout
    from scan.game.room import apply_walls

    L = Layout(floor_y=0.0, yaw_deg=0.0, outline=np.array([[0, 0], [10, 0], [10, 4], [0, 4]], float), ceilings=[])
    L.footprint = Polygon(L.outline).difference(Polygon([(2, 1), (3, 1), (3, 2), (2, 2)]))  # 量出來的假牆（區域裡的洞）
    spec = {"wall_outlines": [{"region": [[0, 0], [5, 0], [5, 4], [0, 4]], "poly": [[0, 0], [5, 0], [5, 3.5], [0, 3.5]]}]}
    apply_walls(L, spec)
    assert L.footprint.is_valid and len(L.footprint.interiors) == 0
    assert L.footprint.area == pytest.approx(5 * 3.5 + 5 * 4)

    L2 = Layout(floor_y=0.0, yaw_deg=0.0, outline=np.array([[0, 0], [10, 0], [10, 4], [0, 4]], float), ceilings=[])
    apply_walls(L2, {"walls": [[0, 0], [2, 0], [2, 2], [0, 2]]})
    assert L2.footprint.area == pytest.approx(4)


def test_kind_label_is_first_phrase_of_docstring():
    from scan.game.room import kind_label

    assert kind_label("DiningTable") and "：" not in kind_label("DiningTable")
    assert kind_label("NoSuchKind") == ""


def test_walls_from_part_file_with_holes(tmp_path):
    from scan.game.layout import Layout
    from scan.game.room import apply_walls, load_spec

    (tmp_path / "parts").mkdir()
    (tmp_path / "parts" / "walls.json").write_text(json.dumps({"walls": [[0, 0], [4, 0], [4, 4], [0, 4]], "wall_holes": [[[1, 1], [2, 1], [2, 2], [1, 2]]]}))
    (tmp_path / "i.json").write_text(json.dumps({"includes": ["parts/*.json"], "types": {}, "items": []}))
    spec = load_spec(tmp_path / "i.json")
    L = Layout(floor_y=0.0, yaw_deg=0.0, outline=np.array([[0, 0], [9, 0], [9, 9], [0, 9]], float), ceilings=[])
    apply_walls(L, spec)
    assert L.footprint.area == pytest.approx(15)


def test_fit_output_drops_includes_and_labels_types():
    from scan.game.room import fit_output

    spec = {"includes": ["parts/*.json"], "types": {"table": {"kind": "DiningTable"}}, "items": []}
    out = fit_output(spec)
    assert "includes" not in out and out["types"]["table"]["label"] == "木紋方桌"
    assert "label" not in spec["types"]["table"]  # 建置用的清單不動


def _box_room(tmp_path, w=8.0, d=6.0, fy=-1.4):
    """8×6 m 的空房間（地板＋四面牆）＋中間一張桌子，存成遊戲版資料夾（collision.glb、scene.json、instances.fit.json）。"""
    from scan.game.mesh import box

    parts = [box([w / 2, fy - 0.05, d / 2], [w, 0.1, d]), box([w / 2, fy + 1.4, -0.05], [w, 2.8, 0.1]), box([w / 2, fy + 1.4, d + 0.05], [w, 2.8, 0.1]),
             box([-0.05, fy + 1.4, d / 2], [0.1, 2.8, d]), box([w + 0.05, fy + 1.4, d / 2], [0.1, 2.8, d]), box([w / 2, fy + 0.4, d / 2], [1.6, 0.8, 0.8])]
    (tmp_path / "模型").mkdir()
    trimesh.util.concatenate(parts).export(tmp_path / "模型" / "collision.glb")
    (tmp_path / "模型" / "scene.json").write_text(json.dumps({"spawn": {"position": [1.0, fy + 1.5, 1.0], "yaw": 0}}))
    (tmp_path / "instances.fit.json").write_text(json.dumps({"frame": {"yaw_deg": 0.0, "floor_y": fy}, "items": [{"type": "t", "u": w / 2, "v": d / 2}]}))
    return tmp_path


def test_tour_plans_push_in_shots_inside_the_room(tmp_path):
    from scan.game import tour

    G = tour.grids(_box_room(tmp_path))
    shots, stats = tour.plan(G)
    assert stats["floor_m2"] == pytest.approx(48, abs=4)
    assert 3 <= len(shots) <= 5  # 48 m² → 每 10 m² 一顆，看夠了會提早停
    for s in shots:
        assert 3.0 <= s["seconds"] <= 5.0
        for x, z in (s["start"], s["end"]):
            assert 0.3 < x < 7.7 and 0.3 < z < 5.7  # 不貼牆、不出房間
        assert not (3.0 < s["end"][0] < 5.0 and 2.4 < s["end"][1] < 3.6)  # 不撞進桌子
    assert shots[0] == min(shots, key=lambda s: math.dist(s["start"], (1.0, 1.0)))  # 從離出生點最近的開始


def test_tour_camera_looks_along_yaw_and_slightly_down():
    from scan.game.tour import c2w, heading

    T = c2w(1, 2, 3, math.radians(90), math.radians(-7))
    fwd = T[:3, 2]  # OpenCV 相機看 +z
    assert fwd[[0, 2]] / np.linalg.norm(fwd[[0, 2]]) == pytest.approx(heading(math.radians(90)), abs=1e-9)
    assert fwd[1] == pytest.approx(math.sin(math.radians(-7)))
    assert T[:3, 1][1] < 0  # OpenCV 的 y 朝下


def test_load_spec_appends_zones_from_part_files(tmp_path):
    import json

    from scan.game.room import load_spec

    (tmp_path / "parts").mkdir()
    (tmp_path / "i.json").write_text(json.dumps({"includes": ["parts/*.json"], "types": {}, "items": [], "wall_zones": [{"name": "a"}]}))
    (tmp_path / "parts" / "walls.json").write_text(json.dumps({"wall_zones": [{"name": "b"}], "floor_zones": [{"name": "c"}]}))
    spec = load_spec(tmp_path / "i.json")
    assert [z["name"] for z in spec["wall_zones"]] == ["a", "b"] and [z["name"] for z in spec["floor_zones"]] == ["c"]


def test_window_sits_in_front_of_wall_with_sky_behind_frame():
    from scan.game.props.xf_win import XfWindow

    parts = XfWindow(width=1.7, y0=0.85, height=1.35).parts()
    lo = np.min([m.bounds[0] for _, m in parts], 0)
    hi = np.max([m.bounds[1] for _, m in parts], 0)
    assert lo[2] >= 0 and lo[0] == pytest.approx(-0.85) and hi[0] == pytest.approx(0.85)  # 不鑽進牆、寬度剛好是窗洞
    assert lo[1] == pytest.approx(0.85) and hi[1] == pytest.approx(2.2)
    sky = [m for n, m in parts if n.startswith("xfWin_sky")]
    frame = [m for n, m in parts if n == "xfWin_frame"]
    assert sky and max(m.bounds[1][2] for m in sky) < min(m.bounds[1][2] for m in frame)  # 天空在窗框後面


def test_widened_door_keeps_real_leaf_width_at_hinge():
    from scan.game.layout import Layout
    from scan.game.room import door_parts

    L = Layout(floor_y=0.0, yaw_deg=0.0, outline=np.array([[0, 0], [4, 0], [4, 3], [0, 3]], float))
    same = door_parts(L, {"doors": [{"u": 2.0, "v": 0.0, "rot": 0, "width": 0.9, "hinge": "right"}]}, 2.6)
    wide = door_parts(L, {"doors": [{"u": 1.8, "v": 0.0, "rot": 0, "width": 1.3, "hinge": "right", "leaf": 0.9}]}, 2.6)  # 門洞往鉸鏈另一頭加寬 0.4
    a, b = ([m for mat, m in p if mat == "door_wood"][0] for p in (same, wide))
    assert np.allclose(a.bounds, b.bounds)  # 門板大小、位置都不變


def test_tea_niche_decor_sits_on_niche_board():
    from scan.game.props import tea_room as T

    for c in (T.TeaRoomPhotoBoard, T.TeaRoomGiftBag, T.TeaRoomKidFrame, T.TeaRoomBouquet, T.TeaRoomPlaque):
        parts = c(y0=1.375).parts()
        lo = np.min([m.bounds[0] for n, m in parts if n != "teaRoom_ribbon"], 0)  # 花束緞帶垂到壁龕前緣外，另外算
        hi = np.max([m.bounds[1] for _, m in parts], 0)
        assert lo[1] == pytest.approx(1.375, abs=0.005), c.__name__  # 站在壁龕底板上，不浮、不陷
        assert hi[1] < 1.375 + 0.5 and hi[0] - lo[0] < 0.5 and lo[2] > -0.15, c.__name__  # 塞得進壁龕（寬 1.03、深 0.37、拱頂 2.05）
    wrap = T.TeaRoomBouquet().parts()[0][1]
    assert wrap.bounds[1][1] - wrap.bounds[0][1] == pytest.approx(0.30)  # 包裝紙直立（圓錐沒躺平）


DRAWING = {"version": 1, "scene": "S", "yaw_deg": 12.0, "room": [[0, 0], [6, 0], [6, 4], [0, 4]],
           "partitions": [{"id": "p1", "a": [3, 0], "b": [3, 2], "thickness": 0.2}],
           "doors": [{"id": "d1", "u": 3.0, "v": 1.0, "rot": 90, "width": 0.9, "height": 2.05, "hinge": "left", "style": "glass"}],
           "items": [{"id": f"i_{k}", "kind": k, "u": 1.0 + n * 0.5, "v": 2.0, "rot": 0} for n, k in enumerate(
               ["table", "desk", "round_table", "chair", "sofa", "sink", "cabinet", "bookshelf", "fridge", "printer", "glass_wall", "whiteboard", "plant"])],
           "colors": {"wall": [0.9, 0.9, 0.8]}}


def test_drawing_to_spec_fields_and_every_kind_builds_mesh():
    from shapely.geometry import Polygon

    from scan.game.drawing import to_spec
    from scan.game.layout import Layout
    from scan.game.props.draw_kit import KIND_DEFAULTS
    from scan.game.room import build_furniture

    assert set(KIND_DEFAULTS) == {it["kind"] for it in DRAWING["items"]}
    s = to_spec(DRAWING)
    assert s["frame"]["yaw_deg"] == 12.0 and s["region"] == s["walls"] == DRAWING["room"]
    (hole,) = s["wall_holes"]
    assert Polygon(hole).area == pytest.approx(2 * 0.2) and s["doors"][0]["style"] == "glass"
    assert sum(it["from"].startswith("畫佈局：每張") is False for it in s["items"]) == 13 and all(it["fixed"] and it["id"] for it in s["items"])  # 其餘是桌上小東西
    assert s["colors"]["wall"] == {"srgb": [0.9, 0.9, 0.8], "from": "畫佈局"} and "floor" not in s["colors"]
    L = Layout(floor_y=0.0, yaw_deg=12.0, outline=np.array([[0, 0], [6, 0], [6, 4], [0, 4]], float))
    built = build_furniture(L, s)
    assert len(built) == len(s["items"])
    for it, parts in built:
        assert parts and all(len(m.faces) > 0 for _, m in parts), it["id"]
    sized = to_spec({**DRAWING, "items": [{"id": "r", "kind": "round_table", "u": 0, "v": 0, "width": 2.0, "height": 0.8}]})
    assert sized["types"]["r"]["radius"] == 1.0 and sized["types"]["r"]["height"] == 0.8


def test_merge_modules_drawing_module_has_no_segment(tmp_path, monkeypatch):
    import scan.share
    from scan.game.layout import Layout
    from scan.game.room import merge_modules

    monkeypatch.setattr(scan.share, "segment_to_scene", lambda *a: {})
    (tmp_path / "d.json").write_text(json.dumps(DRAWING))
    L = Layout(floor_y=0.0, yaw_deg=12.0, outline=np.zeros((0, 2)))
    spec = merge_modules(tmp_path, {"modules": [{"name": "T", "drawing": "d.json"}]}, L, tmp_path)
    it = next(i for i in spec["items"] if i["id"] == "T-i_table")
    assert (it["u"], it["v"], it["rot"]) == pytest.approx((1.0, 2.0, 0.0), abs=1e-3) and it["type"] == "T/i_table"
    (d,) = spec["doors"]
    assert (d["u"], d["v"], d["rot"]) == pytest.approx((3.0, 1.0, 90.0), abs=1e-3)
    (o,) = spec["wall_outlines"]
    assert len(o["holes"]) == 1 and spec["wall_zones"][0]["srgb"] == [0.9, 0.9, 0.8]


def test_glass_door_uses_glass_pane_and_black_frame():
    from scan.game.layout import Layout
    from scan.game.room import door_parts

    L = Layout(floor_y=0.0, yaw_deg=0.0, outline=np.array([[0, 0], [4, 0], [4, 3], [0, 3]], float))
    door = {"u": 2.0, "v": 0.0, "rot": 0, "width": 0.9}
    wood = door_parts(L, {"doors": [door]}, 2.6)
    glass = door_parts(L, {"doors": [dict(door, style="glass")]}, 2.6)
    assert not any(mat == "glass" for mat, _ in wood) and any(mat == "door_wood" for mat, _ in wood)
    assert not any(mat == "door_wood" for mat, _ in glass)
    (pane,) = [m for mat, m in glass if mat == "glass"]
    assert sum(mat == "black_metal" for mat, _ in glass) >= 5  # 四邊框＋門把
    assert pane.bounds[0][2] > -0.01 and pane.bounds[1][2] - pane.bounds[0][2] > 0.6  # 一樣倒進房間


def test_attach_transform_keeps_room_offset():
    from scan.game.layout import to_room, to_world
    from scan.game.room import attach_transform

    T = attach_transform(1.625, 56.125, 29.41, 2.37, -0.16)
    x, z = to_world(np.array([-7.49, 3.85]), 1.625)
    p = T @ [x, 1.0, z, 1.0]
    assert np.allclose(to_room(p[[0, 2]][None], 56.125)[0], [21.92, 6.22], atol=1e-6)
    assert p[1] == pytest.approx(0.84)
    assert np.allclose(T[:3, :3].T @ T[:3, :3], np.eye(3), atol=1e-9)  # 只轉不縮放


def test_every_chair_gets_a_computer_on_its_table():
    from scan.game.drawing import to_spec

    d = {"room": [[0, 0], [6, 0], [6, 6], [0, 6]], "yaw_deg": 0.0, "items": [
        {"id": "t", "kind": "table", "u": 3.0, "v": 3.0, "rot": 0, "width": 3.0, "depth": 0.7},
        {"id": "c1", "kind": "chair", "u": 2.0, "v": 3.8, "rot": 180},
        {"id": "c2", "kind": "chair", "u": 4.0, "v": 2.2, "rot": 0},
        {"id": "far", "kind": "chair", "u": 0.5, "v": 0.5, "rot": 0}]}
    s = to_spec(d)
    pcs = [i for i in s["items"] if s["types"][i["type"]]["kind"] == "DrawComputer"]
    assert len(pcs) == 2  # 離桌子太遠的椅子不配
    p1 = min(pcs, key=lambda i: i["u"])
    assert p1["u"] == pytest.approx(2.0) and p1["v"] == pytest.approx(3.084) and p1["rot"] == 0  # 在椅子那一側、螢幕朝 +v
    p2 = max(pcs, key=lambda i: i["u"])
    assert p2["v"] == pytest.approx(2.916) and p2["rot"] == 180
    assert all(s["types"][i["type"]]["y0"] == 0.74 for i in pcs)


def test_no_wall_only_skips_segments_fully_inside():
    from scan.game.layout import Layout
    from scan.game.room import no_wall

    L = Layout(floor_y=0.0, yaw_deg=0.0, outline=np.zeros((3, 2)))
    spec = {"no_walls": [[0, 0, 2, 1]]}
    assert no_wall(L, spec, np.array([0.5, 0.5]), np.array([1.5, 0.5]))
    assert not no_wall(L, spec, np.array([0.5, 0.5]), np.array([2.5, 0.5]))
    assert not no_wall(L, {}, np.array([0.5, 0.5]), np.array([1.5, 0.5]))


def test_place_matrix_moves_points_onto_target():
    from scan.game.layout import to_room, to_world
    from scan.game.room import place_matrix

    yaw = 56.125
    a, b, c, d = [0.0, 1.0], [20.0, 0.0], [-1.0, 3.0], [-1.0 + math.hypot(20, 1), 3.0]
    M = place_matrix({"from": [a, b], "to": [c, d]}, yaw)
    for p, q in ((a, c), (b, d)):
        x, z = to_world(np.array(p), yaw)
        r = M @ [x, 0.0, z, 1.0]
        assert to_room(np.array([r[0], r[2]]), yaw) == pytest.approx(q, abs=1e-3)


def test_draw_planks_tiles_and_keeps_color():
    from scan.game.materials import draw_planks

    img = draw_planks((0.6, 0.5, 0.4), px=512)
    assert np.allclose(img.reshape(-1, 3).mean(0) / 255, (0.4, 0.5, 0.6), atol=0.03)  # BGR
    assert img.std() > 3  # 不是純色


def test_box_uv_follows_room_yaw():
    from scan.game.mesh import box_uv

    floor = trimesh.Trimesh(vertices=[[0, 0, 0], [1, 0, 0], [0, 0, 1]], faces=[[0, 2, 1]], process=False)
    assert not np.allclose(box_uv(floor, 1.0, 30.0), box_uv(floor, 1.0))


def test_office_chair_has_casters_and_fits_footprint():
    from scan.game.props.draw_kit import DrawOfficeChair

    parts = DrawOfficeChair().parts()
    lo, hi = np.min([m.bounds[0] for _, m in parts], 0), np.max([m.bounds[1] for _, m in parts], 0)
    assert lo[1] == pytest.approx(0.0, abs=1e-6) and hi[1] <= 1.02  # 腳輪著地、椅背不超過 back_h 太多
    assert max(abs(lo[0]), hi[0], abs(lo[2]), hi[2]) <= 0.33  # 腳架、扶手、椅背都在 0.62 見方裡
    assert sum(1 for n, _ in parts if n == "dk_chair") >= 12  # 五星腳＋五個輪子＋氣壓桿…


def test_computer_riser_lifts_monitor_and_keeps_keyboard_on_desk():
    from scan.game.props.draw_kit import DrawComputer

    flat = {id(m): n for n, m in DrawComputer().parts()}
    top = lambda parts, mat: max(m.bounds[1][1] for n, m in parts if n == mat)
    base, up = DrawComputer().parts(), DrawComputer(riser=0.1).parts()
    assert top(up, "dk_screen") == pytest.approx(top(base, "dk_screen") + 0.1)
    kb = [m for n, m in up if n == "dk_gray" and m.bounds[1][1] < 0.8 and m.bounds[1][2] > 0.1]  # 鍵盤（前側）還在桌面上
    assert kb and min(m.bounds[0][1] for m in kb) == pytest.approx(0.74)
    assert len(up) == len(base) + 3 and flat


def test_drawing_window_cuts_wall_segment_and_fills_sill_and_lintel():
    from scan.game.drawing import insert_vertices, to_spec
    from scan.game.props.draw_kit import DrawWindow

    d = {"room": [[0, 0], [6, 0], [6, 4], [0, 4]], "yaw_deg": 0.0, "items": [],
         "windows": [{"id": "w", "a": [6, 1.0], "b": [6, 2.6], "sill": 0.9, "top": 2.0}]}
    s = to_spec(d)
    assert [6.0, 1.0] in s["walls"] and [6.0, 2.6] in s["walls"] and s["region"] == d["room"]  # 牆線多兩個頂點、形狀不變
    assert s["walls"].index([6.0, 1.0]) + 1 == s["walls"].index([6.0, 2.6])
    (box_,) = s["no_walls"]
    assert box_[0] < 6 < box_[2] and box_[1] < 1.0 and box_[3] > 2.6 and box_[1] > 0 and box_[3] < 4  # 只框住窗洞那一段
    (w,) = [i for i in s["items"] if i["id"] == "w"]
    assert (w["u"], w["v"], w["rot"]) == pytest.approx((6.0, 1.8, 90.0)) and s["types"]["w"]["width"] == pytest.approx(1.6)  # +z 朝房間裡（-u）
    assert "alpha" in s["colors"]["dk_glass"] and "dk_wall" in s["colors"]
    assert insert_vertices([[0, 0], [2, 0], [2, 2]], [np.array([1.0, 0.0]), np.array([2.0, 0.0])]) == [[0, 0], [1.0, 0.0], [2, 0], [2, 2]]  # 已是頂點不重複插
    parts = DrawWindow(width=1.6, sill=0.9, top=2.0).parts()
    walls = [m for n, m in parts if n == "dk_wall"]
    assert min(m.bounds[0][1] for m in walls) == 0 and max(m.bounds[0][1] for m in walls) == pytest.approx(2.0)  # 窗台下實心、窗楣從窗頂起
    assert all(m.bounds[1][2] <= 1e-9 for m in walls)  # 牆厚往 -z（牆外）吃，不凸進房間


def test_drawing_chairs_use_office_chair_and_every_third_seat_has_no_riser():
    from scan.game.drawing import to_spec

    d = {"room": [[0, 0], [6, 0], [6, 6], [0, 6]], "yaw_deg": 0.0, "items": [
        {"id": "t", "kind": "table", "u": 3.0, "v": 3.0, "rot": 0, "width": 4.0}] + [
        {"id": f"c{k}", "kind": "chair", "u": 1.5 + k * 0.9, "v": 3.9, "rot": 180, "width": 0.62, "depth": 0.62, "height": 1.0} for k in range(4)]}
    s = to_spec(d)
    assert s["types"]["c0"]["kind"] == "DrawOfficeChair" and s["types"]["c0"]["back_h"] == 1.0
    risers = [s["types"][i["type"]]["riser"] for i in s["items"] if s["types"][i["type"]]["kind"] == "DrawComputer"]
    assert len(risers) == 4 and 0.0 in risers and any(r > 0 for r in risers)  # 有些有、有些沒有
