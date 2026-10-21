"""公民素養坊門外的高腳桌區：寬木紋高桌（黑色上寬下窄扁腳）、棕色皮革高腳椅、黑色錐形吊燈、桌上擺飾（氣球花瓶＋白鵝、玻璃碗、小盆栽）、
靠教室北牆的白框折疊桌。原點在物件正下方地面、正面朝 +z、單位公尺。材質名都以 gmBar_ 開頭（顏色寫在片段 colors）。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def bx(x0, x1, y0, y1, z0, z1) -> trimesh.Trimesh:
    """用範圍寫的長方體。"""
    return box([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], [x1 - x0, y1 - y0, z1 - z0])


def revolve(rh, sections: int = 20) -> trimesh.Trimesh:
    """（半徑, 高度）輪廓繞 y 軸轉一圈。"""
    m = trimesh.creation.revolve(np.asarray(rh, float), sections=sections)
    m.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
    return m


def tapered(x, z, y0, y1, w0, w1, t) -> trimesh.Trimesh:
    """上寬下窄的扁桌腳：底部寬 w0、頂部寬 w1（x 方向），厚 t（z）。"""
    pts = [[x + s * w / 2, y, z + q * t / 2] for y, w in ((y0, w0), (y1, w1)) for s in (-1, 1) for q in (-1, 1)]
    return trimesh.convex.convex_hull(np.array(pts))


def ellipsoid(c, r, sub: int = 2) -> trimesh.Trimesh:
    m = trimesh.creation.icosphere(sub, radius=1.0)
    m.apply_scale(r)
    return m.apply_translation(c)


@dataclass
class GmBarTable:
    """寬高腳木桌：淺色木紋桌面（2.75×1.10 m、高 1.03 m，桌面上有黑色電線孔蓋），桌面下一圈黑框；
    黑色上寬下窄的扁腳三對（兩端、中間），每對腳之間離地 0.22 m 一支橫撐，中間一支縱撐串起三對腳（照片 #5916、#6960、#6270、#7010）。
    scanbox：桌面 u −4.80～−2.05、v −4.48～−3.38；腳在 u −4.62、−3.48、−2.25，v −4.23、−3.57。"""

    length: float = 2.75
    depth: float = 1.10
    height: float = 1.03
    top_t: float = 0.04
    leg_x: float = 1.18  # 兩端腳離中心
    leg_z: float = 0.33  # 每對腳離中線

    def parts(self) -> list[Part]:
        L, d, h, t = self.length, self.depth, self.height, self.top_t
        K = "gmBar_black"
        out: list[Part] = [("gmBar_wood", bx(-L / 2, L / 2, h - t, h, -d / 2, d / 2))]
        y_ap = h - t - 0.05
        xs = (-self.leg_x, 0.0, self.leg_x)
        for x in xs:
            for z in (-self.leg_z, self.leg_z):
                out.append((K, tapered(x, z, 0.0, y_ap, 0.05, 0.11, 0.04)))
            out.append((K, bx(x - 0.03, x + 0.03, y_ap, h - t, -self.leg_z - 0.03, self.leg_z + 0.03)))  # 腳頂橫樑
            out.append((K, bx(x - 0.015, x + 0.015, 0.205, 0.235, -self.leg_z, self.leg_z)))  # 下橫撐
        for z in (-self.leg_z, self.leg_z):  # 桌面下縱向黑框
            out.append((K, bx(-self.leg_x - 0.10, self.leg_x + 0.10, y_ap, h - t, z - 0.02, z + 0.02)))
        out.append((K, bx(-self.leg_x, self.leg_x, 0.235, 0.265, -0.015, 0.015)))  # 中間縱撐
        for x, z in ((-0.75, 0.42), (0.55, 0.42), (-0.55, -0.42), (0.75, -0.42)):  # 電線孔蓋（#6960 黑色細圓環）
            ringm = trimesh.creation.annulus(0.022, 0.028, 0.004, sections=20)
            ringm.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
            out.append((K, ringm.apply_translation([x, h + 0.001, z])))
        return out


@dataclass
class GmBarStool:
    """棕色皮革高腳椅（照片 #5860、#5904、#7000）：一體的皮革殼，座面接往上包的弧形椅背（正後方最高、往兩側往前斜下），
    四支黑色細腳略往外斜、離地 0.3 m 一圈踏腳。scanbox：椅背頂約 0.97–1.0 m，座面約 0.72 m。正面朝 +z。"""

    seat_h: float = 0.72
    width: float = 0.44
    depth: float = 0.42
    back_top: float = 0.99

    def parts(self) -> list[Part]:
        sh, w, d = self.seat_h, self.width, self.depth
        M, K = "gmBar_leather", "gmBar_black"
        out: list[Part] = [(M, bx(-w / 2 + 0.02, w / 2 - 0.02, sh - 0.05, sh, -d / 2 + 0.03, d / 2 - 0.02))]
        out.append((M, cylinder([-w / 2 + 0.02, sh - 0.03, d / 2 - 0.02], [w / 2 - 0.02, sh - 0.03, d / 2 - 0.02], 0.03, 10)))  # 前緣圓邊
        # 包覆的椅背：沿半橢圓的連續殼（相鄰兩個角度之間取凸包），正後方最高、往兩側往前斜下，上緣往後仰
        ths = np.linspace(-1.2, 1.2, 15)
        y0 = sh - 0.045

        def ring(th, off):
            top = sh + (self.back_top - sh) * (0.60 + 0.40 * np.cos(th) ** 2)
            lean = 0.04 * (top - y0) / (self.back_top - y0)  # 上緣往外仰
            rx, rz = w / 2 - 0.01 + off, d / 2 - 0.02 + off
            b = [np.sin(th) * rx, y0, -np.cos(th) * rz + 0.02]
            t = [np.sin(th) * (rx + lean), top, -np.cos(th) * (rz + lean) + 0.02]
            return [b, t]

        for a, b in zip(ths[:-1], ths[1:]):
            pts = ring(a, 0.0) + ring(a, 0.028) + ring(b, 0.0) + ring(b, 0.028)
            out.append((M, trimesh.convex.convex_hull(np.array(pts))))
        out.append((K, bx(-0.15, 0.15, sh - 0.075, sh - 0.05, -0.15, 0.15)))  # 座面下黑框
        feet = []
        for sx in (-1, 1):
            for sz in (-1, 1):
                top = np.array([sx * (w / 2 - 0.07), sh - 0.07, sz * (d / 2 - 0.07)])
                foot = np.array([sx * (w / 2 - 0.01), 0.0, sz * (d / 2 - 0.01)])
                out.append((K, cylinder(top, foot, 0.010, 8)))
                feet.append(top + (foot - top) * (1 - 0.30 / (sh - 0.07)))
        for i in range(4):
            a, b = feet[[0, 1, 3, 2][i]], feet[[1, 3, 2, 0][i]]
            out.append((K, cylinder(a, b, 0.008, 6)))
        return out


@dataclass
class GmBarLamp:
    """黑色錐形吊燈（照片 #5916、#7060、#7300）：上面細管、往下張開成喇叭形，燈罩外黑內金黃、底部發光；細線吊到木頭降板，頂上一個黑色圓吸頂座。
    scanbox：燈罩下緣離地約 1.70 m、頂約 2.07 m，降板底 2.42 m。原點在燈正下方地面。"""

    bottom: float = 1.70
    ceiling: float = 2.42
    shade_h: float = 0.37
    radius: float = 0.11

    def parts(self) -> list[Part]:
        b, H, r = self.bottom, self.shade_h, self.radius
        prof = [(0.0, 0.004), (r, 0.0), (r * 0.80, 0.10), (r * 0.48, 0.22), (r * 0.28, 0.31), (0.022, H), (0.0, H)]
        out: list[Part] = [("gmBar_lamp", revolve(prof, 24).apply_translation([0, b, 0]))]
        out.append(("gmBar_gold", cylinder([0, b - 0.002, 0], [0, b + 0.002, 0], r * 0.95, 24)))
        out.append(("lamp_glow", cylinder([0, b - 0.004, 0], [0, b - 0.002, 0], r * 0.45, 16)))
        out.append(("gmBar_lamp", cylinder([0, b + H, 0], [0, self.ceiling, 0], 0.003, 6)))
        out.append(("gmBar_lamp", cylinder([0, self.ceiling - 0.03, 0], [0, self.ceiling, 0], 0.045, 16)))
        return out


@dataclass
class GmBarBalloon:
    """氣球擺飾（照片 #7030、#7260、#5916）：透明玻璃花瓶（綁粉紅緞帶）插一支白色細桿，頂上一顆圓形鋁箔氣球（正面黃色笑臉、背面白色），
    花瓶旁站一隻白鵝擺飾（橘色嘴）。base：桌面高。正面（笑臉）朝 +z。"""

    base: float = 1.03
    balloon_y: float = 1.50  # 氣球中心離地
    tilt: float = 0.10  # 氣球往 +x 歪（公尺）

    def parts(self) -> list[Part]:
        y = self.base
        out: list[Part] = [("glass", cylinder([0, y, 0], [0, y + 0.17, 0], 0.045, 16))]
        out.append(("gmBar_pink", cylinder([0, y + 0.10, 0], [0, y + 0.12, 0], 0.048, 16)))
        bc = np.array([self.tilt, self.balloon_y, 0.0])
        R = 0.12
        out.append(("gmBar_white", cylinder([0, y + 0.02, 0], bc - [0, R * 0.95, 0], 0.004, 6)))
        out.append(("gmBar_white", ellipsoid(bc, [R, R, 0.035])))
        out.append(("gmBar_yellow", ellipsoid(bc + [0, 0, 0.012], [R * 0.85, R * 0.85, 0.026])))
        for sx in (-1, 1):  # 眼睛
            out.append(("gmBar_black", bx(bc[0] + sx * 0.035 - 0.008, bc[0] + sx * 0.035 + 0.008, bc[1] + 0.02, bc[1] + 0.04, bc[2] + 0.036, bc[2] + 0.040)))
        out.append(("gmBar_black", bx(bc[0] - 0.05, bc[0] + 0.05, bc[1] - 0.035, bc[1] - 0.025, bc[2] + 0.036, bc[2] + 0.040)))  # 嘴
        # 白鵝：身體、脖子、頭、橘嘴
        gx, gz = 0.10, 0.04
        out.append(("gmBar_white", ellipsoid([gx, y + 0.06, gz], [0.045, 0.055, 0.075])))
        out.append(("gmBar_white", cylinder([gx, y + 0.09, gz + 0.04], [gx, y + 0.19, gz + 0.05], 0.018, 10)))
        out.append(("gmBar_white", ellipsoid([gx, y + 0.205, gz + 0.055], [0.025, 0.025, 0.03])))
        out.append(("gmBar_beak", cylinder([gx, y + 0.20, gz + 0.08], [gx, y + 0.198, gz + 0.11], 0.010, 8)))
        return out


@dataclass
class GmBarBowl:
    """透明玻璃碗（照片 #6000、#6960）：直徑約 0.28 m、高約 0.09 m。base：桌面高。"""

    base: float = 1.03
    radius: float = 0.14
    bowl_h: float = 0.09

    def parts(self) -> list[Part]:
        r, h = self.radius, self.bowl_h
        prof = [(0.0, 0.0), (r * 0.55, 0.0), (r * 0.9, h * 0.45), (r, h), (r - 0.005, h), (r * 0.88, h * 0.47), (r * 0.5, 0.006), (0.0, 0.006)]
        return [("glass", revolve(prof, 24).apply_translation([0, self.base, 0]))]


