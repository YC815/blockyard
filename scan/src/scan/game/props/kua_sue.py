"""跨域窗邊的 SUE 6040-80W 黃色雷射切割機，和它左邊（靠大雷切機那側）收起來的折疊推車。
原點在物件正下方地面、正面朝 +z、單位公尺。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def bx(x0, x1, y0, y1, z0, z1) -> trimesh.Trimesh:
    """用範圍寫的長方體（比 center/size 好對照片量的邊界）。"""
    return box([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], [x1 - x0, y1 - y0, z1 - z0])


@dataclass
class KuaSueLaser:
    """SUE 6040-80W 雷射切割機（照片 #5154 正面、#5124 斜前、#4212 右側、#5184 頂蓋）：
    黑色骨架＋黃色面板；上半是可掀的黃色上蓋（正面一排通風孔、銀色把手、上緣圓角），下半是印字的黃色前板，
    底下黑色底座＋抽屜，再下面黑色支架與四個輪子。右側一條黑色控制柱（螢幕、按鍵、急停，正面用照片貼）。
    頂蓋後段是黑色雷射管罩，上面放筆電；右上放一座木製彈珠台模型。"""

    width: float = 1.09  # 含控制柱
    depth: float = 0.72
    height: float = 0.99  # 頂蓋頂面
    column: float = 0.27  # 右側控制柱寬
    base_y: float = 0.42  # 機身底（支架頂）
    lid_y: float = 0.745  # 上蓋下緣
    laptop: bool = True
    marble_run: bool = True

    def parts(self) -> list[Part]:
        W, D, H = self.width, self.depth, self.height
        xl, xr = -W / 2, W / 2
        xc = xr - self.column  # 機身／控制柱分界
        zf, zb = D / 2, -D / 2
        y0, yl = self.base_y, self.lid_y
        Y, K, S = "kuaSue_yellow", "kuaSue_black", "kuaSue_steel"
        out: list[Part] = []

        # 黑色骨架（整個機身＋控制柱），黃色面板貼在外面、留出黑邊
        out.append((K, bx(xl, xr, y0, H - 0.01, zb, zf)))
        e = 0.03  # 黑邊寬
        # 下半前板（印字那塊，照片方塊另外貼字）
        out.append((Y, bx(xl + 0.055, xc - 0.045, y0 + 0.08, yl - 0.02, zf, zf + 0.008)))
        # 上蓋：正面、上緣圓角、頂面
        r = 0.04
        out.append((Y, bx(xl + 0.055, xc - 0.045, yl, H - r, zf, zf + 0.012)))
        out.append((Y, cylinder([xl + 0.055, H - r, zf + 0.012 - r], [xc - 0.045, H - r, zf + 0.012 - r], r, 16)))
        out.append((Y, bx(xl + 0.055, xc - 0.045, H - 0.015, H, -0.20, zf + 0.012 - r)))
        # 上蓋側面（左）＋機身兩側黃板（右側一路到控制柱頂）
        out.append((Y, bx(xl - 0.008, xl, yl, H - 0.01, -0.20 + e, zf - e)))
        out.append((Y, bx(xl - 0.008, xl, y0 + 0.08, yl - 0.02, zb + e, zf - e)))
        out.append((Y, bx(xr, xr + 0.008, y0 + 0.08, H - 0.03, zb + e, zf - e)))
        # 右側面後段的圓形散熱孔（#4212）
        out.append((K, cylinder([xr + 0.008, 0.80, -0.22], [xr + 0.012, 0.80, -0.22], 0.045, 16)))
        # 上蓋正面：一排通風孔（左 8、右 10）、銀色把手、兩角小黑窗
        vy = yl + 0.135
        for x in np.linspace(xl + 0.12, xl + 0.33, 8):
            out.append((K, bx(x - 0.007, x + 0.007, vy - 0.007, vy + 0.007, zf + 0.012, zf + 0.014)))
        for x in np.linspace(xl + 0.47, xc - 0.10, 10):
            out.append((K, bx(x - 0.007, x + 0.007, vy + 0.008, vy + 0.022, zf + 0.012, zf + 0.014)))
        hx, hy = -0.09, yl + 0.105
        out.append((S, cylinder([hx - 0.055, hy, zf + 0.045], [hx + 0.055, hy, zf + 0.045], 0.007, 8)))
        for sx in (-1, 1):
            out.append((S, bx(hx + sx * 0.055 - 0.006, hx + sx * 0.055 + 0.006, hy - 0.02, hy + 0.007, zf + 0.012, zf + 0.045)))
        for x in (xl + 0.09, xc - 0.10):
            out.append((K, bx(x - 0.02, x + 0.02, yl + 0.02, yl + 0.04, zf + 0.012, zf + 0.015)))
        # 頂蓋後段：黑色雷射管罩
        out.append((K, bx(xl, xc, H - 0.01, H + 0.015, zb, -0.20)))
        # 底座抽屜＋把手
        out.append((K, bx(-0.30, 0.03, y0 + 0.005, y0 + 0.05, zf, zf + 0.01)))
        out.append((S, cylinder([-0.18, y0 + 0.03, zf + 0.03], [-0.09, y0 + 0.03, zf + 0.03], 0.006, 8)))
        # 支架：四支方腳＋腳間橫桿＋輪子
        for x in (xl + 0.06, xr - 0.06):
            for z in (zb + 0.06, zf - 0.08):
                out.append((K, bx(x - 0.025, x + 0.025, 0.075, y0, z - 0.025, z + 0.025)))
                out.append((K, cylinder([x - 0.015, 0.035, z], [x + 0.015, 0.035, z], 0.035, 12)))
                out.append((S, bx(x - 0.02, x + 0.02, 0.06, 0.08, z - 0.02, z + 0.02)))
        for z in (zb + 0.06, zf - 0.08):
            out.append((K, bx(xl + 0.06, xr - 0.06, 0.12, 0.15, z - 0.015, z + 0.015)))
        for x in (xl + 0.06, xr - 0.06):
            out.append((K, bx(x - 0.015, x + 0.015, 0.12, 0.15, zb + 0.06, zf - 0.08)))
        # 頂上的筆電（#5154 左後）
        if self.laptop:
            lx, lz, ly = xl + 0.19, -0.30, H + 0.015
            out.append(("kuaSue_laptop", bx(lx - 0.17, lx + 0.17, ly, ly + 0.02, lz - 0.06, lz + 0.17)))
            scr = bx(-0.17, 0.17, 0, 0.23, -0.006, 0.006)
            T = trimesh.transformations.rotation_matrix(-0.25, [1, 0, 0])
            T[:3, 3] = [lx, ly + 0.02, lz - 0.06]
            scr.apply_transform(T)
            out.append(("kuaSue_laptop", scr))
        # 右上的木製彈珠台模型（#5154）：底板、兩個大齒輪圓盤、幾根柱子
        if self.marble_run:
            mx, mz, my = xc + 0.03, 0.02, H
            out.append(("kuaSue_wood", bx(mx - 0.16, mx + 0.16, my, my + 0.015, mz - 0.11, mz + 0.11)))
            for dx, rr in ((-0.06, 0.09), (0.08, 0.10)):
                c = [mx + dx, my + 0.015 + rr + 0.03, mz]
                out.append(("kuaSue_wood", cylinder([c[0], c[1], c[2] - 0.01], [c[0], c[1], c[2] + 0.01], rr, 20)))
                out.append(("kuaSue_wood", cylinder([c[0], c[1], c[2] - 0.05], [c[0], c[1], c[2] + 0.05], 0.012, 8)))
            for dx in (-0.14, 0.0, 0.14):
                for dz in (-0.08, 0.08):
                    out.append(("kuaSue_wood", bx(mx + dx - 0.008, mx + dx + 0.008, my, my + 0.18, mz + dz - 0.008, mz + dz + 0.008)))
        return out


@dataclass
class KuaSueCart:
    """收起來的折疊推車（照片 #5184、#5230，地面格點對過輪子位置）：後段兩片淺灰色洞洞板疊在一起直立，
    前面一對黑色大輪，黑色管架從前輪斜上到頂端的黑色泡棉握把；右側（往 SUE 那邊）靠著一片白板。正面（輪子那側）朝 +z。"""

    width: float = 0.56  # 洞洞板寬（x）
    height: float = 1.0  # 握把高
    panel_h: float = 0.70

    def parts(self) -> list[Part]:
        w, H = self.width, self.height
        P, K = "kuaSue_cartPanel", "kuaSue_black"
        out: list[Part] = []
        y0, y1 = 0.15, 0.15 + self.panel_h
        zp = -0.20  # 洞洞板位置
        for z in (zp - 0.04, zp):
            out.append((P, bx(-w / 2, w / 2, y0, y1, z - 0.015, z + 0.015)))
        for y in np.linspace(y0 + 0.08, y1 - 0.08, 6):  # 前面那片的方孔（薄黑片）
            for x in np.linspace(-w / 2 + 0.07, w / 2 - 0.07, 7):
                out.append((K, bx(x - 0.022, x + 0.022, y - 0.022, y + 0.022, zp + 0.015, zp + 0.017)))
        zw, zt = 0.28, -0.12  # 前輪、握把的 z
        for sx in (-1, 1):
            x = sx * (w / 2 - 0.02)
            out.append((K, cylinder([x, 0.09, zw], [x, H - 0.03, zt], 0.013)))  # 斜管：前輪→握把
            out.append((K, cylinder([x, 0.09, zw], [x, 0.09, zp - 0.05], 0.012)))  # 底管
            out.append((K, cylinder([x, y0, zp - 0.06], [x, y1, zp - 0.06], 0.012)))  # 洞洞板後的直管
            out.append((K, cylinder([x + sx * 0.01, 0.09, zw], [x + sx * 0.06, 0.09, zw], 0.09, 16)))  # 前輪
            out.append((K, cylinder([x, 0.04, zp - 0.04], [x + sx * 0.03, 0.04, zp - 0.04], 0.04, 12)))  # 後小輪
        out.append((K, cylinder([-w / 2, 0.30, zw - 0.10], [w / 2, 0.30, zw - 0.10], 0.012)))
        out.append((K, cylinder([-w / 2, y1, zp + 0.03], [w / 2, y1, zp + 0.03], 0.012)))
        out.append((K, cylinder([-w / 2 + 0.03, H, zt], [w / 2 - 0.03, H, zt], 0.03, 14)))  # 泡棉握把
        # 右側靠著的白板（沿 z 方向直立）
        out.append(("kuaSue_board", bx(w / 2 + 0.03, w / 2 + 0.06, 0.02, 0.98, -0.50, 0.10)))
        return out
