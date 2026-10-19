import io
import json
import struct
import subprocess
from pathlib import Path

import numpy as np
import pytest
import trimesh
from PIL import Image
from scipy.spatial.transform import Rotation

from scan.build import build, pack_glb
from scan.cli import main
from scan.meshio import load_poses


def _grid(nx, ny, sx, sy):
    xs, ys = np.linspace(0, sx, nx + 1), np.linspace(0, sy, ny + 1)
    X, Y = np.meshgrid(xs, ys)
    v = np.stack([X.ravel(), Y.ravel(), np.zeros(X.size)], 1)
    f = []
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            f += [[a, a + 1, a + nx + 2], [a, a + nx + 2, a + nx + 1]]
    uv = np.stack([X.ravel() / sx, Y.ravel() / sy], 1)
    return v, np.array(f), uv


def make_export(tmp_path, tilt_deg=0.0):
    """RTAB-Map 座標（z 上）：12×6 m 地板、y=6 的 2.5 m 高牆、一片 5 cm 的漂浮碎片、一個相機位姿。"""
    fv, ff, fuv = _grid(24, 12, 12.0, 6.0)
    wv, wf, wuv = _grid(24, 5, 12.0, 2.5)
    wv = np.stack([wv[:, 0], np.full(len(wv), 6.0), wv[:, 1]], 1)
    sv = np.array([[5.0, 3.0, 1.5], [5.05, 3.0, 1.5], [5.0, 3.05, 1.5]])
    v = np.vstack([fv, wv, sv])
    f = np.vstack([ff, wf + len(fv), np.array([[0, 1, 2]]) + len(fv) + len(wv)])
    uv = np.vstack([fuv, wuv, np.zeros((3, 2))])
    if tilt_deg:
        a = np.radians(tilt_deg)
        rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
        v = v @ rx.T
    mesh = trimesh.Trimesh(
        v, f, visual=trimesh.visual.TextureVisuals(uv=uv, image=Image.new("RGB", (8, 8), (180, 120, 60))), process=False
    )
    folder = tmp_path / "export"
    folder.mkdir()
    mesh.export(folder / "mesh.obj")
    (folder / "poses.txt").write_text("# timestamp x y z qx qy qz qw\n0.0 1.0 2.0 1.3 0 0 0 1\n")
    return folder


def glb_json(path):
    data = path.read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20 : 20 + n])


def glb_image_bytes(path, index=0):
    """GLB 裡第 index 張貼圖的原始位元組（JSON 區塊之後是 BIN 區塊：4 B 長度＋4 B 型別＋資料）。"""
    data = path.read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20 : 20 + n])
    view = gltf["bufferViews"][gltf["images"][index]["bufferView"]]
    start = 20 + n + 8 + view.get("byteOffset", 0)
    return data[start : start + view["byteLength"]]


def test_build_outputs(tmp_path):
    out = tmp_path / "build" / "room"
    info = build(make_export(tmp_path), out, "room", tile_m=10.0, collision_faces=100, progress=lambda *_: None)
    assert info["stats"]["removedFaces"] == 1
    assert info["stats"]["renderFaces"] == 24 * 12 * 2 + 24 * 5 * 2
    assert [t["name"] for t in info["tiles"]] == ["tile_0_-1", "tile_1_-1"]
    assert info["spawn"]["position"] == pytest.approx([1.0, 1.3, -2.0])
    assert info["spawn"]["yaw"] == pytest.approx(-np.pi / 2)
    assert info["up"] == "+Y" and info["version"] == 1
    assert json.loads((out / "scene.json").read_text()) == info
    scene = trimesh.load(out / "scene.glb", process=False)
    assert sum(len(g.faces) for g in scene.geometry.values()) == info["stats"]["renderFaces"]
    assert len(glb_json(out / "scene.glb")["images"]) == 1
    collision = trimesh.load(out / "collision.glb", force="mesh", process=False)
    assert len(collision.faces) <= 110
    assert info["stats"]["collisionFaces"] == len(collision.faces)


def test_build_levels_tilted_floor(tmp_path):
    out = tmp_path / "build" / "tilted"
    info = build(make_export(tmp_path, tilt_deg=3.0), out, "tilted", progress=lambda *_: None)
    assert info["stats"]["levelDeg"] == pytest.approx(3.0, abs=0.05)
    mesh = trimesh.load(out / "collision.glb", force="mesh", process=False)
    n = mesh.face_normals
    floor = n[np.abs(n[:, 1]) > 0.9]
    assert np.degrees(np.arccos(np.clip(np.abs(floor[:, 1]).min(), -1, 1))) < 0.1