@dataclass
class GmBarPlant:
    """桌上小盆栽（照片 #5916、#6500、#6960）：米灰色圓陶盆（直徑約 8 cm）、一團綠色小葉（約 11 cm）。base：桌面高。"""

    base: float = 1.03

    def parts(self) -> list[Part]:
        y = self.base
        pot = revolve([(0.0, 0.0), (0.03, 0.0), (0.042, 0.025), (0.042, 0.055), (0.0, 0.055)], 20).apply_translation([0, y, 0])
        out: list[Part] = [("gmBar_pot", pot)]
        out.append(("gmBar_green", ellipsoid([0, y + 0.085, 0], [0.055, 0.042, 0.055])))
        for a in np.linspace(0, 2 * np.pi, 7)[:-1]:
            out.append(("gmBar_green", ellipsoid([np.cos(a) * 0.035, y + 0.075, np.sin(a) * 0.035], [0.026, 0.022, 0.026], 1)))
        return out


@dataclass
class GmBarFoldTable:
    """靠教室北牆的白框折疊桌（照片 #6400、#6440、#6350）：淺木色桌面（0.62 深、0.55 高），前緣下一支白色橫桿，
    兩端白色 T 形腳（直柱＋落地橫腳、黑色輪子）。兩張併排、底下塞紙箱和折疊推車。沿 x 長 length，靠牆側 −z。"""

    length: float = 1.95
    depth: float = 0.62
    height: float = 0.55

    def parts(self) -> list[Part]:
        L, d, h = self.length, self.depth, self.height
        W = "gmBar_frame"
        out: list[Part] = [("gmBar_birch", bx(-L / 2, L / 2, h - 0.025, h, -d / 2, d / 2))]
        out.append((W, bx(-L / 2 + 0.05, L / 2 - 0.05, h - 0.07, h - 0.04, d / 2 - 0.08, d / 2 - 0.05)))  # 前緣白橫桿
        for sx in (-1, 1):
            x = sx * (L / 2 - 0.12)
            out.append((W, bx(x - 0.02, x + 0.02, 0.07, h - 0.025, -0.02, 0.02)))  # 直柱
            out.append((W, bx(x - 0.02, x + 0.02, h - 0.06, h - 0.025, -d / 2 + 0.04, d / 2 - 0.04)))  # 桌面下橫樑
            out.append((W, bx(x - 0.025, x + 0.025, 0.04, 0.08, -d / 2 + 0.03, d / 2 - 0.03)))  # 落地橫腳
            for z in (-d / 2 + 0.06, d / 2 - 0.06):
                out.append(("gmBar_black", cylinder([x - 0.012, 0.025, z], [x + 0.012, 0.025, z], 0.025, 10)))
        return out


