"""跨域教室左上的大型雷射切割機（TALASER 1490-130W）＋接到窗戶上緣的兩條灰色伸縮排風管（照片 #4980、#2712、#5028、#5280、#5124、#4932）。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def _tube(points, r: float, corner: float, mat: str, rib: str, rib_step: float) -> list[Part]:
    """沿折線掃一條圓管：轉角用二次貝茲曲線圓過去，直段每 rib_step 加一圈稍粗的環（伸縮管的皺褶）。"""
    pts = [np.asarray(p, float) for p in points]
    path = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        d1, d2 = (b - a) / np.linalg.norm(b - a), (c - b) / np.linalg.norm(c - b)
        s, e = b - d1 * corner, b + d2 * corner
        path += [(1 - t) ** 2 * s + 2 * (1 - t) * t * b + t**2 * e for t in np.linspace(0, 1, 5)]
    path.append(pts[-1])
    out: list[Part] = []
    for p, q in zip(path, path[1:]):
        L = np.linalg.norm(q - p)
        if L < 1e-4:
            continue
        out.append((mat, cylinder(p, q, r, 8)))
        d = (q - p) / L
        for t in np.arange(rib_step / 2, L, rib_step):
            c = p + d * t
            out.append((rib, cylinder(c - d * 0.012, c + d * 0.012, r * 1.13, 8)))
    for p in path[1:-1]:  # 接縫補球，轉角不露縫
        out.append((mat, trimesh.creation.icosphere(0, r).apply_translation(p)))
    return out


@dataclass
class KuaLaserBig:
    """大型雷射切割機：黑色機身、兩端是到頂的黑色立柱（北端＝本地 +x 有白色控制面板），中間是煙色玻璃上蓋（正面＋頂面），
    蓋子與下櫃接縫一條紅色鋁條，下櫃兩扇門、門鎖，兩端側板是白色（南側板有 A 字線條），腳下有輪子；
    頂面後緣擺了一片黑板、一個木頭圓環（照片 #4980、#2712、#5028、#5280、#5364）。
    排風管：兩條灰色伸縮管從北端面靠後低處出來，沿地面斜著往窗戶，貼著窗牆往上，最後彎進窗戶上緣（照片 #4932、#4944、#5124、#5280）。
    正面（+z）朝房間，本地 +x 是北端（靠窗）。"""

    length: float = 1.95  # x
    depth: float = 1.45  # z
    height: float = 1.08
    base: float = 0.07  # 機身底離地（輪子）
    seam_y: float = 0.88  # 紅條／上蓋與下櫃的接縫
    tower_s: float = 0.25  # 南端立柱寬
    tower_n: float = 0.25  # 北端控制立柱寬
    # 排風管（機器座標）
    duct_r: float = 0.08
    duct_z: tuple = (-0.04, 0.15)  # 直管位置（照片 #5124、#4980：窗戶左緣旁）
    duct_exit_z: tuple = (-0.45, -0.27)  # 從北端面靠後出來
    duct_wall_x: float = 2.08  # 窗牆離機器中心
    duct_top_y: float = 2.30
    duct_off: float = 0.10  # 直管離窗牆
    ring: bool = True  # 頂面上的木頭圓環
    photo: tuple = ()  # 改用照片方塊貼的貼紙（不畫色塊）：plate 名牌、stower 南立柱 logo、ntower 北立柱警告貼紙、lid 上蓋玻璃下緣貼紙
    rear: float = 0.20  # 上蓋後緣不透明的黑色段（玻璃頂面從這裡到前緣）

    def parts(self) -> list[Part]:
        L, D, H, b, sy = self.length, self.depth, self.height, self.base, self.seam_y
        x0, x1 = -L / 2, L / 2
        fz = D / 2
        out: list[Part] = []
        body, side, red, smoke, seam, knob = ("kuaLaserBig_body", "kuaLaserBig_side", "kuaLaserBig_red",
                                              "kuaLaserBig_smoke", "kuaLaserBig_seam", "kuaLaserBig_knob")
        # 下櫃＋兩端立柱
        out.append((body, box([0, (b + sy) / 2, 0], [L - 0.02, sy - b, D])))
        xs1, xn0 = x0 + self.tower_s, x1 - self.tower_n
        out.append((body, box([(x0 + xs1) / 2, (b + H) / 2, 0], [self.tower_s - 0.02, H - b, D])))
        out.append((body, box([(xn0 + x1) / 2, (b + H) / 2, 0], [self.tower_n - 0.02, H - b, D])))
        out.append((body, box([0, b / 2, 0], [L - 0.2, b, D - 0.2])))  # 內縮的底座
        # 上蓋：中空，後緣一段黑色、前緣上下黑框，正面＋頂面半透明煙色玻璃；裡面看得到蜂巢台、兩側 Y 軌、橫樑與雷射頭
        lw, lx = xn0 - xs1, (xs1 + xn0) / 2
        zr = -D / 2 + self.rear
        out.append((body, box([lx, (sy + H) / 2, (-D / 2 + zr) / 2], [lw, H - sy, self.rear])))
        out.append((body, box([lx, H - 0.015, fz - 0.025], [lw, 0.03, 0.05])))  # 前緣上框
        out.append((body, box([lx, sy + 0.015, fz - 0.025], [lw, 0.03, 0.05])))  # 前緣下框
        out.append((smoke, box([lx, (sy + H) / 2, fz - 0.02], [lw, H - sy - 0.06, 0.004])))
        out.append((smoke, box([lx, H - 0.002, (zr + fz - 0.05) / 2], [lw, 0.004, fz - 0.05 - zr])))
        bz0, bz1 = zr + 0.05, fz - 0.10
        out.append(("kuaLaserBig_bed", box([lx, sy + 0.015, (bz0 + bz1) / 2], [lw - 0.12, 0.03, bz1 - bz0])))
        for x in np.linspace(xs1 + 0.06, xn0 - 0.06, 9)[1:-1]:  # 蜂巢台的支撐條
            out.append((seam, box([x, sy + 0.031, (bz0 + bz1) / 2], [0.006, 0.002, bz1 - bz0])))
        ry = H - 0.07
        for x in (xs1 + 0.03, xn0 - 0.03):  # Y 軌
            out.append(("kuaLaserBig_rail", box([x, ry, (zr + fz) / 2 - 0.02], [0.04, 0.04, fz - zr - 0.08])))
        gz = 0.10
        out.append(("kuaLaserBig_rail", box([lx, ry - 0.01, gz], [lw - 0.04, 0.05, 0.06])))  # X 橫樑
        hx = lx - 0.15
        out.append(("kuaLaserBig_head", box([hx, ry - 0.06, gz + 0.045], [0.07, 0.10, 0.05])))  # 雷射頭
        out.append(("kuaLaserBig_knob", cylinder([hx, ry - 0.11, gz + 0.045], [hx, ry - 0.16, gz + 0.045], 0.012, 10)))  # 噴嘴
        # 紅色鋁條：接縫處、凸出正面
        out.append((red, box([(xs1 + xn0) / 2, sy, fz + 0.01], [lw + 0.02, 0.035, 0.03])))
        out.append((seam, box([(xs1 + xn0) / 2, sy, fz + 0.026], [lw + 0.02, 0.008, 0.002])))  # 鋁條中間的溝
        # 下櫃正面：兩扇門的縫、門鎖、立柱與中段的縫
        for x in (xs1, xn0, (xs1 + xn0) / 2):
            out.append((seam, box([x, (b + sy) / 2, fz + 0.001], [0.006, sy - b - 0.04, 0.002])))
        out.append((seam, box([(xs1 + xn0) / 2, b + 0.03, fz + 0.001], [lw, 0.006, 0.002])))
        for x in (xs1 + 0.12, (xs1 + xn0) / 2 + 0.12):
            out.append((knob, cylinder([x, 0.62, fz], [x, 0.62, fz + 0.012], 0.016, 12)))
        for x in (xs1 + 0.06, xn0 - 0.06):  # 門鉸鏈旁的小把手
            out.append((knob, box([x, 0.30, fz + 0.006], [0.014, 0.05, 0.012])))
        # 貼紙色塊（photo 裡列的改由清單的照片方塊貼，這裡不畫）：下櫃名牌、南立柱 logo＋黃貼紙、北立柱警告貼紙、上蓋玻璃下緣的警告貼紙
        fd = fz + 0.003
        if "plate" not in self.photo:
            out.append(("kuaLaserBig_plate", box([0.12, 0.78, fd], [0.44, 0.11, 0.004])))
            out.append(("kuaLaserBig_text", box([0.12, 0.80, fd + 0.002], [0.36, 0.025, 0.002])))
            out.append(("kuaLaserBig_text", box([0.12, 0.758, fd + 0.002], [0.22, 0.016, 0.002])))
        sx_c, nx_c = (x0 + xs1) / 2, (xn0 + x1) / 2
        if "stower" not in self.photo:
            out.append(("kuaLaserBig_text", box([sx_c - 0.02, 0.80, fd], [0.15, 0.05, 0.004])))
            out.append(("kuaLaserBig_btnY", box([sx_c + 0.07, 0.72, fd], [0.07, 0.04, 0.004])))
        if "ntower" not in self.photo:
            out.append(("kuaLaserBig_sticker", box([nx_c, 0.83, fd], [0.19, 0.25, 0.004])))
            out.append(("kuaLaserBig_red", box([nx_c, 0.945, fd + 0.001], [0.19, 0.025, 0.004])))
        if "lid" not in self.photo:
            out.append(("kuaLaserBig_btnY", box([xn0 - 0.30, 0.935, fz - 0.015], [0.18, 0.045, 0.004])))
            out.append(("kuaLaserBig_sticker", box([xn0 - 0.11, 0.93, fz - 0.015], [0.13, 0.05, 0.004])))
        # 兩端白色側板（正面留一條黑色包邊）
        for sx in (-1, 1):
            out.append((side, box([sx * (L / 2 + 0.005), (b + H - 0.02) / 2, -0.02], [0.012, H - b - 0.02, D - 0.04])))
        # 南側板的 A 字線條＋圓形旋鈕
        ox = x0 - 0.012
        for (z0, y0), (z1, y1) in (((-0.45, b + 0.03), (0.05, H - 0.06)), ((0.05, H - 0.06), (0.42, b + 0.03)), ((0.05, H - 0.06), (0.12, b + 0.03))):
            mid, ln = np.array([ox, (y0 + y1) / 2, (z0 + z1) / 2]), np.hypot(z1 - z0, y1 - y0)
            ln_m = box([0, 0, 0], [0.003, ln, 0.012])
            ln_m.apply_transform(trimesh.transformations.rotation_matrix(np.arctan2(z1 - z0, y1 - y0), [1, 0, 0]))
            out.append((seam, ln_m.apply_translation(mid)))
        out.append((knob, cylinder([ox + 0.008, 0.55, 0.30], [ox - 0.004, 0.55, 0.30], 0.035, 14)))
        # 北端控制立柱頂面：白色面板、螢幕、彩色按鍵
        cx, cz = (xn0 + x1) / 2, fz - 0.16
        out.append(("kuaLaserBig_panel", box([cx, H + 0.006, cz], [0.17, 0.012, 0.26])))
        out.append(("kuaLaserBig_screen", box([cx - 0.02, H + 0.013, cz + 0.035], [0.10, 0.003, 0.13])))
        for i, col in enumerate(("kuaLaserBig_btnY", "kuaLaserBig_btnG", "kuaLaserBig_btnB", "kuaLaserBig_btnR")):
            out.append((col, box([cx + 0.055, H + 0.015, cz + 0.08 - i * 0.045], [0.03, 0.008, 0.03])))
        out.append(("kuaLaserBig_btnY", box([cx, H + 0.002, cz - 0.17], [0.14, 0.004, 0.05])))  # 面板後面的橘黃貼紙
        out.append(("kuaLaserBig_red", cylinder([cx, H, cz - 0.11], [cx, H + 0.03, cz - 0.11], 0.02, 12)))  # 急停鈕
        # 頂面後緣的黑板（往北凸出機身）、木頭圓環
        out.append((body, box([0.06, H + 0.008, -D / 2 + 0.10], [L + 0.12, 0.012, 0.15])))
        if self.ring:
            r = trimesh.creation.annulus(0.17, 0.27, height=0.006, sections=32)
            r.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
            out.append(("kuaLaserBig_wood", r.apply_translation([-0.36, H + 0.004, -0.10])))
        # 輪子
        for x in (x0 + 0.12, 0.0, x1 - 0.12):
            for z in (-D / 2 + 0.12, D / 2 - 0.12):
                out.append(("black_metal", cylinder([x, 0.035, z - 0.012], [x, 0.035, z + 0.012], 0.035, 12)))
        # 排風管：北端面靠後低處出來 → 沿地面斜著往窗 → 貼窗牆往上 → 彎進窗戶上緣
        r = self.duct_r
        for ze, z in zip(self.duct_exit_z, self.duct_z):
            xv = self.duct_wall_x - self.duct_off
            pts = [[x1 - 0.02, 0.30, ze], [x1 + 0.30, 0.30, ze], [x1 + 0.50, r + 0.005, ze],
                   [xv, r + 0.005, z], [xv, self.duct_top_y, z], [self.duct_wall_x + 0.02, self.duct_top_y, z]]
            out += _tube(pts, r, 0.12, "kuaLaserBig_duct", "kuaLaserBig_ductRib", 0.14)
        return out
