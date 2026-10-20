"""跨域玻璃隔間小房間裡的設備：壓克力罩 CNC 工作站、木工車床、電腦主機、螢幕、工業扇、紙箱。
原點在物件正下方地面、正面朝 +z、單位公尺；放在檯面上的物件用 y0 把底部抬到檯面高度。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def _ring(center, r: float, tube: float, axis: str = "z", n: int = 20, sections: int = 6) -> list[trimesh.Trimesh]:
    """細管圓圈（風扇護網、底座圈）：n 段圓柱接成。axis：圓圈的法向量。"""
    c = np.asarray(center, float)
    out = []
    for i in range(n):
        a0, a1 = 2 * np.pi * i / n, 2 * np.pi * (i + 1) / n
        if axis == "z":
            p0, p1 = c + [r * np.cos(a0), r * np.sin(a0), 0], c + [r * np.cos(a1), r * np.sin(a1), 0]
        else:  # y：平躺
            p0, p1 = c + [r * np.cos(a0), 0, r * np.sin(a0)], c + [r * np.cos(a1), 0, r * np.sin(a1)]
        out.append(cylinder(p0, p1, tube, sections))
    return out


def _disc_z(center, r: float, t: float, sections: int = 24) -> trimesh.Trimesh:
    """法向量沿 z 的薄圓片（貼在 +z 正面的急停鈕底板、logo）。"""
    c = np.asarray(center, float)
    return cylinder(c - [0, 0, t / 2], c + [0, 0, t / 2], r, sections)


def _cyl_x(x0: float, x1: float, y: float, z: float, r: float, sections: int = 20) -> trimesh.Trimesh:
    return cylinder([x0, y, z], [x1, y, z], r, sections)


@dataclass
class KuaGlassCnc:
    """壓克力罩 CNC 工作站（照片 #3108、#3036、#3084）：黑色方管金屬桌（銀灰桌面、中層板上白色控制箱＋黃底紅色急停鈕、
    底層板放木板），桌上鋁框透明壓克力罩，罩裡 BRAVOPRODIGY 小型 CNC：銀色機座（正面黑色名牌）、黑色龍門外殼、
    龍門頂紅邊、Z 軸黑色面板＋白色圓 logo；罩頂放一個扁紙箱、一個木盒。正面朝 +z。"""

    table_w: float = 0.74
    table_d: float = 0.62
    table_h: float = 0.88
    enc_w: float = 0.82
    enc_d: float = 0.64
    enc_h: float = 0.62

    def parts(self) -> list[Part]:
        w, d, h = self.table_w, self.table_d, self.table_h
        out: list[Part] = [("kuaGlass_tabletop", box([0, h - 0.015, 0], [w, 0.03, d]))]
        g = 0.04
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append(("black_metal", box([sx * (w / 2 - g / 2), (h - 0.03) / 2, sz * (d / 2 - g / 2)], [g, h - 0.03, g])))
        for y in (h - 0.06, 0.40, 0.10):  # 桌面下框、中層、底層的方管框
            for sz in (-1, 1):
                out.append(("black_metal", box([0, y, sz * (d / 2 - g / 2)], [w - 2 * g, 0.04, g])))
            for sx in (-1, 1):
                out.append(("black_metal", box([sx * (w / 2 - g / 2), y, 0], [g, 0.04, d - 2 * g])))
        out.append(("black_metal", box([0, 0.425, 0], [w - 2 * g, 0.01, d - 2 * g])))  # 中層板
        out.append(("black_metal", box([0, 0.125, 0], [w - 2 * g, 0.01, d - 2 * g])))  # 底層板
        # 白色控制箱（左側）＋急停鈕
        cx, cs = -w / 2 + 0.22, 0.36
        out.append(("kuaGlass_ctrl", box([cx, 0.43 + cs / 2, 0.02], [cs, cs, 0.44])))
        fz = 0.02 + 0.22
        out.append(("kuaGlass_yellow", _disc_z([cx, 0.43 + cs * 0.55, fz + 0.003], 0.055, 0.006)))
        out.append(("kuaGlass_red", _disc_z([cx, 0.43 + cs * 0.55, fz + 0.02], 0.025, 0.03)))
        # 底層的木板
        out.append(("kuaGlass_wood", box([0.08, 0.15, 0.05], [0.5, 0.04, 0.4])))

        # 壓克力罩：鋁框 12 根＋五面壓克力
        ew, ed, eh, y0 = self.enc_w, self.enc_d, self.enc_h, h
        a = 0.02
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append(("kuaGlass_alu", box([sx * (ew / 2 - a / 2), y0 + eh / 2, sz * (ed / 2 - a / 2)], [a, eh, a])))
        for y in (y0 + a / 2, y0 + eh - a / 2):
            for sz in (-1, 1):
                out.append(("kuaGlass_alu", box([0, y, sz * (ed / 2 - a / 2)], [ew, a, a])))
            for sx in (-1, 1):
                out.append(("kuaGlass_alu", box([sx * (ew / 2 - a / 2), y, 0], [a, a, ed])))
        out.append(("kuaGlass_acrylic", box([0, y0 + eh / 2, ed / 2 - 0.004], [ew - 2 * a, eh - 2 * a, 0.006])))
        out.append(("kuaGlass_acrylic", box([0, y0 + eh / 2, -ed / 2 + 0.004], [ew - 2 * a, eh - 2 * a, 0.006])))
        for sx in (-1, 1):
            out.append(("kuaGlass_acrylic", box([sx * (ew / 2 - 0.004), y0 + eh / 2, 0], [0.006, eh - 2 * a, ed - 2 * a])))
        out.append(("kuaGlass_acrylic", box([0, y0 + eh - 0.004, 0], [ew - 2 * a, 0.006, ed - 2 * a])))

        # 罩裡的 CNC
        bw, bd, bh = 0.56, 0.42, 0.11
        out.append(("kuaGlass_alu", box([0, y0 + bh / 2, 0.04], [bw, bh, bd])))
        out.append(("black_metal", box([0, y0 + bh * 0.5, 0.04 + bd / 2 + 0.003], [0.42, 0.045, 0.006])))  # 名牌
        out.append(("kuaGlass_alu", box([0, y0 + bh + 0.01, 0.06], [0.44, 0.02, 0.30])))  # T 槽床台
        gy0, gh = y0 + bh, 0.40
        for sx in (-1, 1):  # 龍門側板
            out.append(("black_metal", box([sx * (bw / 2 - 0.025), gy0 + gh / 2, -0.07], [0.05, gh, 0.2])))
        out.append(("black_metal", box([0, gy0 + gh - 0.12, -0.07], [bw, 0.24, 0.2])))  # 龍門黑色外殼
        out.append(("kuaGlass_red", box([0, gy0 + gh + 0.005, -0.07], [bw, 0.01, 0.2])))
        out.append(("black_metal", box([0, gy0 + gh - 0.16, 0.045], [0.18, 0.2, 0.03])))  # Z 軸面板
        out.append(("kuaGlass_ctrl", _disc_z([0, gy0 + gh - 0.1, 0.062], 0.035, 0.004)))
        out.append(("kuaGlass_alu", cylinder([0, gy0 + gh - 0.26, 0.04], [0, gy0 + 0.07, 0.04], 0.022)))  # 主軸
        for sx in (-1, 1):  # 床台上的黑色夾具
            out.append(("black_metal", box([sx * 0.15, gy0 + 0.04, 0.16], [0.05, 0.04, 0.04])))

        # 罩頂的紙箱、木盒
        top = y0 + eh
        out.append(("kuaGlass_cardboard", box([-0.12, top + 0.035, 0.0], [0.32, 0.07, 0.26])))
        out.append(("kuaGlass_woodbox", box([0.2, top + 0.055, -0.04], [0.24, 0.11, 0.18])))
        out.append(("kuaGlass_alu", box([0.2, top + 0.075, 0.052], [0.04, 0.03, 0.006])))  # 木盒扣
        return out


@dataclass
class KuaGlassLathe:
    """WEIM WT-348 小型木工車床（照片 #3300、#3876、#3888、#3238、#3824）：深灰箱形床身（頂面兩條導軌、正面黃色「達哥 Wood Machine」
    貼紙、右端白色型號牌）、橘色主軸箱（正面黃色 WEIM 貼紙＋白色規格牌、外側橘心銀圈手輪、內側銀色大夾頭）、橘色刀座＋黑色長 T 型刀架
    ＋銀色鎖緊把手、橘色 L 形尾座（斜腳、頂上橫筒、銀色套筒＋黑色頂尖、尾端銀色手輪）、尾座後方一塊淺色木料。
    床身沿 x，主軸箱在 −x，操作面朝 +z。比例照 #3300 正面量：床身長 0.75、高 0.11，主軸中心高出床面 0.12。"""

    y0: float = 0.88
    length: float = 0.75  # 床身長

    def parts(self) -> list[Part]:
        b, L = self.y0, self.length
        x0 = -L / 2
        out: list[Part] = []
        bh, bd = 0.11, 0.15
        out.append(("kuaGlass_bed", box([0, b + bh / 2, 0], [L, bh, bd])))
        for z in (-0.035, 0.035):  # 導軌
            out.append(("kuaGlass_bed", box([0.04, b + bh + 0.006, z], [L - 0.08, 0.012, 0.03])))
        out.append(("kuaGlass_yellow", box([0.06, b + 0.055, bd / 2 + 0.002], [0.16, 0.045, 0.003])))
        out.append(("kuaGlass_yellow", box([x0 + 0.08, b + 0.07, bd / 2 + 0.002], [0.08, 0.03, 0.003])))
        out.append(("kuaGlass_label", box([L / 2 - 0.06, b + 0.085, bd / 2 + 0.002], [0.09, 0.03, 0.003])))
        top = b + bh + 0.012
        ax = top + 0.12  # 主軸中心高
        # 主軸箱
        hx = x0 + 0.075
        out.append(("kuaGlass_orange", box([hx, top + 0.095, -0.005], [0.15, 0.19, 0.16])))
        out.append(("kuaGlass_yellow", box([hx - 0.005, top + 0.135, 0.077], [0.1, 0.04, 0.004])))
        out.append(("kuaGlass_label", box([hx - 0.005, top + 0.065, 0.077], [0.1, 0.07, 0.004])))
        out.append(("kuaGlass_steel", _cyl_x(hx + 0.075, hx + 0.095, ax, 0, 0.022)))  # 主軸頭
        out.append(("kuaGlass_steel", _cyl_x(hx + 0.095, hx + 0.17, ax, 0, 0.048)))  # 夾頭
        out.append(("kuaGlass_bed", _cyl_x(hx + 0.12, hx + 0.125, ax, 0, 0.049)))
        out.append(("kuaGlass_steel", _cyl_x(hx - 0.11, hx - 0.085, ax, 0, 0.055)))  # 外側手輪
        out.append(("kuaGlass_orange", _cyl_x(hx - 0.113, hx - 0.075, ax, 0, 0.025)))
        # 刀座＋T 型刀架
        tx = x0 + 0.27
        out.append(("kuaGlass_orange", box([tx, top + 0.03, 0.03], [0.08, 0.06, 0.12])))
        out.append(("kuaGlass_orange", box([tx, top + 0.075, 0.06], [0.05, 0.06, 0.04])))
        out.append(("black_metal", box([tx - 0.02, top + 0.11, 0.055], [0.2, 0.025, 0.02])))
        out.append(("kuaGlass_steel", cylinder([tx, top + 0.02, 0.09], [tx - 0.05, top - 0.03, 0.12], 0.005, 6)))
        # 尾座：斜腳＋橫筒
        sx_ = x0 + 0.44
        leg = box([0, 0, 0], [0.07, 0.13, 0.08])
        leg.apply_transform(trimesh.transformations.rotation_matrix(-0.35, [0, 0, 1]))
        leg.apply_translation([sx_, top + 0.06, 0])
        out.append(("kuaGlass_orange", leg))
        out.append(("kuaGlass_orange", box([sx_, top + 0.012, 0], [0.12, 0.025, 0.1])))
        out.append(("kuaGlass_orange", _cyl_x(sx_ - 0.02, sx_ + 0.12, ax, 0, 0.026, 16)))
        out.append(("kuaGlass_steel", _cyl_x(sx_ - 0.07, sx_ - 0.02, ax, 0, 0.014, 12)))  # 套筒
        out.append(("black_metal", _cyl_x(sx_ - 0.09, sx_ - 0.07, ax, 0, 0.012, 12)))  # 頂尖
        out.append(("kuaGlass_steel", _cyl_x(sx_ + 0.12, sx_ + 0.15, ax, 0, 0.01, 8)))
        out.append(("kuaGlass_steel", _cyl_x(sx_ + 0.15, sx_ + 0.165, ax, 0, 0.04)))  # 尾端手輪
        out.append(("kuaGlass_steel", cylinder([sx_ + 0.04, ax + 0.02, 0], [sx_ + 0.06, ax + 0.06, 0.02], 0.004, 6)))
        # 尾座後方木料
        out.append(("kuaGlass_wood", box([x0 + 0.62, top + 0.065, -0.1], [0.16, 0.13, 0.08])))
        return out