@dataclass
class GmBarExtinguisher:
    """滅火器：教室北門西邊牆腳，紅色鋼瓶（黃白標籤）立在紅色箱型底座裡，箱子正面印白色「滅火器」，頂上黑色握把、黑色噴管（照片 #5640、#5680）。
    scanbox：箱座 0.26 寬、0.18 深、約 0.2 高；鋼瓶頂約 0.55 m（#5640、#5680 投影對過）。正面朝 +z。"""

    def parts(self) -> list[Part]:
        R, K = "gmBar_red", "gmBar_black"
        out: list[Part] = [
            (R, bx(-0.13, 0.13, 0.0, 0.20, -0.09, 0.09)),
            ("gmBar_white", bx(-0.09, 0.09, 0.07, 0.14, 0.09, 0.093)),  # 「滅火器」字樣
            (R, cylinder([0, 0.02, -0.005], [0, 0.45, -0.005], 0.07, 16)),
            (R, ellipsoid([0, 0.45, -0.005], [0.07, 0.035, 0.07])),
            ("gmBar_label", cylinder([0, 0.27, -0.005], [0, 0.36, -0.005], 0.0715, 16)),
            (K, cylinder([0, 0.48, -0.005], [0, 0.54, -0.005], 0.018, 8)),
            (K, bx(-0.06, 0.06, 0.525, 0.545, -0.02, 0.01)),
            (K, cylinder([0.02, 0.52, 0.0], [0.08, 0.28, 0.06], 0.009, 6)),
        ]
        return out