def test_build_levels_with_given_up_beyond_floor_limit(tmp_path):
    # 地板歪 35°（超過找地板的 25° 上限），給 IMU 的上方向量就能校正
    out = tmp_path / "build" / "imu"
    a = np.radians(35)
    up = np.array([0, -np.sin(a), np.cos(a)])  # make_export 繞 x 轉 35° 後，原本的 z 軸
    notes = []
    info = build(make_export(tmp_path, tilt_deg=35.0), out, "imu", progress=notes.append, up=up)
    assert info["stats"]["levelDeg"] == pytest.approx(35.0, abs=0.05)
    assert any("IMU" in n for n in notes) and not any("超過" in n for n in notes)
    mesh = trimesh.load(out / "collision.glb", force="mesh", process=False)
    n = mesh.face_normals
    floor = n[np.abs(n[:, 1]) > 0.9]
    assert np.degrees(np.arccos(np.clip(np.abs(floor[:, 1]).min(), -1, 1))) < 0.1


def test_cli_build(tmp_path):
    folder = make_export(tmp_path)
    out = tmp_path / "cli"
    assert main(["build", str(folder), "--name", "room", "--out", str(out), "--collision-faces", "100"]) == 0
    assert (out / "scene.glb").exists() and (out / "collision.glb").exists() and (out / "scene.json").exists()


def test_scene_json_contract(tmp_path):
    """viewer 依賴這份契約：欄位名稱與型別不能變，也不能多出沒講好的欄位。"""
    out = tmp_path / "out"
    build(make_export(tmp_path), out, "room", progress=quiet)
    j = json.loads((out / "scene.json").read_text())
    assert set(j) == {"version", "name", "up", "unit", "render", "collision", "spawn", "bounds", "tiles", "stats"}
    assert (j["version"], j["name"], j["up"], j["unit"]) == (1, "room", "+Y", "m")
    assert (j["render"], j["collision"]) == ("scene.glb", "collision.glb")
    assert set(j["spawn"]) == {"position", "yaw"} and len(j["spawn"]["position"]) == 3 and isinstance(j["spawn"]["yaw"], float)
    assert set(j["bounds"]) == {"min", "max"} and all(len(j["bounds"][k]) == 3 for k in ("min", "max"))
    assert j["tiles"] and all(set(t) == {"name", "min", "max", "faces"} for t in j["tiles"])
    assert all(len(t["min"]) == len(t["max"]) == 3 and isinstance(t["faces"], int) for t in j["tiles"])
    assert set(j["stats"]) == {"renderFaces", "collisionFaces", "removedFaces", "levelDeg"}
    assert all(isinstance(j["stats"][k], int) for k in ("renderFaces", "collisionFaces", "removedFaces"))
    # 內部一致：塊的面數加起來就是 renderFaces；沒減面時 bounds 就是所有塊的外框
    assert sum(t["faces"] for t in j["tiles"]) == j["stats"]["renderFaces"]
    assert j["bounds"]["min"] == pytest.approx(np.min([t["min"] for t in j["tiles"]], axis=0))
    assert j["bounds"]["max"] == pytest.approx(np.max([t["max"] for t in j["tiles"]], axis=0))


# ---- 不輸出半成品（addendum 1）-------------------------------------------------------------------------------------


def quiet(*_):
    pass


def snapshot(folder):
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir())}


def fail_while_writing_collision(monkeypatch, exc):
    """collision.glb 寫的時候出事。此時 scene.glb 已經寫好，所以是真的「寫到一半」。"""
    real_export = trimesh.Trimesh.export

    def export(self, file_obj=None, *args, **kwargs):
        if Path(file_obj).name == "collision.glb":
            assert (Path(file_obj).parent / "scene.glb").exists()
            raise exc
        return real_export(self, file_obj, *args, **kwargs)

    monkeypatch.setattr(trimesh.Trimesh, "export", export)


@pytest.mark.parametrize("exc", [OSError(28, "No space left on device"), KeyboardInterrupt()], ids=["磁碟滿", "Ctrl-C"])
def test_failed_build_leaves_no_partial_output(tmp_path, monkeypatch, exc):
    src, out = make_export(tmp_path), tmp_path / "build" / "room"
    fail_while_writing_collision(monkeypatch, exc)
    with pytest.raises(type(exc)) as raised:
        build(src, out, "room", collision_faces=100, progress=quiet)
    assert raised.value is exc  # 原樣往外丟，不包裝
    assert not out.exists()
    assert not list(out.parent.glob("*.partial"))


def test_failed_rebuild_keeps_previous_output(tmp_path, monkeypatch):
    src, out = make_export(tmp_path), tmp_path / "build" / "room"
    build(src, out, "room", collision_faces=100, progress=quiet)
    before = snapshot(out)
    fail_while_writing_collision(monkeypatch, OSError(28, "No space left on device"))
    with pytest.raises(OSError, match="No space left"):
        build(src, out, "room", min_area=0.0, collision_faces=100, progress=quiet)  # 成功的話內容一定不一樣
    assert snapshot(out) == before
    assert not list(out.parent.glob("*.partial"))