@dataclass
class KuaGlassPC:
    """黑紅色電腦機殼（照片 #3888、#3876、#3950）：黑色機身，正面兩側紅色直條、右下紅色斜角飾板、黃色小貼紙。正面朝 +z。"""

    y0: float = 0.88
    width: float = 0.21
    height: float = 0.45
    depth: float = 0.45

    def parts(self) -> list[Part]:
        b, w, h, d = self.y0, self.width, self.height, self.depth
        out: list[Part] = [("kuaGlass_pc", box([0, b + h / 2, 0], [w, h, d]))]
        for sx in (-1, 1):
            out.append(("kuaGlass_red", box([sx * (w / 2 - 0.008), b + h / 2, d / 2 + 0.004], [0.016, h, 0.01])))
        wedge = box([0, 0, 0], [0.08, 0.025, 0.01])
        wedge.apply_transform(trimesh.transformations.rotation_matrix(0.6, [0, 0, 1]))
        wedge.apply_translation([w / 2 - 0.05, b + 0.06, d / 2 + 0.005])
        out.append(("kuaGlass_red", wedge))
        out.append(("kuaGlass_yellow", box([-0.02, b + 0.08, d / 2 + 0.006], [0.05, 0.025, 0.003])))
        out.append(("black_metal", box([0, b + h + 0.004, -0.05], [w * 0.8, 0.008, d * 0.5])))  # 頂部網孔
        return out


