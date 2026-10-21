"""manual_scene.py <專案> <舊場景名> <新場景名> <錨段名> <錨遊戲版> <段名>:<遊戲版>:du,dv […]：掃描合併接不上時，手工把新段接進遊戲版合併場景。

新段的房間座標＋(du, dv)＝錨段（例如走廊）的房間座標（兩個空間的房間方向平行，只差平移）。du、dv 用兩邊遊戲版都量過的牆、門、桌緣對出來，
或用兩段都拍到的牆面點做 2D ICP（偏航固定 0）。新場景複製舊場景的模型（網格不含新段），位姿檔加上新段換到場景的位姿，
場景.json 記 manual_align；遊戲版合併就能截新段的照片、compare.py --seg 也能用。新段地板對齊場景格局量的地板高度。
新段要先有正式模型，遊戲版要先跑過 prep.py（ref/layout.pkl）。"""
import json
import pickle
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial.transform import Rotation

from scan.game.layout import measure, to_room, to_world
from scan.meshio import find_mesh, find_poses
from scan.share import _base_poses, _gltf_world, _gltf_world_scene, segment_to_scene

proj, old_name, new_name, anchor, anchor_game = Path(sys.argv[1]), *sys.argv[2:6]
adds = []
for a in sys.argv[6:]:
    seg, game, d = a.split(":")
    adds.append((seg, game, tuple(float(x) for x in d.split(","))))
SEG, OLD, NEW = proj / "段", proj / "場景" / old_name, proj / "場景" / new_name
if NEW.exists():
    sys.exit(f"{NEW} 已經存在，要重做先刪掉")
lay = lambda game: pickle.loads((proj / "遊戲版" / game / "ref" / "layout.pkl").read_bytes())
La = lay(anchor_game)
mats = segment_to_scene(OLD, SEG)
meta = json.loads((OLD / "場景.json").read_text())
world_s = _gltf_world_scene(OLD / "模型", SEG / meta["segments"][0])
floor_s = measure(trimesh.load(OLD / "模型" / "scene.glb", force="mesh"), multi=True).floor_y
NEW.mkdir()
shutil.copytree(OLD / "模型", NEW / "模型")
pf = find_poses(find_mesh(NEW / "模型" / "export"))
lines = pf.read_text().rstrip("\n").split("\n")
for seg, game, d in adds:
    Ln = lay(game)

    def g(p, Ln=Ln, d=d):  # 新段 glTF → 錨段 glTF
        x, z = to_world(to_room(np.array([p[0], p[2]]), Ln.yaw_deg) + d, La.yaw_deg)
        return np.array([x, p[1], z])

    G = np.eye(4)
    G[:3, 3] = g(np.zeros(3))
    for i in range(3):
        G[:3, i] = g(np.eye(3)[i]) - G[:3, 3]
    M = mats[anchor] @ G
    M[1, 3] += floor_s - (M @ [0, Ln.floor_y, 0, 1])[1]  # 地板差 1–2 cm，截地板照片的遮擋檢查就過不了
    A = np.linalg.inv(world_s) @ M @ _gltf_world(SEG / seg)
    st, P = _base_poses(SEG / seg / "模型")
    for t, Q in zip(st, P):
        T = A @ Q
        lines.append(f"{t:.6f} {T[0, 3]:.6f} {T[1, 3]:.6f} {T[2, 3]:.6f} " + " ".join(f"{x:.9f}" for x in Rotation.from_matrix(T[:3, :3]).as_quat()))
    print(f"{seg}：{len(st)} 個位姿，房間座標＋{d} 接到 {anchor}")
pf.write_text("\n".join(lines) + "\n")
meta["segments"] += [s for s, *_ in adds]
meta["created"] = datetime.now().isoformat(timespec="seconds")
meta["manual_align"] = {s: {"anchor": anchor, "du_dv": list(d)} for s, _, d in adds}
meta["note"] = "只給遊戲版用：模型沿用舊場景、不含手工接上的段，那幾段只加了位姿"
(NEW / "場景.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n")
check = segment_to_scene(NEW, SEG)
assert all(np.allclose(check[k], mats[k], atol=1e-6) for k in mats), "舊段的對齊被改到了"
print(f"寫出 {NEW}")