def test_rebuild_replaces_previous_output(tmp_path):
    src, out = make_export(tmp_path), tmp_path / "build" / "room"
    first = build(src, out, "room", collision_faces=100, progress=quiet)
    second = build(src, out, "room", min_area=0.0, collision_faces=100, progress=quiet)
    assert (first["stats"]["removedFaces"], second["stats"]["removedFaces"]) == (1, 0)
    assert json.loads((out / "scene.json").read_text()) == second
    assert sorted(p.name for p in out.iterdir()) == ["collision.glb", "scene.glb", "scene.json"]
    assert not list(out.parent.glob("*.partial"))


def test_build_replaces_stale_partial(tmp_path):
    out = tmp_path / "build" / "room"
    stale = out.with_name("room.partial")  # 上一次建到一半當機留下的
    stale.mkdir(parents=True)
    (stale / "junk.glb").write_text("x")
    build(make_export(tmp_path), out, "room", collision_faces=100, progress=quiet)
    assert not stale.exists()
    assert sorted(p.name for p in out.iterdir()) == ["collision.glb", "scene.glb", "scene.json"]


def test_build_into_empty_existing_dir(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    build(make_export(tmp_path), out, "room", collision_faces=100, progress=quiet)
    assert sorted(p.name for p in out.iterdir()) == ["collision.glb", "scene.glb", "scene.json"]
    assert not list(tmp_path.glob("*.partial"))


def test_build_refuses_to_overwrite_a_folder_that_is_not_a_build_output(tmp_path):
    src = make_export(tmp_path)  # --out 手誤指到輸入資料夾：覆蓋上一次的結果是正常用法，但不能把別人的東西整個刪掉
    before = snapshot(src)
    with pytest.raises(ValueError, match="不是 scan build 的輸出"):
        build(src, src, "room", progress=quiet)
    assert snapshot(src) == before
    assert not list(tmp_path.glob("*.partial"))


# ---- 錯誤訊息一行中文（addendum 2）-------------------------------------------------------------------------------------


def test_cli_source_without_mesh_is_one_clear_line(tmp_path, capsys):
    empty, out = tmp_path / "empty", tmp_path / "out"
    empty.mkdir()
    assert main(["build", str(empty), "--name", "room", "--out", str(out)]) == 2
    captured = capsys.readouterr()
    assert captured.out.splitlines() == [f"建置失敗：{empty} 裡找不到 .obj／.ply／.glb"]
    assert "Traceback" not in captured.out + captured.err
    assert not out.exists()


def test_cli_min_area_that_removes_everything_is_one_clear_line(tmp_path, capsys):
    out = tmp_path / "out"
    assert main(["build", str(make_export(tmp_path)), "--name", "room", "--out", str(out), "--min-area", "1000"]) == 2
    captured = capsys.readouterr()
    lines = captured.out.splitlines()
    assert [line for line in lines if line.startswith("建置失敗：")] == ["建置失敗：清掉碎片後什麼都不剩：檢查 --min-area"]
    assert lines[-1].startswith("建置失敗：")
    assert "Traceback" not in captured.out + captured.err
    assert not out.exists()
    assert not list(tmp_path.glob("*.partial"))


def test_cli_missing_poses_file_is_one_clear_line(tmp_path, capsys):
    missing = tmp_path / "nope_poses.txt"
    rc = main(["build", str(make_export(tmp_path)), "--name", "room", "--out", str(tmp_path / "out"), "--poses", str(missing)])
    assert rc == 2
    assert capsys.readouterr().out.splitlines() == [f"建置失敗：找不到軌跡檔 {missing}"]
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    "flag, bad, message",
    [
        ("--tile", "0", "--tile 要是大於 0 的數字"),
        ("--tile", "-5", "--tile 要是大於 0 的數字"),
        ("--tile", "abc", "--tile 要是大於 0 的數字"),
        ("--tile", "nan", "--tile 要是大於 0 的數字"),
        ("--min-area", "-1", "--min-area 要是 0 以上的數字"),
        ("--min-area", "inf", "--min-area 要是 0 以上的數字"),
        ("--collision-faces", "3", "--collision-faces 要是 4 以上的整數"),
        ("--collision-faces", "100.5", "--collision-faces 要是 4 以上的整數"),
        ("--collision-faces", "abc", "--collision-faces 要是 4 以上的整數"),
    ],
)
def test_cli_rejects_bad_numbers_before_doing_anything(tmp_path, capsys, flag, bad, message):
    with pytest.raises(SystemExit) as exc:
        main(["build", str(tmp_path), "--name", "room", "--out", str(tmp_path / "out"), flag, bad])
    assert exc.value.code == 2
    assert message in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("flag, ok", [("--tile", "5"), ("--min-area", "0"), ("--collision-faces", "4")])