@dataclass
class KuaGlassMonitor:
    """黑色螢幕（照片 #3300、#3876、#3950）：薄面板、方形支架、圓底座，關機狀態。正面朝 +z。"""

    y0: float = 0.88
    width: float = 0.56
    height: float = 0.34

    def parts(self) -> list[Part]:
        b, w, h = self.y0, self.width, self.height
        cy = b + 0.11 + h / 2
        return [
            ("kuaGlass_pc", box([0, cy, 0], [w, h, 0.025])),
            ("kuaGlass_screen", box([0, cy, 0.0135], [w - 0.02, h - 0.02, 0.002])),
            ("kuaGlass_pc", box([0, cy - 0.02, -0.03], [0.18, 0.16, 0.03])),
            ("kuaGlass_pc", box([0, b + 0.07, -0.05], [0.05, 0.14, 0.025])),
            ("kuaGlass_pc", cylinder([0, b, -0.03], [0, b + 0.012, -0.03], 0.11, 20)),
        ]


@dataclass
class KuaGlassFan:
    """大型工業扇（照片 #3200、#3238、#3824、#3108）：黑色圓管底座圈、兩側支架、黑色鋼絲護網（前後圈＋同心圓＋放射線）、
    卡其色三片扇葉、後方黑色馬達。正面（出風）朝 +z。"""

    y0: float = 0.88
    radius: float = 0.26  # 護網半徑
    hub_h: float = 0.36  # 扇頭中心離底

    def parts(self) -> list[Part]:
        b, R, hc = self.y0, self.radius, self.y0 + self.hub_h
        out: list[Part] = []
        out += [("kuaGlass_fan", m) for m in _ring([0, b + 0.012, -0.04], R + 0.02, 0.012, "y", 20)]
        for sx in (-1, 1):
            out.append(("kuaGlass_fan", cylinder([sx * (R + 0.02), b + 0.012, -0.04], [sx * (R + 0.035), hc, 0], 0.012, 8)))
            out.append(("kuaGlass_fan", cylinder([sx * (R + 0.035), hc, 0], [sx * R, hc, 0], 0.015, 8)))
        rim = trimesh.creation.annulus(r_min=R - 0.008, r_max=R, height=0.12, sections=32)
        rim.apply_translation([0, hc, 0])
        out.append(("kuaGlass_fan", rim))
        for z, rings in ((0.06, (0.07, 0.13, 0.19, 0.235)), (-0.06, (0.12, 0.2))):
            out += [("kuaGlass_fan", m) for r in rings for m in _ring([0, hc, z], r, 0.003, "z", 16, 4)]
            for k in range(16):
                a = 2 * np.pi * k / 16
                out.append(("kuaGlass_fan", cylinder([0.04 * np.cos(a), hc + 0.04 * np.sin(a), z],
                                                     [R * np.cos(a), hc + R * np.sin(a), z], 0.0025, 4)))
        out.append(("kuaGlass_fan", cylinder([0, hc, 0.065], [0, hc, 0.05], 0.045, 16)))  # 前蓋
        out.append(("kuaGlass_fan", cylinder([0, hc, 0.03], [0, hc, -0.2], 0.07, 16)))  # 馬達
        for k in range(3):
            blade = box([0, 0.13, 0], [0.13, 0.19, 0.006])
            blade.apply_transform(trimesh.transformations.rotation_matrix(0.35, [0, 1, 0]))
            blade.apply_transform(trimesh.transformations.rotation_matrix(2 * np.pi * k / 3 + 0.3, [0, 0, 1]))
            blade.apply_translation([0, hc, 0.0])
            out.append(("kuaGlass_blade", blade))
        return out


