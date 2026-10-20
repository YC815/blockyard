"""跨域中間的兩排黑色長工作桌（每排是兩張 2 m 桌子頭尾併在一起）和黃、黑兩色的金屬方凳。
原點在物件正下方地面、正面朝 +z、單位公尺。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box

Part = tuple[str, trimesh.Trimesh]


def bx(x0, x1, y0, y1, z0, z1) -> trimesh.Trimesh:
    """用範圍寫的長方體。"""
    return box([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], [x1 - x0, y1 - y0, z1 - z0])


def hull(pts) -> trimesh.Trimesh:
    return trimesh.convex.convex_hull(np.asarray(pts, float))


@dataclass
class KuaBenchPair:
    """黑色長工作桌（兩張併一排）：每張桌子黑色桌面（底面是原木色板材）、桌面下一圈黑色方管框＋中間一根橫撐，
    四角黑色方管腳；腳底只有貼地的一圈 H 形細管：兩端各一根連兩支腳的橫桿，中間一根沿長邊的橫桿，沒有下層板
    （照片 #5580、#5560 從桌頭看、#2508、#2532、#2570 從桌底看、#1812、#1836 併桌接縫）。沿 x 長 length。"""

    length: float = 4.0  # 整排長（units 張併起來）
    depth: float = 1.05
    height: float = 0.83
    units: int = 2
    top_t: float = 0.025
    leg: float = 0.05
    apron_h: float = 0.06
    bar: float = 0.035  # 腳底細管粗
    bar_y: float = 0.045  # 腳底細管中心離地

    def parts(self) -> list[Part]:
        d, h, t, g = self.depth, self.height, self.top_t, self.leg
        lu = self.length / self.units
        ya = h - t  # 框頂＝桌面底
        b, by = self.bar, self.bar_y
        TOP, UND, K = "kuaBench_top", "kuaBench_under", "black_metal"
        out: list[Part] = []
        for i in range(self.units):
            cx = -self.length / 2 + lu * (i + 0.5)
            x0, x1 = cx - lu / 2 + 0.001, cx + lu / 2 - 0.001  # 併桌之間留 2 mm 接縫
            out.append((TOP, bx(x0, x1, ya, h, -d / 2, d / 2)))  # 桌面四邊是黑色封邊
            out.append((UND, bx(x0 + g, x1 - g, ya - 0.002, ya, -d / 2 + g, d / 2 - g)))  # 框內看得到的原木色底面
            lx = (x0 + g / 2, x1 - g / 2)
            lz = (-d / 2 + g / 2, d / 2 - g / 2)
            for x in lx:  # 腳
                for z in lz:
                    out.append((K, box([x, ya / 2, z], [g, ya, g])))
            # 桌面下框：兩條長邊、兩端、中間一根橫撐
            for z in lz:
                out.append((K, box([cx, ya - self.apron_h / 2, z], [lu - 2 * g, self.apron_h, 0.04])))
            for x in lx:
                out.append((K, box([x, ya - self.apron_h / 2, 0], [0.04, self.apron_h, d - 2 * g])))
            out.append((K, box([cx, ya - 0.02, 0], [0.04, 0.04, d - 2 * g])))
            # 腳底 H 形：兩端連腳的橫桿＋中間一根沿長邊
            for x in lx:
                out.append((K, box([x, by, 0], [b, b, d - 2 * g])))
            out.append((K, box([cx, by, 0], [lu - 2 * g, b, b])))
        return out


@dataclass
class KuaTolixStool:
    """金屬方凳（Tolix 款，可疊）：圓角方座面、中間一道提把長孔、座面下一圈 7 cm 的裙邊，
    四支往外斜、上寬下窄的折板腳，腳之間沒有橫桿（照片 #2545、#2570 黑色、#6264、#6312 黃色）。mat：顏色材質名。"""

    seat_h: float = 0.46
    width: float = 0.34
    skirt: float = 0.07
    splay: float = 0.05  # 腳底比座面角往外多少
    mat: str = "kuaStool_yellow"

    def parts(self) -> list[Part]:
        h, w, M = self.seat_h, self.width, self.mat
        r = 0.025  # 座面圓角：中間一塊加兩條長邊壓低一點
        out: list[Part] = [
            (M, bx(-w / 2 + r, w / 2 - r, h - 0.012, h, -w / 2 + r, w / 2 - r)),
            (M, bx(-w / 2, w / 2, h - 0.03, h - 0.008, -w / 2, w / 2)),
            (M, bx(-w / 2 + 0.008, w / 2 - 0.008, h - 0.012, h - 0.004, -w / 2 + 0.008, w / 2 - 0.008)),
            ("kuaStool_slot", bx(-0.05, 0.05, h - 0.002, h + 0.001, -0.012, 0.012)),
        ]
        s, e = self.skirt, 0.006
        for k in (-1, 1):  # 裙邊
            out.append((M, bx(-w / 2, w / 2, h - s, h - 0.02, k * w / 2 - (e if k > 0 else 0), k * w / 2 + (0 if k > 0 else e))))
            out.append((M, bx(k * w / 2 - (e if k > 0 else 0), k * w / 2 + (0 if k > 0 else e), h - s, h - 0.02, -w / 2, w / 2)))
        a, f = w / 2, w / 2 + self.splay
        for sx in (-1, 1):
            for sz in (-1, 1):  # 折板腳：上面 6 cm 的 L 形、到地面縮成 2.5 cm
                top = [(sx * a, h - s, sz * a), (sx * (a - 0.06), h - s, sz * a), (sx * a, h - s, sz * (a - 0.06)),
                       (sx * (a - 0.012), h - s, sz * (a - 0.012))]
                bot = [(sx * f, 0.01, sz * f), (sx * (f - 0.025), 0.01, sz * f), (sx * f, 0.01, sz * (f - 0.025)),
                       (sx * (f - 0.008), 0.01, sz * (f - 0.008))]
                out.append((M, hull(top + bot)))
                out.append(("black_metal", box([sx * (f - 0.008), 0.006, sz * (f - 0.008)], [0.02, 0.012, 0.02])))  # 腳套
        return out
