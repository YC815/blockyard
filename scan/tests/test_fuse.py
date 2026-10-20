from types import SimpleNamespace

import numpy as np
import pytest
import trimesh

from scan.fuse import R_BASE_OPTICAL, atlas_capacity, atlas_layout, bake, choose_views, clean, integrate, match_frames, write_base_poses, write_obj
from scan.rawfmt import FrameRow

K = np.array([[300.0, 0, 160], [0, 300.0, 120], [0, 0, 1]])


def _wall_frames(n=5, z=1.5):
    """相機在原點附近左右移動、看著 z=1.5 的牆（光學座標＝地圖座標）。"""
    for i in range(n):
        T = np.eye(4)
        T[0, 3] = (i - n // 2) * 0.05
        depth = np.full((240, 320), int((z) * 1000), np.uint16)
        yield np.full((240, 320, 3), 128, np.uint8), depth, K, T


def test_integrate_wall_lands_at_its_depth():
    mesh = integrate(_wall_frames(), voxel=0.02, trunc=3.0, progress=lambda *_: None)
    v = np.asarray(mesh.vertices)
    assert len(mesh.triangles) > 100
    assert np.median(v[:, 2]) == pytest.approx(1.5, abs=0.02)


def test_integrate_ignores_depth_beyond_trunc():
    mesh = integrate(_wall_frames(z=2.5), voxel=0.02, trunc=2.0, progress=lambda *_: None)
    assert len(mesh.triangles) == 0


def test_clean_drops_small_fragments_and_simplifies():
    mesh = integrate(_wall_frames(), voxel=0.02, trunc=3.0, progress=lambda *_: None)
    out = clean(mesh, faces=200)
    assert 0 < len(out.triangles) <= 200


def _tri(z=1.5):
    """光學座標裡一個面向相機（法向量朝 −z）、在 z 的小三角形。"""
    V = np.array([[-0.05, -0.05, z], [0.05, -0.05, z], [-0.05, 0.05, z]])
    F = np.array([[0, 2, 1]])
    n = np.cross(V[2] - V[0], V[1] - V[0])
    return V, F, n / np.linalg.norm(n)


def test_choose_views_prefers_frontal_and_skips_occluded():
    V, F, n = _tri()
    c = V[F].mean(1)
    free = np.full((240, 320), 1.5)
    blocked = np.full((240, 320), 0.8)  # 前面有東西擋住
    oblique = np.eye(4)  # 從左前方斜看：朝向三角形、距離比較遠
    oblique[:3, 3] = [-1.0, 0, 0]
    yaw = np.arctan2(1.0, 1.5)
    oblique[:3, :3] = np.array([[np.cos(yaw), 0, np.sin(yaw)], [0, 1, 0], [-np.sin(yaw), 0, np.cos(yaw)]])
    z_obl = (np.linalg.inv(oblique) @ np.append(c[0], 1))[2]
    views = [(K, np.full((240, 320), z_obl), oblique), (K, blocked, np.eye(4)), (K, free, np.eye(4))]
    assert choose_views(c, n[None], views).tolist() == [2]
    assert choose_views(c, n[None], views[:2]).tolist() == [0]
    assert choose_views(c, -n[None], views).tolist() == [-1]  # 背面朝向所有相機


def test_atlas_layout_cells_do_not_overlap():
    origin, px, bary, corners = atlas_layout(10, cell=12, tex=48)
    assert len({tuple(o) for o in origin}) == 10
    assert (origin + 12 <= 48).all()
    assert (px >= 0).all() and (px < 12).all()
    assert bary.sum(1) == pytest.approx(1)
    with pytest.raises(ValueError, match="放不進"):
        atlas_layout(17, cell=12, tex=48)


def test_bake_and_write_obj(tmp_path):
    V, F, _ = _tri()
    photo = np.zeros((240, 320, 3), np.uint8)
    photo[:] = (10, 200, 30)  # BGR
    img, uv = bake(V, F, np.zeros((3, 3)), np.array([0]), [(K, photo, np.eye(4))], cell=12, tex=48)
    assert tuple(img[5, 3]) == (10, 200, 30)  # 第一格裡的 texel
    assert uv.shape == (1, 3, 2) and (uv >= 0).all() and (uv <= 1).all()
    path = write_obj(tmp_path, "room", V, F, uv, img)
    m = trimesh.load(path, force="mesh", process=False)
    assert len(m.faces) == 1 and m.visual.uv is not None


def test_bake_without_photo_uses_vertex_color():
    V, F, _ = _tri()
    img, _ = bake(V, F, np.full((3, 3), [1.0, 0.0, 0.0]), np.array([-1]), [], cell=12, tex=48)
    assert tuple(img[5, 3]) == (0, 0, 255)  # 紅色（BGR）


def test_write_base_poses_identity(tmp_path):
    # 光學座標的相機朝 base 的 x 前方：base 位姿是單位矩陣
    T = np.eye(4)
    T[:3, :3] = R_BASE_OPTICAL
    T[:3, 3] = [1, 2, 3]
    path = tmp_path / "p_poses.txt"
    write_base_poses(path, [(100.5, T)])
    vals = [float(x) for x in path.read_text().splitlines()[1].split()]
    assert vals[:4] == pytest.approx([100.5, 1, 2, 3])
    assert vals[4:] == pytest.approx([0, 0, 0, 1], abs=1e-9)


def test_match_frames_by_stamp():
    rows = [FrameRow(i, 0, 0, 1_000_000 + i * 66_666, 0, 0) for i in range(3)]
    seg = SimpleNamespace(reader=SimpleNamespace(frames=rows))
    T = np.eye(4)
    poses = [(1.0, T), (1.0 + 2 * 0.066666, 2 * T)]
    got = match_frames([seg], poses)
    assert [row.idx for _, row, _ in got] == [0, 2]


def test_clean_pre_clusters_huge_meshes():
    import open3d as o3d

    from scan.fuse import PRE_CLUSTER, clean

    m = o3d.geometry.TriangleMesh.create_sphere(1.0, 300)  # 約 36 萬面，目標 1000 面：超過 PRE_CLUSTER 倍，走格點合併
    assert len(m.triangles) > 1000 * PRE_CLUSTER
    out = clean(m, 1000)
    assert 0 < len(out.triangles) <= 1000
    r = np.linalg.norm(np.asarray(out.vertices), axis=1)
    assert r.min() > 0.9 and r.max() < 1.05  # 形狀還是球


def test_face_budget_scales_with_area():
    from scan.fuse import FULL, PREVIEW, face_budget

    assert face_budget(240, FULL) == FULL.faces  # 單間教室：不變
    assert face_budget(1143, FULL) == 1_143_000  # 合併三段
    assert face_budget(10_000, FULL) == FULL.max_faces
    assert face_budget(10_000, PREVIEW) == PREVIEW.faces


def test_write_obj_with_several_atlases(tmp_path):
    V = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]], float)
    F = np.array([[0, 1, 2], [1, 3, 2], [0, 1, 3]])
    photo = np.zeros((240, 320, 3), np.uint8)
    cap = atlas_capacity(cell=12, tex=24)  # 一張放 4 個；這裡 per_image 2 測切段
    imgs, uvs = [], []
    for k in range(0, 3, 2):
        img, uv = bake(V, F[k : k + 2], np.zeros((4, 3)), np.array([-1] * len(F[k : k + 2])), [(K, photo, np.eye(4))], cell=12, tex=24)
        imgs.append(img)
        uvs.append(uv)
    path = write_obj(tmp_path, "room", V, F, np.concatenate(uvs), imgs, per_image=2)
    assert (tmp_path / "room.jpg").exists() and (tmp_path / "room_1.jpg").exists() and cap == 4
    sc = trimesh.load(path, process=False)
    assert sum(len(g.faces) for g in sc.geometry.values()) == 3 and len(sc.geometry) == 2


def test_spatial_order_groups_blocks():
    from scan.fuse import spatial_order

    c = np.array([[25.0, 1, 0], [1.0, 1, 0], [15.0, 1, 0], [2.0, 1, 0]])
    assert spatial_order(c).tolist() == [1, 3, 2, 0]


def test_bake_reads_only_photos_it_uses():
    from scan.fuse import LazySeq

    V, F, _ = _tri()
    photo = np.zeros((240, 320, 3), np.uint8)
    photo[:] = (10, 200, 30)
    loaded = []
    photos = LazySeq(list(range(5)), lambda i: (loaded.append(i), (K, photo, np.eye(4)))[1])
    img, _ = bake(V, F, np.zeros((3, 3)), np.array([3]), photos, cell=12, tex=48)
    assert loaded == [3] and tuple(img[5, 3]) == (10, 200, 30)