@dataclass
class KuaGlassCarton:
    """開口紙箱（照片 #3238、#3824、#3876）：四面紙板、四片往外翻的蓋片、側面挖一個方孔；放在黑色扁平托盤上。正面朝 +z。"""

    y0: float = 0.88
    width: float = 0.42
    height: float = 0.30
    depth: float = 0.34
    tray: bool = True  # 底下的黑色扁平托盤（照片 #3876）

    def parts(self) -> list[Part]:
        b, w, h, d, t = self.y0, self.width, self.height, self.depth, 0.006
        out: list[Part] = []
        if self.tray:
            out.append(("black_metal", box([0.05, b + 0.03, 0], [0.7, 0.06, 0.5])))
            out.append(("kuaGlass_pc", box([0.05, b + 0.07, 0.02], [0.62, 0.02, 0.42])))
            b += 0.08
        out.append(("kuaGlass_cardboard", box([0, b + t / 2, 0], [w, t, d])))
        for sz in (-1, 1):
            out.append(("kuaGlass_cardboard", box([0, b + h / 2, sz * (d / 2 - t / 2)], [w, h, t])))
        for sx in (-1, 1):
            out.append(("kuaGlass_cardboard", box([sx * (w / 2 - t / 2), b + h / 2, 0], [t, h, d])))
        out.append(("black_metal", box([w / 2 + 0.001, b + h * 0.35, 0.05], [0.002, 0.07, 0.06])))  # 側面方孔
        f = min(w, d) / 2
        for sz, ang in ((-1, 0.5), (1, 0.9)):  # 長邊蓋片：繞 x 往外翻
            m = box([0, f / 2, 0], [w, f, t])
            m.apply_transform(trimesh.transformations.rotation_matrix(sz * ang, [1, 0, 0]))
            m.apply_translation([0, b + h, sz * d / 2])
            out.append(("kuaGlass_cardboard", m))
        for sx, ang in ((-1, 0.7), (1, 0.3)):  # 短邊蓋片：繞 z 往外翻
            m = box([0, f / 2, 0], [t, f, d])
            m.apply_transform(trimesh.transformations.rotation_matrix(-sx * ang, [0, 0, 1]))
            m.apply_translation([sx * w / 2, b + h, 0])
            out.append(("kuaGlass_cardboard", m))
        return out