def test_cli_accepts_boundary_numbers(tmp_path, flag, ok):
    args = ["build", str(make_export(tmp_path)), "--name", "room", "--out", str(tmp_path / "out"), flag, ok]
    assert main(args) == 0


def test_pack_glb_without_gltf_transform_returns_false(tmp_path, monkeypatch):
    monkeypatch.setattr("scan.build.REPO", tmp_path)  # viewer/ 還沒裝依賴
    glb = tmp_path / "scene.glb"
    glb.write_bytes(b"glTF")
    assert pack_glb(glb) is False
    assert glb.read_bytes() == b"glTF"


def test_cli_pack_without_gltf_transform_is_an_error(tmp_path, monkeypatch, capsys):
    """給了 --pack 卻沒壓縮就不能回 0，腳本才不會以為壓縮成功。"""
    monkeypatch.setattr("scan.build.REPO", tmp_path / "no-repo")
    out = tmp_path / "out"
    args = ["build", str(make_export(tmp_path)), "--name", "room", "--out", str(out), "--pack"]
    assert main(args) == 2
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == "壓縮失敗：找不到 gltf-transform，先 cd viewer && pnpm install（沒壓縮的 scene.glb 還在，可以直接用）"
    assert [x for x in lines if x.startswith("壓縮失敗：")] == lines[-1:]
    assert (out / "scene.glb").exists()


# ---- 出生點、軌跡格式、多材質、頂點色 -----------------------------------------------------------------------------------


def write_rtabmap_poses(folder, yaw_deg, position=(1.0, 2.0, 1.3), rotation=None):
    """rtabmap-export 的真實格式：第一行 #timestamp x y z qx qy qz qw id，之後每行 9 個數。"""
    (folder / "poses.txt").unlink()
    if rotation is None:
        rotation = Rotation.from_euler("z", yaw_deg, degrees=True)
    qx, qy, qz, qw = rotation.as_quat()
    x, y, z = position
    (folder / "room_poses.txt").write_text(
        "#timestamp x y z qx qy qz qw id\n"
        f"1341847980.722988 {x:.9f} {y:.9f} {z:.9f} {qx:.9f} {qy:.9f} {qz:.9f} {qw:.9f} 1\n"
        "1341847980.754743 9.000000 9.000000 9.000000 0.000000 0.000000 0.000000 1.000000 2\n"  # 只取第一行
    )


@pytest.mark.parametrize("yaw_deg", [0, 45, 90, -135, 180])
def test_spawn_yaw_for_camera_heading(tmp_path, yaw_deg):
    """機體朝 ROS 的 ψ（繞 z 逆時針，x 前）→ Three.js 繞 Y 的 yaw = ψ − 90°（ψ=0 看 +X → −90°；ψ=90° 看 +Y=−Z → 0）。"""
    folder = make_export(tmp_path)
    write_rtabmap_poses(folder, yaw_deg)
    info = build(folder, tmp_path / "out", "room", progress=quiet)
    assert info["spawn"]["position"] == pytest.approx([1.0, 1.3, -2.0])
    yaw = info["spawn"]["yaw"]
    looks_at = [-np.sin(yaw), -np.cos(yaw)]  # Three.js 相機（預設看 −Z）繞 Y 轉 yaw 後，在 XZ 平面看向的方向
    heading = np.radians(yaw_deg)
    assert looks_at == pytest.approx([np.cos(heading), -np.sin(heading)], abs=1e-6)  # ROS (cosψ, sinψ, 0) → glTF (cosψ, 0, −sinψ)


def test_spawn_is_expressed_in_the_leveled_frame(tmp_path):
    """地圖歪 3° 時，軌跡跟著歪；校正後出生點要跟沒歪的一模一樣。"""
    rx = Rotation.from_euler("x", 3.0, degrees=True)  # 和 make_export 把網格歪 3° 的是同一個旋轉
    folder = make_export(tmp_path, tilt_deg=3.0)
    write_rtabmap_poses(folder, 0, position=rx.apply([1.0, 2.0, 1.3]), rotation=rx)
    info = build(folder, tmp_path / "out", "tilted", progress=quiet)
    assert info["stats"]["levelDeg"] == pytest.approx(3.0, abs=0.05)
    assert info["spawn"]["position"] == pytest.approx([1.0, 1.3, -2.0], abs=1e-3)
    assert info["spawn"]["yaw"] == pytest.approx(-np.pi / 2, abs=1e-3)


def test_spawn_falls_back_to_scene_center_without_poses(tmp_path):
    folder = make_export(tmp_path)
    (folder / "poses.txt").unlink()
    msgs = []
    info = build(folder, tmp_path / "out", "room", progress=msgs.append)
    assert info["bounds"] == {"min": pytest.approx([0, 0, -6]), "max": pytest.approx([12, 2.5, 0])}
    assert info["spawn"]["position"] == pytest.approx([6.0, 1.7, -3.0])  # 中心 XZ，地板上方 1.7 m
    assert info["spawn"]["yaw"] == 0.0
    assert any("出生點" in m for m in msgs)  # 不要靜靜地換掉出生點


