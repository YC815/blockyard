"""look.py <場景> <layout.pkl> <out.jpg> 名稱:u,v,h ...：每個點挑 2 張看得最清楚的照片（點在畫面中間、距離 1–3.5 m、深度沒被擋）。"""
import sys, pickle, numpy as np, cv2
from pathlib import Path
from scan.game.layout import to_world
from scan.game.room import scene_frames, world_frames
from scan.d2c import undistort
sd, L, out = Path(sys.argv[1]), pickle.load(open(sys.argv[2], "rb")), sys.argv[3]
frames = scene_frames(sd, step=6) if (sd / "場景.json").exists() else world_frames(sd, step=6)
rows = []
for arg in sys.argv[4:]:
    name, xyz = arg.split(":"); u, v, h = map(float, xyz.split(","))
    x, z = to_world(np.array([u, v]), L.yaw_deg); P = np.array([x, L.floor_y + h, z])
    cands = []
    for i, (s, row, T) in enumerate(frames):
        Tc = np.linalg.inv(T); pc = Tc[:3, :3] @ P + Tc[:3, 3]
        if pc[2] < 1.0 or pc[2] > 3.5: continue
        K = s.color.matrix(); uu = K[0, 0] * pc[0] / pc[2] + K[0, 2]; vv = K[1, 1] * pc[1] / pc[2] + K[1, 2]
        off = np.hypot((uu - s.color.width / 2) / s.color.width, (vv - s.color.height / 2) / s.color.height)
        if off > 0.25: continue
        cands.append((off + abs(pc[2] - 2.0) * 0.05, i, uu, vv))
    cands.sort()
    picked, used = [], []
    for c in cands:
        if all(abs(frames[c[1]][1].idx - frames[j][1].idx) > 150 or frames[c[1]][0] is not frames[j][0] for j in used):
            s, row, T = frames[c[1]]
            K = s.small.matrix(); Tc = np.linalg.inv(T); pc = Tc[:3, :3] @ P + Tc[:3, 3]
            du, dv = int(K[0, 0] * pc[0] / pc[2] + K[0, 2]), int(K[1, 1] * pc[1] / pc[2] + K[1, 2])
            D = s.aligner(s.reader.depth(row.idx)) / 1000.0
            dd = D[np.clip(dv, 0, D.shape[0] - 1), np.clip(du, 0, D.shape[1] - 1)]
            if dd > 0 and dd < pc[2] - 0.4: continue  # 被擋住
            used.append(c[1])
            if len(used) == 2: break
    ims = []
    for j in used:
        s, row, T = frames[j]
        im = cv2.resize(s.reader.color(row.idx), (480, 270))
        cv2.putText(im, f"{name} #{row.idx} {s.reader.path.name[16:] if hasattr(s.reader,'path') else ''}", (6, 22), 0, 0.6, (0, 255, 255), 2)
        ims.append(im)
    while len(ims) < 2: ims.append(np.zeros((270, 480, 3), np.uint8))
    rows.append(np.hstack(ims))
cv2.imwrite(out, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 75])