# 吊燈：不讓擬合移動或刪掉
GmBarLamp.no_fit = True


@dataclass
class GmBarHealthDoor:
    """保健室門（東牆、關著，不開洞貼牆畫）：近黑色門框、木紋門板（橫紋）、上方白色門牌立體字「保健室」、紅色菱形「福」字春聯、
    中間圓窗（暗玻璃、裡面貼一張粉紅邊白告示）、右側銀色撥桿把手（照片 #5808、#5916、#6204；使用者回報：門不要用貼的，用模型）。
    高度照原本照片方塊投影（框頂 2.20）量：門牌中心 1.81、圓窗中心 1.46、福 1.97、把手 1.09。原點在背面（貼牆）、正面朝 +z，把手在 +x 側。"""

    width: float = 0.87
    height: float = 2.2
    frame: float = 0.065
    depth: float = 0.025
    win_r: float = 0.19
    win_h: float = 1.46
    off: float = 0.04  # 圓窗、門牌往把手那側偏

    def parts(self) -> list[Part]:
        from scan.game.props.stage_doors import text_mesh

        w, h, f, d = self.width, self.height, self.frame, self.depth
        lz = d - 0.01  # 門板正面
        lw = w - 2 * f
        out: list[Part] = [
            ("gmBarDoor_frame", bx(-w / 2, -w / 2 + f, 0, h, 0, d)),
            ("gmBarDoor_frame", bx(w / 2 - f, w / 2, 0, h, 0, d)),
            ("gmBarDoor_frame", bx(-w / 2, w / 2, h - f, h, 0, d)),
            ("gmBarDoor_leaf", bx(-lw / 2, lw / 2, 0, h - f, 0, lz)),
        ]
        # 橫向木紋細線（避開圓窗、門牌）
        for k in range(26):
            y = 0.05 + k * 0.08 + 0.02 * ((k * 7) % 3)
            if y > h - f - 0.03:
                break
            sw = lw * (0.5 + 0.15 * ((k * 5) % 4))
            x = (lw - sw) / 2 * (1 if k % 2 else -1) * 0.8
            if abs(y - self.win_h) < self.win_r + 0.02 or abs(y - 1.81) < 0.13:
                continue
            out.append(("gmBarDoor_grain", box([x, y, lz + 0.0005], [sw, 0.004 + 0.002 * (k % 2), 0.001])))
        # 圓窗：暗玻璃＋窗後一張告示（粉紅邊白紙）
        cx, wy = self.off, self.win_h
        out.append(("gmBarDoor_glass", cylinder([cx, wy, lz], [cx, wy, lz + 0.002], self.win_r, 40)))
        out.append(("gmBarDoor_pink", box([cx, wy, lz + 0.0025], [0.27, 0.19, 0.001])))
        out.append(("gmBarDoor_paper", box([cx, wy + 0.005, lz + 0.0032], [0.24, 0.13, 0.001])))
        for i in range(3):
            out.append(("gmBarDoor_ink", box([cx, wy + 0.035 - i * 0.03, lz + 0.0038], [0.18, 0.008, 0.0005])))
        # 門牌：白板（灰邊）＋立體字「保健室」＋小字示意線
        py = 1.81
        out.append(("gmBarDoor_grey", box([cx, py, lz + 0.002], [0.31, 0.22, 0.004])))
        out.append(("gmBarDoor_paper", box([cx, py, lz + 0.0045], [0.29, 0.2, 0.001])))
        m = text_mesh("保健室", 0.055, cx, py + 0.05, lz + 0.005, depth=0.002, width=0.16, spread=True)
        if m is not None:
            out.append(("gmBarDoor_ink", m))
        for i in range(3):
            out.append(("gmBarDoor_grey", box([cx, py - 0.015 - i * 0.025, lz + 0.0052], [0.22 - 0.03 * (i == 2), 0.006, 0.0005])))
        # 福：紅色菱形春聯＋黑色立體「福」字
        fx, fy, s = lw / 2 - 0.1, 1.97, 0.15
        sq = box([0, 0, 0], [s, s, 0.001])
        sq.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 4, [0, 0, 1]))
        sq.apply_translation([fx, fy, lz + 0.0005])
        out.append(("gmBarDoor_red", sq))
        m = text_mesh("福", 0.09, fx, fy, lz + 0.001, depth=0.0015)
        if m is not None:
            out.append(("gmBarDoor_ink", m))
        # 銀色撥桿把手（右側，撥桿往門中間伸）
        hx, hy = lw / 2 - 0.07, 1.09
        out += [
            ("gmBarDoor_handle", cylinder([hx, hy, lz], [hx, hy, lz + 0.012], 0.028, 20)),
            ("gmBarDoor_handle", cylinder([hx, hy, lz + 0.012], [hx, hy, lz + 0.05], 0.011, 12)),
            ("gmBarDoor_handle", box([hx - 0.055, hy, lz + 0.05], [0.12, 0.018, 0.016])),
            ("gmBarDoor_handle", cylinder([hx, hy - 0.08, lz], [hx, hy - 0.08, lz + 0.006], 0.018, 16)),
        ]
        return out


GmBarHealthDoor.no_fit = True
