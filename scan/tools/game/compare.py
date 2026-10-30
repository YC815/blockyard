"""compare.py <段或場景資料夾> <遊戲版模型資料夾> <out.jpg> [幀號,幀號,…] [--seg <段名>]：照片｜掃描｜遊戲版，從錄影的相機位置渲染（遊戲版照 scene.json 的燈打光）。
場景（合併）要用 --seg 指定拿哪一段的錄影，相機換到場景座標，掃描用場景的模型。沒給幀號就平均挑 6 張清楚的。"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

from scan.d2c import undistort
from scan.fuse import match_frames, open_segs
from scan.rtab import camera_poses
from scan.game.room import module_places
from scan.share import _gltf_world, segment_to_scene

args = sys.argv[1:]
with_scan = "--scan" in args  # 多一欄掃描（Blender，慢）；預設只有照片｜遊戲版，遊戲版用網頁走動模式的畫法，幾秒就好
if with_scan:
    args.remove("--scan")
seg_name = None
if "--seg" in args:
    i = args.index("--seg")
    seg_name = args[i + 1]
    del args[i : i + 2]
src, game, out = Path(args[0]), Path(args[1]), args[2]
want = [int(x) for x in args[3].split(",")] if len(args) > 3 else None
if (src / "場景.json").exists():
    if not seg_name:
        sys.exit("合併場景要加 --seg <段名>：" + ", ".join(json.loads((src / "場景.json").read_text())["segments"]))
    seg_dir = src.parent.parent / "段" / seg_name
    world = segment_to_scene(src, src.parent.parent / "段")[seg_name] @ _gltf_world(seg_dir)
    if (game.parent / "instances.json").exists():  # 模組 place 的擺正：照片要跟著搬
        spec, yaw = json.loads((game.parent / "instances.json").read_text()), json.loads((game.parent / "instances.fit.json").read_text())["frame"]["yaw_deg"]
        world = module_places(spec, yaw).get(seg_name, np.eye(4)) @ world
else:
    seg_dir, world = src, _gltf_world(src)
(seg,) = open_segs([seg_dir / "raw"])
frames = match_frames([seg], camera_poses(seg_dir / "map.db"))
if want:
    picks = [min(range(len(frames)), key=lambda i: abs(frames[i][1].idx - w)) for w in want]
else:
    sharp = lambda i: cv2.Laplacian(cv2.cvtColor(cv2.resize(seg.reader.color(frames[i][1].idx), (320, 180)), cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
    picks = [max(chunk[::3], key=sharp) for chunk in np.array_split(np.arange(len(frames)), 6)]
K = seg.color.matrix()
W, H = 512, 288
s = W / seg.color.width
cams = {"width": W, "height": H, "fx": K[0, 0] * s, "cx": (K[0, 2] + 0.5) * s - 0.5, "cy": (K[1, 2] + 0.5) * s - 0.5,
        "frames": [{"name": f"{i:05d}", "c2w": (world @ frames[i][2]).tolist()} for i in picks]}
B = "/Applications/Blender.app/Contents/MacOS/Blender"
here = Path(__file__).parent
RENDERER = here.parents[2] / "viewer" / "scripts" / "tour-render.mjs"
with tempfile.TemporaryDirectory() as d:
    cj = Path(d) / "cams.json"
    cj.write_text(json.dumps(cams))
    (Path(d) / "s").mkdir()
    (Path(d) / "g").mkdir()
    if with_scan:
        subprocess.run([B, "-b", "-P", str(here / "bl_render.py"), "--", str(src / "模型" / "scene.glb"), str(cj), d + "/s"], capture_output=True)
    subprocess.run([shutil.which("node") or "/opt/homebrew/bin/node", str(RENDERER), str(game), str(cj), d + "/g"], check=True, stdout=subprocess.DEVNULL)
    rows = []
    for i in picks:
        real = cv2.resize(undistort(seg.reader.color(frames[i][1].idx), seg.maps), (W, H))
        cols = [(real, f"#{frames[i][1].idx} photo")]
        if with_scan:
            cols.append((cv2.imread(f"{d}/s/{i:05d}.png"), "scan"))
        cols.append((cv2.imread(f"{d}/g/{i:05d}.jpg"), "game"))
        for im, t in cols:
            cv2.putText(im, t, (8, 22), 0, 0.6, (0, 255, 255), 2)
        rows.append(np.hstack([im for im, _ in cols]))
cv2.imwrite(out, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 80])
print("寫出", out)