def test_build_accepts_a_mesh_file_and_finds_poses_next_to_it(tmp_path):
    folder = make_export(tmp_path)
    info = build(folder / "mesh.obj", tmp_path / "out", "room", progress=quiet)
    assert info["spawn"]["position"] == pytest.approx([1.0, 1.3, -2.0])  # 軌跡是在網格檔旁邊找到的，不是 fallback


def test_build_applies_scene_graph_transforms(tmp_path):
    """GLB 的節點可以帶變換（OBJ 永遠是單位矩陣，這條路徑只有 GLB 會走到）。"""
    v, f, _ = _grid(4, 4, 2.0, 2.0)
    moved = trimesh.Scene()
    moved.add_geometry(trimesh.Trimesh(v, f, process=False), transform=trimesh.transformations.translation_matrix([100, 0, 0]))
    folder = tmp_path / "glb"
    folder.mkdir()
    moved.export(folder / "mesh.glb")
    info = build(folder, tmp_path / "out", "moved", progress=quiet)
    assert [t["name"] for t in info["tiles"]] == ["tile_10_-1"]  # x 平移了 100 m；沒套變換的話會是 tile_0_-1
    assert info["bounds"]["min"][0] == pytest.approx(100.0) and info["bounds"]["max"][0] == pytest.approx(102.0)


def test_load_poses_formats(tmp_path):
    path = tmp_path / "p.txt"
    path.write_text(
        "#timestamp x y z qx qy qz qw id\n"
        "\n"
        "1.5 1 2 3 0 0 0 1\n"  # TUM
        "2.5,4,5,6,0,0,0.7071067811865476,0.7071067811865476,7\n"  # TUM＋id，逗號分隔
        "1 0 0 10  0 1 0 20  0 0 1 30\n"  # KITTI
        "42 1 0 0 11  0 1 0 21  0 0 1 31\n"  # id＋KITTI
        "1 2 3\n"  # 欄數不對：略過
    )
    poses = load_poses(path)
    assert poses.shape == (4, 4, 4)
    np.testing.assert_allclose(poses[0], [[1, 0, 0, 1], [0, 1, 0, 2], [0, 0, 1, 3], [0, 0, 0, 1]])
    np.testing.assert_allclose(poses[1][:3, 3], [4, 5, 6])
    np.testing.assert_allclose(poses[1][:3, :3] @ [1, 0, 0], [0, 1, 0], atol=1e-12)  # 繞 z 轉 90°
    np.testing.assert_allclose(poses[2][:3, 3], [10, 20, 30])
    np.testing.assert_allclose(poses[3][:3, 3], [11, 21, 31])
    path.write_text("# 只有註解\n")
    assert load_poses(path).shape == (0, 4, 4)


def write_quads_obj(folder, materials):
    """手寫 OBJ＋MTL。materials = [(材質名, 貼圖檔名, x0)]：每個材質一個 2×2 m 的水平方塊（x0..x0+2），UV = ((x−x0)/2, y/2)。
    貼圖檔要自己放進 folder。"""
    folder.mkdir(exist_ok=True)
    (folder / "m.mtl").write_text("".join(f"newmtl {mat}\nKd 1 1 1\nmap_Kd {tex}\n" for mat, tex, _ in materials))
    lines = ["mtllib m.mtl", "vt 0 0", "vt 1 0", "vt 1 1", "vt 0 1"]
    for k, (mat, _, x0) in enumerate(materials):
        lines += [f"v {x0} 0 0", f"v {x0 + 2} 0 0", f"v {x0 + 2} 2 0", f"v {x0} 2 0", f"usemtl {mat}"]
        i = 4 * k
        lines += [f"f {i + 1}/1 {i + 2}/2 {i + 3}/3", f"f {i + 1}/1 {i + 3}/3 {i + 4}/4"]
    (folder / "m.obj").write_text("\n".join(lines) + "\n")
    return folder


def write_two_material_export(tmp_path):
    """兩張貼圖（RTAB-Map 大場景一定是多張）：材質 a 的方塊在 x∈[0,2]，材質 b 的在 x∈[12,14]。"""
    folder = tmp_path / "multi"
    folder.mkdir()
    Image.new("RGB", (8, 8), (255, 0, 0)).save(folder / "a.png")
    Image.new("RGB", (8, 8), (0, 0, 255)).save(folder / "b.png")
    return write_quads_obj(folder, [("a", "a.png", 0), ("b", "b.png", 12)])


def noise_image(seed=0):
    return Image.fromarray(np.random.default_rng(seed).integers(0, 256, (64, 64, 3), dtype=np.uint8))


