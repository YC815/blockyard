"""propview.py <段資料夾> <layout.pkl> <片段.json> <out.jpg> 幀號,幀號,…：只把片段裡的物件（＋一塊地板）建出來，
從那幾幀的錄影相機位置渲染（Blender、照燈光），每列：原始照片｜掃描模型｜你的物件。用來對照位置、尺寸、造型、顏色。
片段格式同 instances.json（types、items、colors）；照片方塊（PhotoBox）也會截照片。"""
import sys, json, pickle, subprocess, tempfile, numpy as np, cv2, trimesh
from pathlib import Path
from scan.game.layout import to_room
from scan.game.mesh import Mat, Parts, slab_geom
from scan.game.materials import srgb_to_linear
from scan.game import room as R
from scan.share import _gltf_world
from scan.rtab import camera_poses
from scan.fuse import open_segs, match_frames
from scan.d2c import undistort
seg, L, snip, out = Path(sys.argv[1]), pickle.load(open(sys.argv[2], "rb")), json.loads(Path(sys.argv[3]).read_text()), sys.argv[4]
want = [int(x) for x in sys.argv[5].split(",")]
R.KINDS.update(__import__("scan.game.props", fromlist=["load_project"]).load_project(seg))  # <專案>/家具/*.py
P = Parts()
for it, parts in R.build_furniture(L, snip):
    for mat, m in parts: P.add(mat, m)
allm = trimesh.util.concatenate([m for ms in P.meshes.values() for m in ms])
lo, hi = allm.bounds
from shapely.geometry import box as sbox
for m in slab_geom(sbox(lo[0] - 3, lo[2] - 3, hi[0] + 3, hi[2] + 3), L.floor_y - 0.02, L.floor_y): P.add("floor", m)
world = _gltf_world(seg)
(sg,) = open_segs([seg / "raw"])
allf = match_frames([sg], camera_poses(seg / "map.db"))
idx = {row.idx: i for i, (_, row, _) in enumerate(allf)}
picks = [min(idx, key=lambda k: abs(k - w)) for w in want]
frames = [(s, row, world @ T) for s, row, T in allf[::3]]
base = {"black_metal": Mat((0.02, 0.02, 0.02), roughness=0.45, metallic=0.7), "gold": Mat((0.75, 0.55, 0.2), roughness=0.3, metallic=1.0),
        "glass": Mat((0.75, 0.85, 0.85), roughness=0.05, alpha=0.18), "lamp_glow": Mat((1, 1, 1), emissive=(1, 0.95, 0.85)), "floor": Mat((0.55, 0.5, 0.45))}
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    mats = dict(base); mats.update(R.photo_box_mats(L, snip, frames, d, None, progress=print))
    for name in P.meshes:
        if name not in mats:
            cc = snip.get("colors", {}).get(name, {})
            c = cc.get("srgb")
            if c is None: print(f"注意：材質 {name} 沒有在 colors 指定，用灰色")
            mats[name] = Mat(tuple(srgb_to_linear(c if c is not None else (0.6, 0.6, 0.6))), alpha=float(cc.get("alpha", 1.0)))
    P.scene(mats).export(d / "p.glb")
    c = (lo + hi) / 2
    (d / "p.json").write_text(json.dumps({"lights": [[float(c[0]), float(L.floor_y + 2.6), float(c[2])]]}))
    K = sg.color.matrix(); Wd, Hd = 512, 288; sc = Wd / sg.color.width
    cams = {"width": Wd, "height": Hd, "fx": K[0, 0] * sc, "cx": (K[0, 2] + 0.5) * sc - 0.5, "cy": (K[1, 2] + 0.5) * sc - 0.5,
            "frames": [{"name": f"{k:06d}", "c2w": (world @ allf[idx[k]][2]).tolist()} for k in picks]}
    (d / "c.json").write_text(json.dumps(cams)); (d / "s").mkdir(); (d / "g").mkdir()
    B = "/Applications/Blender.app/Contents/MacOS/Blender"; here = Path(__file__).parent
    subprocess.run([B, "-b", "-P", str(here / "bl_render.py"), "--", str(seg / "模型" / "scene.glb"), str(d / "c.json"), str(d / "s")], capture_output=True)
    subprocess.run([B, "-b", "-P", str(here / "bl_lit.py"), "--", str(d / "p.glb"), str(d / "p.json"), str(d / "c.json"), str(d / "g")], capture_output=True)
    rows = []
    for k in picks:
        real = cv2.resize(undistort(sg.reader.color(k), sg.maps), (Wd, Hd))
        a, b = cv2.imread(str(d / "s" / f"{k:06d}.png")), cv2.imread(str(d / "g" / f"{k:06d}.png"))
        for im, t in ((real, f"#{k} photo"), (a, "scan"), (b, "yours")):
            if im is not None: cv2.putText(im, t, (8, 22), 0, 0.6, (0, 255, 255), 2)
        rows.append(np.hstack([real, a if a is not None else real * 0, b if b is not None else real * 0]))
    cv2.imwrite(out, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 82])
print("寫出", out)