@dataclass
class KuaGlassPlanks:
    """角落靠牆斜立的淺色木板（照片 #3200、#3238、#3108）：兩片長條木板立在檯面上、往後（−z，靠牆）斜靠。"""

    y0: float = 0.88
    height: float = 0.95

    def parts(self) -> list[Part]:
        out: list[Part] = []
        for x, w, tilt in ((-0.05, 0.14, 0.12), (0.08, 0.11, 0.16)):
            m = box([0, self.height / 2, 0], [w, self.height, 0.02])
            m.apply_transform(trimesh.transformations.rotation_matrix(-tilt, [1, 0, 0]))
            m.apply_translation([x, self.y0, 0.06])
            out.append(("kuaGlass_wood", m))
        return out


@dataclass
class KuaGlassDeskCounter:
    """窗邊深檯面（照片 #3084、#3780、#3824）：灰色檯面板、正面一條木紋封板、左端一片落地木紋側板，左段底下是開放空間；
    右端（靠右牆）是右牆下櫃延伸進來的木紋櫃身。右後角讓開牆角柱子（缺角 notch_w × notch_d）。沿 x 長 length，窗在 −z。"""

    length: float = 1.29
    depth: float = 1.19  # 含檯面前緣
    height: float = 0.88
    cab_w: float = 0.56  # 右端下櫃寬（右牆下櫃正面到牆）
    notch_w: float = 0.19
    notch_d: float = 0.45
    top: str = "counter_top"
    body: str = "cabinet_wood"

    def parts(self) -> list[Part]:
        L, d, h = self.length, self.depth, self.height
        x0, x1, z0, z1 = -L / 2, L / 2, -d / 2, d / 2
        nx, nz = x1 - self.notch_w, z0 + self.notch_d
        t = 0.04

        def slab(xa, xb, za, zb, ya, yb, mat):
            return (mat, box([(xa + xb) / 2, (ya + yb) / 2, (za + zb) / 2], [xb - xa, yb - ya, zb - za]))

        out: list[Part] = [slab(x0, nx, z0, z1, h - t, h, self.top), slab(nx, x1, nz, z1, h - t, h, self.top)]
        out.append(slab(x0, x1 - self.cab_w, z1 - 0.04, z1 - 0.02, h - t - 0.1, h - t, self.body))  # 正面封板
        out.append(slab(x0, x0 + 0.025, z0, z1 - 0.02, 0, h - t, self.body))  # 左側板
        cx = x1 - self.cab_w + 0.03
        out.append(slab(cx, nx, z0, z1 - 0.04, 0.08, h - t, self.body))  # 右端下櫃
        out.append(slab(nx, x1, nz, z1 - 0.04, 0.08, h - t, self.body))
        out.append(slab(cx + 0.06, x1, z0, z1 - 0.1, 0, 0.08, "black_metal"))
        return out


