import sqlite3
from types import SimpleNamespace

import numpy as np
import pytest

from scan import chunkalign


def _cloud(mesh, n=20000):
    pc = mesh.sample_points_uniformly(n)
    pc.estimate_normals()
    return pc


def _room():
    import open3d as o3d

    # 房間：地板、三面牆，加一個桌子（不對稱，ICP 才不會滑）
    parts = [o3d.geometry.TriangleMesh.create_box(6, 0.01, 7), o3d.geometry.TriangleMesh.create_box(0.01, 3, 7),
             o3d.geometry.TriangleMesh.create_box(6, 3, 0.01), o3d.geometry.TriangleMesh.create_box(1.2, 0.75, 0.8).translate((2, 0, 3))]
    m = parts[0]
    for p in parts[1:]:
        m += p
    return m


def test_constrained_room_vs_corridor():
    import open3d as o3d

    corr = o3d.geometry.TriangleMesh.create_box(0.01, 3, 30)
    corr += o3d.geometry.TriangleMesh.create_box(0.01, 3, 30).translate((2, 0, 0))
    corr += o3d.geometry.TriangleMesh.create_box(2, 0.01, 30)
    assert chunkalign.constrained(_cloud(_room())) > chunkalign.MIN_NORMAL_SHARE
    assert chunkalign.constrained(_cloud(corr)) < chunkalign.MIN_NORMAL_SHARE


def test_add_icp_loops_links_shifted_chunk_once(tmp_path, monkeypatch):
    db = tmp_path / "m.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE Node (id INTEGER, map_id INTEGER, stamp FLOAT, weight INTEGER)")
    con.execute("CREATE TABLE Link (from_id INTEGER, to_id INTEGER, type INTEGER, information_matrix BLOB, transform BLOB, user_data BLOB)")
    con.executemany("INSERT INTO Node VALUES (?, 0, ?, 0)", [(i + 1, float(i)) for i in range(8)])
    con.commit()
    con.close()
    rows = [SimpleNamespace(idx=i, color_global_us=i * 1_000_000, color_dev_us=0) for i in range(8)]
    frames = [(None, r, np.eye(4)) for r in rows]

    def clouds(seg, fr, progress):  # 每次給新的（add_icp_loops 會就地搬動點雲）
        shifted = _cloud(_room())
        shifted.translate((0.2, 0, 0))  # 第二塊整塊偏 20 cm
        return [(np.arange(4), _cloud(_room())), (np.arange(4, 8), shifted)]

    monkeypatch.setattr(chunkalign, "open_segs", lambda paths: [None])
    monkeypatch.setattr(chunkalign, "camera_poses", lambda db, floor_fix=True: [])
    monkeypatch.setattr(chunkalign, "match_frames", lambda segs, poses: frames)
    monkeypatch.setattr(chunkalign, "_chunk_clouds", clouds)
    assert chunkalign.add_icp_loops(db, tmp_path, progress=lambda m: None) == chunkalign.LINKS_PER_CHUNK
    con = sqlite3.connect(db)
    links = con.execute("SELECT from_id, to_id, transform FROM Link").fetchall()
    assert len(links) == 2 * chunkalign.LINKS_PER_CHUNK
    T = np.frombuffer(links[0][2], np.float32).reshape(3, 4)
    assert np.linalg.norm(T[:, 3]) == pytest.approx(0.2, abs=0.02)  # 把第二塊拉回 20 cm（連線存 base 座標，方向跟光學座標不同，只看長度）
    # 再跑一次：先刪掉自己加的再重算，不會變兩倍
    chunkalign.add_icp_loops(db, tmp_path, progress=lambda m: None)
    assert sqlite3.connect(db).execute("SELECT COUNT(*) FROM Link").fetchone()[0] == 2 * chunkalign.LINKS_PER_CHUNK
