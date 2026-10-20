"""floorpatch.py <段> <layout.pkl> <out.jpg> u,v [u,v…]：每個點截一張地板照片貼片（建置用的同一個函式），並排、標分數。挑清楚、顏色對的點寫進清單 floor_patch；都偏色就改用 colors.floor 指定顏色。"""
import sys, pickle, numpy as np, cv2
from pathlib import Path
from scan.game.room import world_frames
from scan.game.materials import horizontal_patch, tileable
from scan.game.layout import to_world
seg, L, out = Path(sys.argv[1]), pickle.loads(Path(sys.argv[2]).read_bytes()), sys.argv[3]
frames = world_frames(seg)
ims = []
for a in sys.argv[4:]:
    uv = np.array([float(x) for x in a.split(",")])
    img, score = horizontal_patch(frames, to_world(uv, L.yaw_deg), L.floor_y, 1.2, L.yaw_deg)
    im = cv2.resize(img, (256, 256)) if img is not None else np.zeros((256, 256, 3), np.uint8)
    cv2.putText(im, f"{a} s{score if img is not None else 0:.0f}", (4, 18), 0, 0.5, (0, 255, 255), 1)
    ims.append(im)
cv2.imwrite(out, np.hstack(ims))