@dataclass
class KuaGlassTopSlab:
    """右牆檯面靠玻璃牆那一段（照片 #3930、#3950）：只有檯面板＋正面封板＋靠玻璃那端一片側板，底下開放（放吸塵器）。沿 x 長 length，靠牆側 −z。"""

    length: float = 0.45
    depth: float = 0.59
    height: float = 0.88
    top: str = "counter_top"
    body: str = "cabinet_wood"

    def parts(self) -> list[Part]:
        L, d, h = self.length, self.depth, self.height
        return [(self.top, box([0, h - 0.02, 0], [L, 0.04, d])),
                (self.body, box([0, h - 0.09, d / 2 - 0.03], [L, 0.1, 0.02])),
                (self.body, box([L / 2 - 0.0125, (h - 0.04) / 2, 0], [0.025, h - 0.04, d - 0.02]))]


@dataclass
class KuaGlassDrill:
    """桌上型鑽床（照片 #3930、#3950、#3888）：深灰底座、銀色立柱、圓形工作台＋支臂、黑色機頭＋頂上黑色皮帶輪蓋（正面白色標牌）、
    後方灰色馬達、機頭右側三支銀色進給把手（黑色球頭）、銀色主軸＋夾頭。正面朝 +z。"""

    y0: float = 0.88

    def parts(self) -> list[Part]:
        b = self.y0
        out: list[Part] = [("kuaGlass_bed", box([0, b + 0.02, -0.02], [0.24, 0.04, 0.34]))]
        cz = -0.12
        out.append(("kuaGlass_steel", cylinder([0, b + 0.04, cz], [0, b + 0.5, cz], 0.03)))
        out.append(("kuaGlass_steel", cylinder([0, b + 0.28, 0.04], [0, b + 0.3, 0.04], 0.12, 24)))  # 工作台
        out.append(("kuaGlass_bed", box([0, b + 0.26, cz + 0.07], [0.07, 0.05, 0.14])))
        out.append(("kuaGlass_pc", box([0, b + 0.53, -0.04], [0.19, 0.16, 0.3])))  # 機頭
        out.append(("kuaGlass_pc", box([0, b + 0.635, -0.04], [0.22, 0.05, 0.4])))  # 皮帶輪蓋
        out.append(("kuaGlass_label", box([0.03, b + 0.635, 0.161], [0.08, 0.02, 0.003])))
        out.append(("kuaGlass_motor", cylinder([0, b + 0.42, -0.27], [0, b + 0.6, -0.27], 0.065, 16)))
        out.append(("kuaGlass_steel", cylinder([0, b + 0.45, 0.05], [0, b + 0.36, 0.05], 0.02, 12)))  # 主軸
        out.append(("kuaGlass_steel", cylinder([0, b + 0.36, 0.05], [0, b + 0.33, 0.05], 0.012, 10)))
        hub = np.array([0.11, b + 0.52, 0.0])
        out.append(("kuaGlass_steel", cylinder(hub - [0.015, 0, 0], hub + [0.02, 0, 0], 0.025, 12)))
        for k in range(3):
            a = 2 * np.pi * k / 3 + 0.4
            tip = hub + [0.02, 0.15 * np.sin(a), 0.15 * np.cos(a)]
            out.append(("kuaGlass_steel", cylinder(hub + [0.02, 0, 0], tip, 0.005, 6)))
            out.append(("black_metal", trimesh.creation.icosphere(1, 0.015).apply_translation(tip)))
        out.append(("kuaGlass_red", box([-0.1, b + 0.55, 0.05], [0.006, 0.03, 0.03])))  # 開關
        return out


@dataclass
class KuaGlassGearBoard:
    """雷切木齒輪展示板（照片 #3930、#3950）：淺色夾板上幾個凸起的木齒輪，斜靠在牆邊。正面朝 +z。"""

    y0: float = 0.88
    width: float = 0.48
    height: float = 0.4

    def parts(self) -> list[Part]:
        w, h = self.width, self.height
        T = trimesh.transformations.rotation_matrix(-0.12, [1, 0, 0])
        out: list[Part] = [("kuaGlass_wood", box([0, h / 2, 0], [w, h, 0.006]))]
        for x, y, r in ((-0.12, 0.25, 0.09), (0.1, 0.2, 0.14), (-0.13, 0.08, 0.06)):
            out.append(("kuaGlass_woodbox", _disc_z([x, y, 0.007], r, 0.006, 20)))
            out.append(("kuaGlass_wood", _disc_z([x, y, 0.012], r * 0.25, 0.006, 12)))
        for _, m in out:
            m.apply_transform(T)
            m.apply_translation([0, self.y0, 0.04])
        return out