def write_jpeg_export(tmp_path, source_quality):
    folder = tmp_path / "jpeg"
    folder.mkdir()
    noise_image().save(folder / "tex.jpg", quality=source_quality)
    return write_quads_obj(folder, [("a", "tex.jpg", 0)])


def test_build_keeps_each_material_in_its_own_node(tmp_path):
    out = tmp_path / "out"
    info = build(write_two_material_export(tmp_path), out, "multi", progress=quiet)
    gltf = glb_json(out / "scene.glb")
    assert len(gltf["images"]) == 2 and len(gltf["materials"]) == 2
    names = [n["name"].rsplit("_", 1) for n in gltf["nodes"]]  # 節點名稱 = <tile 名稱>_<材質序號>
    assert sorted(tile for tile, _ in names) == ["tile_0_-1", "tile_1_-1"]
    assert sorted(serial for _, serial in names) == ["0", "1"]
    assert [t["name"] for t in info["tiles"]] == ["tile_0_-1", "tile_1_-1"]
    assert info["stats"]["renderFaces"] == 4 and info["stats"]["removedFaces"] == 0
    scene = trimesh.load(out / "scene.glb", process=False)
    pixels = sorted(g.visual.material.baseColorTexture.getpixel((0, 0))[:3] for g in scene.geometry.values())
    assert pixels == [(0, 0, 255), (255, 0, 0)]  # 兩張貼圖都還在
    for g in scene.geometry.values():  # 方塊的 UV 原本就是 (u, v) = ((x − x0) / 2, y / 2)；轉 Y 上、切塊、輸出後仍要黏在同一個頂點
        v = g.vertices
        np.testing.assert_allclose(g.visual.uv, np.stack([(v[:, 0] - v[:, 0].min()) / 2, -v[:, 2] / 2], 1), atol=1e-6)


def test_build_keeps_vertex_colors_from_ply(tmp_path):
    v, f, _ = _grid(4, 4, 4.0, 4.0)
    folder = tmp_path / "ply"
    folder.mkdir()
    colors = np.tile(np.array([200, 40, 40, 255], np.uint8), (len(v), 1))
    trimesh.Trimesh(v, f, vertex_colors=colors, process=False).export(folder / "mesh.ply")
    out = tmp_path / "out"
    build(folder, out, "ply", progress=quiet)
    gltf = glb_json(out / "scene.glb")
    assert "images" not in gltf
    assert all("COLOR_0" in p["attributes"] for m in gltf["meshes"] for p in m["primitives"])


# ---- Fix round 1：I1 貼圖讀不到、A JPEG 品質、B 地板方向與警告、E --pack ----------------------------------------------------


@pytest.mark.parametrize("missing", ["material_0.png", "material.mtl"], ids=["貼圖檔被刪", "mtl 被刪"])
def test_cli_unreadable_texture_is_one_clear_line(tmp_path, capsys, missing):
    """有 UV 卻沒有貼圖，不能靜靜輸出一個灰色場景。.mtl 被刪時 trimesh 會塞一張 2×2 的預設圖，也要擋。"""
    folder, out = make_export(tmp_path), tmp_path / "out"
    (folder / missing).unlink()
    assert main(["build", str(folder), "--name", "room", "--out", str(out)]) == 2
    captured = capsys.readouterr()
    assert captured.out.splitlines() == [f"建置失敗：{folder / 'mesh.obj'} 的貼圖讀不到：檢查 .mtl 與貼圖檔是否和 .obj 在同一個資料夾"]
    assert "Traceback" not in captured.out + captured.err
    assert not out.exists()
    assert not list(tmp_path.glob("*.partial"))


def test_one_unreadable_texture_among_several_is_still_an_error(tmp_path):
    folder = write_two_material_export(tmp_path)
    (folder / "b.png").unlink()
    with pytest.raises(ValueError, match="貼圖讀不到"):
        build(folder, tmp_path / "out", "multi", progress=quiet)
    assert not (tmp_path / "out").exists()


def test_glb_source_with_a_texture_is_accepted(tmp_path):
    """GLB 來源的材質是 PBR，貼圖在 baseColorTexture 而不是 OBJ 的 image，一樣要認得。"""
    first, again = tmp_path / "first", tmp_path / "again"
    build(make_export(tmp_path), first, "room", collision_faces=100, progress=quiet)
    build(first / "scene.glb", again, "again", progress=quiet)
    assert len(glb_json(again / "scene.glb")["images"]) == 1


def test_glb_source_with_uv_but_no_texture_is_refused(tmp_path):
    v, f, uv = _grid(2, 2, 2.0, 2.0)
    visual = trimesh.visual.TextureVisuals(uv=uv, material=trimesh.visual.material.PBRMaterial())
    folder = tmp_path / "glb"
    folder.mkdir()
    trimesh.Trimesh(v, f, visual=visual, process=False).export(folder / "mesh.glb")
    with pytest.raises(ValueError, match="貼圖讀不到"):
        build(folder, tmp_path / "out", "x", progress=quiet)


