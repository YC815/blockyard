"""frame.py <段資料夾> <out.jpg> 幀號 [幀號…]：原始彩色幀（去畸變、1280×720）。幀號是 frames.csv 的 idx（look.py 圖上 # 後面的數字）。"""
import sys, cv2, numpy as np
from pathlib import Path
from scan.fuse import open_segs
from scan.d2c import undistort
(seg,) = open_segs([Path(sys.argv[1]) / "raw"])
ims = []
for a in sys.argv[3:]:
    im = undistort(seg.reader.color(int(a)), seg.maps)
    cv2.putText(im, f"#{a}", (10, 40), 0, 1.2, (0, 255, 255), 3)
    ims.append(im)
cv2.imwrite(sys.argv[2], np.vstack(ims) if len(ims) > 1 else ims[0], [cv2.IMWRITE_JPEG_QUALITY, 85])