@dataclass
class KuaGlassRulers:
    """靠牆直立的長鋼尺兩支（照片 #3930、#3950：一支銀色、一支紅色）。"""

    y0: float = 0.88
    height: float = 1.0

    def parts(self) -> list[Part]:
        h = self.height
        return [("kuaGlass_steel", box([0, self.y0 + h / 2, 0.01], [0.035, h, 0.004])),
                ("kuaGlass_red", box([-0.04, self.y0 + h * 0.4, 0.012], [0.022, h * 0.8, 0.005]))]


@dataclass
class KuaGlassHangers:
    """洞洞板 A 上的東西（照片 #3238、#3824、#3888）：一叢淺藍色鐵絲衣架（掛勾在上、三角形衣架），右上角一包綠藍色吊卡工具。
    原點在洞洞板正面中心下方地面，正面朝 +z（離牆），板子中心高 board_y。"""

    board_y: float = 1.415

    def parts(self) -> list[Part]:
        out: list[Part] = []
        hy = self.board_y + 0.17  # 掛勾高度
        for k in range(4):
            x, z, tw = -0.075 + 0.02 * k, 0.015 + 0.006 * k, 0.2 - 0.01 * k
            hook = np.array([x, hy, z])
            l, r = hook + [-tw, -0.19, 0], hook + [tw, -0.19, 0]
            for p, q in ((hook, l), (hook, r), (l, r)):
                out.append(("kuaGlass_hanger", cylinder(p, q, 0.003, 5)))
            out.append(("kuaGlass_hanger", cylinder(hook, hook + [0, 0.05, -0.01], 0.003, 5)))
        out.append(("kuaGlass_green", box([0.355, self.board_y + 0.13, 0.008], [0.08, 0.14, 0.012])))
        out.append(("kuaGlass_blue", box([0.355, self.board_y + 0.11, 0.016], [0.03, 0.08, 0.008])))
        return out


@dataclass
class KuaGlassToolRack:
    """洞洞板 B 上的工具（照片 #3300、#3930、#3950）：螢光綠起子架＋八支紅綠柄起子（柄朝上、銀色桿往下）、一把長鋸（銀色鋸片、黑柄）、
    兩支藍綠色夾具、右上一支黃綠柄尖嘴鉗。原點在洞洞板正面中心下方地面，正面朝 +z。"""

    board_y: float = 1.435

    def parts(self) -> list[Part]:
        by = self.board_y
        out: list[Part] = []
        ry = by + 0.1
        out.append(("kuaGlass_lime", box([-0.235, ry, 0.035], [0.24, 0.05, 0.07])))
        out.append(("kuaGlass_lime", box([-0.235, ry - 0.04, 0.005], [0.24, 0.08, 0.01])))
        for i, x in enumerate(np.linspace(-0.335, -0.135, 8)):
            mat = "kuaGlass_red" if i % 2 == 0 else "kuaGlass_sdgreen"
            out.append((mat, cylinder([x, ry + 0.02, 0.04], [x, ry + 0.11, 0.04], 0.012, 8)))
            out.append(("kuaGlass_steel", cylinder([x, ry - 0.02, 0.04], [x, ry - 0.2 + 0.01 * (i % 3), 0.04], 0.003, 5)))
        out.append(("black_metal", box([-0.095, by + 0.16, 0.02], [0.035, 0.1, 0.025])))  # 鋸柄
        out.append(("kuaGlass_steel", box([-0.095, by - 0.0, 0.015], [0.03, 0.22, 0.002])))
        for x in (0.215, 0.275):
            out.append(("kuaGlass_teal", box([x, by + 0.01, 0.02], [0.018, 0.15, 0.015])))
            out.append(("kuaGlass_teal", box([x, by + 0.09, 0.03], [0.03, 0.03, 0.03])))
        for s in (-1, 1):
            m = box([0, -0.05, 0], [0.012, 0.1, 0.012])
            m.apply_transform(trimesh.transformations.rotation_matrix(s * 0.2, [0, 0, 1]))
            m.apply_translation([0.345, by + 0.13, 0.025])
            out.append(("kuaGlass_lime", m))
        out.append(("kuaGlass_steel", box([0.345, by + 0.16, 0.025], [0.02, 0.05, 0.01])))
        return out