def jpeg_quantization(image, quality):
    buf = io.BytesIO()
    image.save(buf, format="JPEG", quality=quality)
    return Image.open(io.BytesIO(buf.getvalue())).quantization


def test_jpeg_texture_is_stored_at_quality_95_not_the_pil_default(tmp_path):
    """trimesh 輸出 GLB 時會用 PIL 預設品質（75）把 JPEG 貼圖整張重壓；scene.glb 是母檔，有損壓縮留到 --pack 一次做完。"""
    out = tmp_path / "out"
    build(write_jpeg_export(tmp_path, source_quality=90), out, "jpg", progress=quiet)  # 原圖刻意不是 95，才分得出「固定 95」
    assert [i["mimeType"] for i in glb_json(out / "scene.glb")["images"]] == ["image/jpeg"]
    exported = Image.open(io.BytesIO(glb_image_bytes(out / "scene.glb")))
    assert exported.quantization == jpeg_quantization(noise_image(), 95)
    assert exported.quantization != jpeg_quantization(noise_image(), 75)


def test_png_texture_stays_png(tmp_path):
    out = tmp_path / "out"
    build(make_export(tmp_path), out, "room", collision_faces=100, progress=quiet)
    assert [i["mimeType"] for i in glb_json(out / "scene.glb")["images"]] == ["image/png"]


def write_planes_export(tmp_path, tilts_deg, wall=None):
    """RTAB-Map 座標：每塊 2×2 m（4 m²）的平面繞同一條 x 軸傾斜到指定角度，彼此隔 10 m；wall=(長, 高) 再加一面垂直的牆。"""
    vs, fs, uvs, off = [], [], [], 0
    for k, deg in enumerate(tilts_deg):
        v, f, uv = _grid(2, 2, 2.0, 2.0)
        a = np.radians(deg)
        rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
        vs.append(v @ rx.T + [10.0 * k, 0, 0])
        fs.append(f + off)
        uvs.append(uv)
        off += len(v)
    if wall:
        wv, wf, wuv = _grid(int(wall[0]), int(wall[1]), float(wall[0]), float(wall[1]))
        vs.append(np.stack([wv[:, 0], np.full(len(wv), -20.0), wv[:, 1]], 1))
        fs.append(wf + off)
        uvs.append(wuv)
    mesh = trimesh.Trimesh(
        np.vstack(vs),
        np.vstack(fs),
        visual=trimesh.visual.TextureVisuals(uv=np.vstack(uvs), image=Image.new("RGB", (8, 8), (180, 120, 60))),
        process=False,
    )
    folder = tmp_path / "planes"
    folder.mkdir()
    mesh.export(folder / "mesh.obj")
    return folder


def notes(msgs):
    return [m for m in msgs if m.startswith("注意：")]


TILT_NOTE = "注意：傾斜 {:.1f}° 超過 25°，可能校正錯了，請在網頁確認地板是水平的（備援錄影每段開頭要讓相機水平對前方）"


def test_level_follows_the_planes_beyond_a_single_pass_and_warns_past_25_degrees(tmp_path):
    """22° 與 34° 兩塊等面積平面：單次估計只看得到 22° 那塊；迭代收斂到 28°，超過 25° 要提醒。"""
    msgs = []
    info = build(write_planes_export(tmp_path, [22, 34]), tmp_path / "out", "p", progress=msgs.append)
    assert info["stats"]["levelDeg"] == pytest.approx(28.0, abs=0.05)  # 最終總角度，不是第一輪的 22°
    assert notes(msgs) == [TILT_NOTE.format(28.0)]  # 兩塊都是近水平面，所以沒有「找不到地板」


def test_warns_when_no_floor_can_be_found(tmp_path):
    """單一平面傾斜 35°（超出 25° 錐，根本選不到、不會校正）＋一面牆：不能印「地板傾斜 0.00°」就當沒事。"""
    msgs = []
    info = build(write_planes_export(tmp_path, [35], wall=(20, 5)), tmp_path / "out", "p", progress=msgs.append)
    assert info["stats"]["levelDeg"] == 0.0
    assert notes(msgs) == ["注意：找不到明顯的地板（近水平的面只占 0%），地板可能沒校正對，請在網頁確認地板是水平的"]


def test_both_notes_when_tilted_past_the_limit_and_the_floor_is_a_sliver(tmp_path):
    msgs = []
    build(write_planes_export(tmp_path, [22, 34], wall=(40, 5)), tmp_path / "out", "p", progress=msgs.append)  # 8 m² 平面 vs 200 m² 牆 = 4%
    assert notes(msgs) == [
        TILT_NOTE.format(28.0),
        "注意：找不到明顯的地板（近水平的面只占 4%），地板可能沒校正對，請在網頁確認地板是水平的",
    ]


@pytest.mark.parametrize("tilt_deg", [0.0, 3.0])
def test_no_notes_for_a_normal_scene(tmp_path, tilt_deg):
    msgs = []
    build(make_export(tmp_path, tilt_deg=tilt_deg), tmp_path / "out", "room", progress=msgs.append)
    assert notes(msgs) == []


def fake_gltf_transform(tmp_path, seen, fail_at="-"):
    """viewer/node_modules/.bin/gltf-transform 的替身（$1 子指令、$2 輸入、$3 輸出）：webp 那步把輸入留一份在 seen；
    兩步都是複製輸入（meshopt 尾巴加 PACKED）；fail_at 指定的那步寫一半輸出，就以結束碼 3 離開。"""
    tool = tmp_path / "viewer" / "node_modules" / ".bin" / "gltf-transform"
    tool.parent.mkdir(parents=True)
    tool.write_text(
        "#!/bin/sh\n"
        f"[ \"$1\" = webp ] && cp \"$2\" '{seen}'\n"
        f"if [ \"$1\" = '{fail_at}' ]; then printf partial > \"$3\"; echo boom >&2; exit 3; fi\n"
        'cp "$2" "$3"\n'
        '[ "$1" = meshopt ] && printf PACKED >> "$3"\n'
        "exit 0\n"
    )
    tool.chmod(0o755)
    return tool


def build_and_pack(tmp_path, monkeypatch):
    monkeypatch.setattr("scan.build.REPO", tmp_path)
    out = tmp_path / "out"
    args = ["build", str(make_export(tmp_path)), "--name", "room", "--out", str(out), "--collision-faces", "100", "--pack"]
    return main(args), out


@pytest.mark.parametrize("fail_at", ["webp", "meshopt"])
def test_cli_pack_failure_is_one_clear_line_and_scene_glb_is_untouched(tmp_path, monkeypatch, capsys, fail_at):
    seen = tmp_path / "seen.bin"
    fake_gltf_transform(tmp_path, seen, fail_at)
    rc, out = build_and_pack(tmp_path, monkeypatch)
    captured = capsys.readouterr()
    lines = captured.out.splitlines()
    assert rc == 2
    assert [x for x in lines if x.startswith("壓縮失敗：")] == ["壓縮失敗：gltf-transform 結束碼 3（沒壓縮的 scene.glb 還在，可以直接用）"]
    assert lines[-1].startswith("壓縮失敗：")
    assert "Traceback" not in captured.out + captured.err
    assert (out / "scene.glb").read_bytes() == seen.read_bytes()  # 工具第一步收到的就是 build 剛輸出的 scene.glb，一個位元組都沒變
    assert sorted(p.name for p in out.iterdir()) == ["collision.glb", "scene.glb", "scene.json"]  # 沒有暫存檔


def test_cli_pack_replaces_scene_glb_only_after_every_step_succeeded(tmp_path, monkeypatch, capsys):
    seen = tmp_path / "seen.bin"
    fake_gltf_transform(tmp_path, seen)
    rc, out = build_and_pack(tmp_path, monkeypatch)
    assert rc == 0
    assert capsys.readouterr().out.splitlines()[-1] == "已壓縮 scene.glb"
    assert (out / "scene.glb").read_bytes() == seen.read_bytes() + b"PACKED"
    assert sorted(p.name for p in out.iterdir()) == ["collision.glb", "scene.glb", "scene.json"]


def test_cli_pack_with_a_tool_that_cannot_run_is_one_clear_line(tmp_path, monkeypatch, capsys):
    fake_gltf_transform(tmp_path, tmp_path / "seen.bin").chmod(0o644)  # 檔案在，但沒有執行權限
    rc, out = build_and_pack(tmp_path, monkeypatch)
    captured = capsys.readouterr()
    assert rc == 2
    assert captured.out.splitlines()[-1].startswith("壓縮失敗：")
    assert captured.out.splitlines()[-1].endswith("（沒壓縮的 scene.glb 還在，可以直接用）")
    assert "Traceback" not in captured.out + captured.err
    assert (out / "scene.glb").exists()


def test_pack_glb_lets_tool_failure_through_and_cleans_up(tmp_path, monkeypatch):
    fake_gltf_transform(tmp_path, tmp_path / "seen.bin", fail_at="meshopt")
    monkeypatch.setattr("scan.build.REPO", tmp_path)
    glb = tmp_path / "scene.glb"
    glb.write_bytes(b"glTF-original")
    with pytest.raises(subprocess.CalledProcessError) as raised:
        pack_glb(glb)
    assert raised.value.returncode == 3
    assert glb.read_bytes() == b"glTF-original"
    assert [p.name for p in tmp_path.glob("scene*")] == ["scene.glb"]