@dataclass
class KuaGlassBottles:
    """車床前面檯面上的瓶罐（照片 #3876、#3888、#3824）：白綠標方形鐵罐（紅蓋）、金頂白身噴罐兩罐、綠蓋白罐、紅蓋藍瓶、棕色小瓶、白色膠瓶。"""

    y0: float = 0.88

    def parts(self) -> list[Part]:
        b = self.y0
        out: list[Part] = [("kuaGlass_label", box([-0.17, b + 0.1, 0.0], [0.1, 0.2, 0.07])),
                           ("kuaGlass_sdgreen", box([-0.17, b + 0.08, 0.036], [0.08, 0.08, 0.002])),
                           ("kuaGlass_red", cylinder([-0.19, b + 0.2, 0], [-0.19, b + 0.225, 0], 0.012, 8))]
        cans = [(-0.06, -0.02, 0.033, 0.2, "kuaGlass_label", "kuaGlass_goldcap"), (0.0, -0.06, 0.033, 0.2, "kuaGlass_label", "kuaGlass_goldcap"),
                (-0.08, 0.08, 0.042, 0.12, "kuaGlass_label", "kuaGlass_sdgreen"), (0.03, 0.09, 0.026, 0.12, "kuaGlass_blue", "kuaGlass_red"),
                (0.04, 0.0, 0.02, 0.08, "kuaGlass_amber", "black_metal"), (0.14, 0.05, 0.02, 0.13, "kuaGlass_label", "kuaGlass_label")]
        for x, z, r, hh, body, cap in cans:
            out.append((body, cylinder([x, b, z], [x, b + hh * 0.85, z], r, 12)))
            out.append((cap, cylinder([x, b + hh * 0.85, z], [x, b + hh, z], r * 0.8, 12)))
        return out


@dataclass
class KuaGlassPipe:
    """橫放在車床前的灰色 PVC 管（照片 #3300、#3876、#3888）：沿 x、中心高 y。"""

    length: float = 0.6
    y: float = 0.99
    radius: float = 0.025

    def parts(self) -> list[Part]:
        L = self.length
        return [("kuaGlass_pvc", trimesh.creation.annulus(r_min=self.radius - 0.004, r_max=self.radius, height=L, sections=20)
                 .apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0])).apply_translation([0, self.y, 0]))]


@dataclass
class KuaGlassBoschCase:
    """BOSCH 灰色起子頭收納盒（照片 #3780、#3824）：深灰盒身、淺灰上蓋、紅色 BOSCH 標、前面兩個扣。正面朝 +z。"""

    y0: float = 0.88

    def parts(self) -> list[Part]:
        b = self.y0
        return [("kuaGlass_motor", box([0, b + 0.025, 0], [0.29, 0.05, 0.2])),
                ("kuaGlass_lightgray", box([0, b + 0.06, 0], [0.28, 0.02, 0.19])),
                ("kuaGlass_red", box([0.0, b + 0.071, -0.03], [0.09, 0.002, 0.025])),
                ("black_metal", box([-0.08, b + 0.045, 0.101], [0.04, 0.03, 0.004])),
                ("black_metal", box([0.08, b + 0.045, 0.101], [0.04, 0.03, 0.004]))]


@dataclass
class KuaGlassUnderDesk:
    """深檯面左段底下的東西（照片 #3084、#3780）：地上一個黑色 BOSCH 工具箱（正面紅標）、上面一台深灰小機器、左後一個白色圓筒機、
    右前方兩片斜靠在右牆下櫃正面（+x）的夾板。正面朝 +z。"""

    def parts(self) -> list[Part]:
        out: list[Part] = [("kuaGlass_pc", box([0.0, 0.16, 0.0], [0.42, 0.32, 0.3])),
                           ("kuaGlass_red", box([0.05, 0.2, 0.152], [0.12, 0.04, 0.004])),
                           ("kuaGlass_red", box([0.0, 0.33, 0.0], [0.2, 0.02, 0.03])),
                           ("kuaGlass_bed", box([-0.05, 0.47, -0.04], [0.3, 0.26, 0.26])),
                           ("kuaGlass_steel", cylinder([-0.05, 0.47, 0.09], [-0.05, 0.47, 0.13], 0.05, 16)),
                           ("kuaGlass_ctrl", cylinder([-0.17, 0, -0.33], [-0.17, 0.32, -0.33], 0.14, 20))]
        for x, z, w, hh, tilt in ((0.31, 0.5, 0.42, 0.6, 0.12), (0.26, 0.42, 0.32, 0.52, 0.2)):  # 斜靠在右牆下櫃正面（+x 側，深檯面開口右邊）
            m = box([0, hh / 2, 0], [0.012, hh, w])
            m.apply_transform(trimesh.transformations.rotation_matrix(-tilt, [0, 0, 1]))
            m.apply_translation([x, 0, z])
            out.append(("kuaGlass_plywood", m))
        return out
