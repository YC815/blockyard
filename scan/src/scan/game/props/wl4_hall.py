"""四樓外廊：走廊北側玻璃隔間、置物櫃、電梯門、百葉門、飲水機、綠框雙開玻璃門、窗帶、樓梯。
原點都在物件正下方地面（Wl4Lockers 等貼牆的以本體中心為原點），正面朝 +z；材質前綴 wl4_。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


@dataclass
class Wl4Lockers:
    """白色置物櫃排：兩層、每格一個黑色刷卡鎖和把手（照片 #1750、#1850、#1950）。原點在櫃體中心地面，正面朝 +z。"""

    length: float = 3.0
    height: float = 1.85
    depth: float = 0.55
    col: float = 0.45
    tiers: int = 2

    def parts(self) -> list[Part]:
        L, h, d = self.length, self.height, self.depth
        n = max(1, round(L / self.col))
        cw = L / n
        base = 0.1
        out: list[Part] = [("wl4_dark", box([0, base / 2, 0], [L, base, d - 0.04])), ("wl4_locker", box([0, base + (h - base) / 2, 0], [L, h - base, d]))]
        z = d / 2 + 0.002
        th = (h - base) / self.tiers
        for i in range(n + 1):
            out.append(("wl4_dark", box([-L / 2 + i * cw, base + (h - base) / 2, z], [0.012, h - base, 0.004])))
        for t in range(1, self.tiers):
            out.append(("wl4_dark", box([0, base + t * th, z], [L, 0.012, 0.004])))
        for i in range(n):
            for t in range(self.tiers):
                x, y = -L / 2 + (i + 0.5) * cw, base + (t + 0.5) * th
                out.append(("wl4_dark", box([x + cw * 0.25, y + th * 0.18, z + 0.004], [0.05, 0.07, 0.01])))
                out.append(("wl4_steel", box([x - cw * 0.3, y, z + 0.006], [0.015, 0.1, 0.012])))
        return out


@dataclass
class Wl4Glass:
    """走廊北側玻璃隔間（後面是大教室）：木地檻、藍綠色下板、深色橫框、每 1.3 m 一支深色豎框、半透明玻璃到白色牆楣，加木條柱（pillars＝柱子的 x 位置）。沿 x 長 length，厚度在 z 置中（照片 #2540、#2700、#900）。"""

    length: float = 4.0
    height: float = 2.3
    pillars: tuple = ()

    def parts(self) -> list[Part]:
        L, h, sh = self.length, self.height, 0.95
        top = 3.03
        out: list[Part] = [
            ("wl4_sill", box([0, 0.02, 0.0], [L, 0.04, 0.14])),
            ("wl4_teal", box([0, (sh + 0.04) / 2, 0], [L, sh - 0.04, 0.06])),
            ("wl4_rail", box([0, sh, 0], [L, 0.05, 0.08])),
            ("wl4_rail", box([0, h - 0.025, 0], [L, 0.05, 0.08])),
            ("glass", box([0, (sh + h) / 2, 0], [L, h - sh - 0.05, 0.01])),
            ("wl4_white", box([0, (h + top) / 2, 0], [L, top - h, 0.1])),
        ]
        n = max(1, round(L / 1.3))
        for x in np.linspace(-L / 2, L / 2, n + 1):
            out.append(("wl4_rail", box([x, h / 2, 0], [0.05, h, 0.07])))
        for x in self.pillars:
            out.append(("wl4_wood", box([x, h / 2, 0.02], [0.22, h, 0.3])))
        return out


@dataclass
class Wl4Classroom:
    """玻璃隔間後面的大活動教室（只當場景、進不去）：淺色地板、米色牆、木紋柱、深色天花板加日光燈條、一排排長桌配灰色椅子（照片 #2540、#2700、#900，數量與排法大略）。
    原點在教室前緣中央地面（玻璃線後），正面朝 +z，教室往 −z 延伸。"""

    width: float = 20.0
    depth: float = 9.0
    height: float = 2.9
    tables: int = 10

    def parts(self) -> list[Part]:
        W, D, H = self.width, self.depth, self.height
        out: list[Part] = [
            ("wl4_cfloor", box([0, -0.03, -D / 2], [W, 0.05, D])),
            ("wl4_cwall", box([0, H / 2, -D - 0.05], [W, H, 0.1])),
            ("wl4_cwall", box([-W / 2 - 0.05, H / 2, -D / 2], [0.1, H, D])),
            ("wl4_cwall", box([W / 2 + 0.05, H / 2, -D / 2], [0.1, H, D])),
            ("wl4_cceil", box([0, H + 0.03, -D / 2], [W, 0.06, D])),
        ]
        for x in (-W * 0.4, -W * 0.15, W * 0.15, W * 0.4):
            out.append(("wl4_cwood", box([x, H / 2, -D + 0.15], [0.5, H, 0.3])))
        for x in np.arange(-W / 2 + 1.5, W / 2, 3.0):
            for z in (-2.5, -5.0, -7.5):
                out.append(("lamp_glow", box([x, H - 0.02, z], [1.2, 0.03, 0.12])))
        T, z0 = D - 2.4, -1.4
        xs = np.linspace(-W / 2 + 1.2, W / 2 - 1.2, self.tables)
        n = 7
        for x in xs:
            zc = z0 - T / 2
            out.append(("wl4_table", box([x, 0.74, zc], [0.7, 0.04, T])))
            for z in (z0 - 0.1, z0 - T + 0.1):
                out.append(("wl4_dark", box([x, 0.36, z], [0.6, 0.72, 0.05])))
            for i in range(n):
                z = z0 - (i + 0.5) * T / n
                for s in (-1, 1):
                    out.append(("wl4_chair", box([x + s * 0.62, 0.45, z], [0.42, 0.04, 0.42])))
                    out.append(("wl4_chair", box([x + s * 0.82, 0.68, z], [0.04, 0.42, 0.42])))
                    out.append(("wl4_dark", box([x + s * 0.62, 0.22, z], [0.06, 0.44, 0.06])))
        return out


Wl4Classroom.no_fit = True


@dataclass
class Wl4Window:
    """置物櫃上方的一排窗：藍綠色窗框、玻璃（照片 #1950、#2000）。沿 x 長 length，正面朝 +z，貼牆。"""

    length: float = 4.0
    height: float = 0.65
    y0: float = 2.1

    def parts(self) -> list[Part]:
        L, h, y0 = self.length, self.height, self.y0
        n = max(1, round(L / 1.0))
        out: list[Part] = [("glass", box([0, y0 + h / 2, 0], [L, h, 0.01]))]
        for x in np.linspace(-L / 2, L / 2, n + 1):
            out.append(("wl4_teal", box([x, y0 + h / 2, 0.01], [0.06, h + 0.06, 0.06])))
        out += [("wl4_teal", box([0, y, 0.01], [L, 0.06, 0.06])) for y in (y0, y0 + h)]
        return out


@dataclass
class Wl4Elevator:
    """電梯門：不鏽鋼雙開門板（中間一條縫）、不鏽鋼框、門前門檻、右側呼叫按鈕面板（照片 #3050、#3000）。原點在門口中央牆線上，正面朝 +z。"""

    width: float = 0.9
    height: float = 2.1

    def parts(self) -> list[Part]:
        w, h = self.width, self.height
        out: list[Part] = [
            ("wl4_steel", box([-w / 4, h / 2, 0.0], [w / 2 - 0.01, h, 0.03])),
            ("wl4_steel", box([w / 4, h / 2, 0.0], [w / 2 - 0.01, h, 0.03])),
            ("wl4_dark", box([0, h / 2, 0.016], [0.012, h, 0.004])),
            ("wl4_steel", box([-w / 2 - 0.05, h / 2, 0.03], [0.1, h, 0.08])),
            ("wl4_steel", box([w / 2 + 0.05, h / 2, 0.03], [0.1, h, 0.08])),
            ("wl4_steel", box([0, h + 0.05, 0.03], [w + 0.2, 0.1, 0.08])),
            ("wl4_dark", box([0, 0.01, 0.05], [w, 0.02, 0.1])),
            ("wl4_steel", box([w / 2 + 0.3, 1.1, 0.02], [0.14, 0.28, 0.03])),
            ("lamp_glow", box([w / 2 + 0.3, 1.14, 0.04], [0.04, 0.04, 0.01])),
        ]
        return out


@dataclass
class Wl4Louver:
    """藍綠色鐵百葉門（關著、機房用）：藍綠框＋橫向百葉（照片 #3050、#3100）。原點在門中央牆線上，正面朝 +z。"""

    width: float = 0.85
    height: float = 2.0

    def parts(self) -> list[Part]:
        w, h = self.width, self.height
        out: list[Part] = [("wl4_teal", box([0, h / 2, 0.0], [w, h, 0.04]))]
        for y in np.arange(0.12, h - 0.1, 0.07):
            out.append(("wl4_louver", box([0, y, 0.03], [w - 0.14, 0.03, 0.03])))
        return out


@dataclass
class Wl4Dispenser:
    """飲水機：黑色機身、上方綠色數字顯示、下方黑色底座（照片 #3100、#380）。"""

    def parts(self) -> list[Part]:
        return [
            ("wl4_dark", box([0, 0.4, 0], [0.38, 0.8, 0.38])),
            ("wl4_dark", box([0, 1.0, 0], [0.4, 0.45, 0.4])),
            ("lamp_glow", box([0, 1.05, 0.201], [0.1, 0.06, 0.004])),
            ("wl4_steel", box([0, 0.9, 0.205], [0.12, 0.08, 0.02])),
        ]


@dataclass
class Wl4GreenDoor:
    """綠框雙開玻璃門（置物櫃區與大廳之間）：藍綠色門框、頂上牆楣、兩扇玻璃門板都打開 90° 倒向 +z（照片 #2200、#1750）。原點在門洞中央地面。"""

    width: float = 2.4
    height: float = 2.25
    top: float = 2.95

    def parts(self) -> list[Part]:
        w, h = self.width, self.height
        lw = w / 2 - 0.05
        out: list[Part] = [
            ("wl4_teal", box([-w / 2, h / 2, 0], [0.08, h, 0.1])),
            ("wl4_teal", box([w / 2, h / 2, 0], [0.08, h, 0.1])),
            ("wl4_teal", box([0, h + 0.04, 0], [w + 0.08, 0.08, 0.1])),
            ("wl4_white", box([0, (h + 0.08 + self.top) / 2, 0], [w + 0.08, self.top - h - 0.08, 0.12])),
        ]
        for sx in (-1, 1):
            x = sx * (w / 2 - 0.05)
            out.append(("glass", box([x, h / 2 - 0.05, lw / 2], [0.012, h - 0.2, lw - 0.1])))
            out.append(("wl4_teal", box([x, h / 2 - 0.05, 0.03], [0.04, h - 0.1, 0.05])))
            out.append(("wl4_teal", box([x, h / 2 - 0.05, lw], [0.04, h - 0.1, 0.05])))
            out.append(("wl4_teal", box([x, h - 0.1, lw / 2], [0.04, 0.06, lw])))
            out.append(("wl4_teal", box([x, 0.05, lw / 2], [0.04, 0.06, lw])))
            out.append(("wl4_steel", box([x + sx * 0.04, 1.0, lw - 0.1], [0.02, 0.02, 0.5])))
        return out


@dataclass
class Wl4Stairs:
    """樓梯：深灰實心踏階往 −z 上升（origin 在第一階前緣地面）、一側不鏽鋼扶手（照片 #3250、#2050）。"""

    width: float = 1.3
    steps: int = 6
    rise: float = 0.17
    run: float = 0.28

    def parts(self) -> list[Part]:
        out: list[Part] = []
        for i in range(self.steps):
            hh = (i + 1) * self.rise
            out.append(("wl4_stair", box([0, hh / 2, -(i * self.run + self.run / 2)], [self.width, hh, self.run])))
        p0 = [-self.width / 2 + 0.04, 0.95, 0.0]
        p1 = [-self.width / 2 + 0.04, 0.95 + self.steps * self.rise, -self.steps * self.run]
        out.append(("wl4_steel", cylinder(p0, p1, 0.02, 8)))
        wl = self.steps * self.run
        for sx in (-1, 1):
            out.append(("wl4_white", box([sx * (self.width / 2 + 0.06), 1.4, -wl / 2], [0.1, 2.8, wl])))
        for z in (0.0, -self.steps * self.run):
            out.append(("wl4_steel", cylinder([p0[0], 0, z], [p0[0], p0[1] + (self.steps * self.rise if z else 0), z], 0.02, 8)))
        return out


# ---- 外廊西段：牆面細節（全部建模，無照片貼圖）。原點在牆面上，+z 朝房間內，零件從牆面往外長 ----


@dataclass
class Wl4Skirting:
    """黑色踢腳板：沿牆一條（照片 #1404、#2300）。沿 x 長 length，貼牆。"""

    length: float = 3.0
    height: float = 0.12

    def parts(self) -> list[Part]:
        return [("wl4_dark", box([0, self.height / 2, 0.008], [self.length, self.height, 0.016]))]


@dataclass
class Wl4WoodPanel:
    """橘棕色木飾板牆：橫向 rows 片、片間深縫（大廳北牆西側、西牆，照片 #1404、#2300）。沿 x 長 length。"""

    length: float = 3.9
    height: float = 1.25
    y0: float = 0.85
    rows: int = 3

    def parts(self) -> list[Part]:
        L, h, y0, n = self.length, self.height, self.y0, self.rows
        ph = h / n
        out: list[Part] = []
        for i in range(n):
            out.append(("wl4_orange", box([0, y0 + (i + 0.5) * ph, 0.015], [L, ph - 0.012, 0.03])))
        out.append(("wl4_dark", box([0, y0 + h / 2, 0.005], [L + 0.02, h + 0.012, 0.01])))
        out.append(("wl4_brown", box([0, y0 + h + 0.01, 0.018], [L + 0.03, 0.02, 0.036])))
        return out


@dataclass
class Wl4BrownDoor:
    """深棕色單扇木門（關著、不能開）：棕色門框、上半玻璃窗透出暖光、銀色把手（照片 #1404、#1440）。原點在門洞中央、牆面上，正面朝 +z；門板縮進門洞。"""

    width: float = 0.85
    height: float = 2.1
    handle_x: float = -0.3

    def parts(self) -> list[Part]:
        w, h = self.width, self.height
        lw, lh = w - 0.05, h - 0.03
        z = -0.06
        out: list[Part] = [
            ("wl4_brown", box([-w / 2 - 0.035, h / 2 + 0.03, 0.01], [0.07, h + 0.06, 0.04])),
            ("wl4_brown", box([w / 2 + 0.035, h / 2 + 0.03, 0.01], [0.07, h + 0.06, 0.04])),
            ("wl4_brown", box([0, h + 0.03, 0.01], [w + 0.14, 0.06, 0.04])),
            ("wl4_brown", box([-lw / 2 + 0.07, lh / 2, z], [0.14, lh, 0.045])),
            ("wl4_brown", box([lw / 2 - 0.07, lh / 2, z], [0.14, lh, 0.045])),
            ("wl4_brown", box([0, 0.55, z], [lw, 1.1, 0.045])),
            ("wl4_brown", box([0, lh - 0.1, z], [lw, 0.2, 0.045])),
            ("wl4_roomlit", box([0, 1.5, z - 0.02], [lw - 0.28, 0.7, 0.01])),
            ("glass", box([0, 1.5, z + 0.005], [lw - 0.28, 0.7, 0.01])),
            ("wl4_steel", box([self.handle_x, 1.0, z + 0.04], [0.14, 0.025, 0.03])),
            ("wl4_steel", box([self.handle_x + 0.06, 1.0, z + 0.025], [0.035, 0.18, 0.01])),
        ]
        return out


@dataclass
class Wl4Extinguisher:
    """牆邊紅色滅火器加牆上紅色標示牌（照片 #1440、#2300）。原點在牆面上、滅火器正下方。"""

    def parts(self) -> list[Part]:
        out: list[Part] = [
            ("wl4_red", cylinder([0, 0.02, 0.1], [0, 0.42, 0.1], 0.075, 14)),
            ("wl4_dark", cylinder([0, 0.42, 0.1], [0, 0.47, 0.1], 0.035, 10)),
            ("wl4_dark", box([0.05, 0.38, 0.06], [0.1, 0.03, 0.03])),
            ("wl4_dark", cylinder([0, 0.15, 0.1], [0, 0.3, 0.1], 0.078, 14)),
            ("wl4_red", box([0, 1.3, 0.008], [0.11, 0.24, 0.016])),
            ("wl4_white", box([0, 1.25, 0.017], [0.08, 0.1, 0.004])),
        ]
        return out


@dataclass
class Wl4FireBox:
    """紅色消防栓箱：凸出牆面的紅箱、箱門兩段白色標示條、上方紅色警示燈、門把、下方出水口蓋、旁邊黃色管線（照片 #2064、#2112）。原點在箱子中央、牆面上，正面朝 +z；箱底離地 y0。"""

    width: float = 0.6
    height: float = 1.05
    depth: float = 0.2
    y0: float = 0.55

    def parts(self) -> list[Part]:
        w, h, d, y0 = self.width, self.height, self.depth, self.y0
        out: list[Part] = [
            ("wl4_red", box([0, y0 + h / 2, d / 2], [w, h, d])),
            ("wl4_redd", box([0, y0 + h / 2 - 0.03, d + 0.004], [w - 0.08, h - 0.14, 0.008])),
            ("wl4_white", box([0, y0 + h * 0.62, d + 0.01], [w - 0.24, 0.05, 0.004])),
            ("wl4_white", box([0, y0 + h * 0.34, d + 0.01], [w - 0.24, 0.05, 0.004])),
            ("wl4_steel", box([0, y0 + h * 0.48, d + 0.012], [w - 0.3, 0.025, 0.006])),
            ("wl4_steel", box([-w / 2 + 0.07, y0 + h * 0.2, d + 0.018], [0.02, 0.1, 0.02])),
            ("lamp_glow", box([-w / 2 + 0.1, y0 + h - 0.05, d + 0.006], [0.03, 0.03, 0.01])),
            ("wl4_redd", box([0, y0 + h - 0.05, d + 0.004], [w - 0.08, 0.05, 0.008])),
            ("wl4_yellow", cylinder([-w / 2 - 0.06, 0.3, 0.025], [-w / 2 - 0.06, 2.8, 0.025], 0.018, 8)),
        ]
        return out


@dataclass
class Wl4PipeWall:
    """樓梯間／置物櫃區西牆的管線與機電：兩支白色 PVC 垂直管、黃色電線導管、米色配電箱、電燈開關板、離牆的橫向線槽（照片 #2172、#2112）。沿 x 長 length（正面朝 +z）。"""

    length: float = 2.2

    def parts(self) -> list[Part]:
        L = self.length
        out: list[Part] = [
            ("wl4_beige", box([-L / 2 + 0.55, 2.05, 0.1], [1.0, 0.8, 0.2])),
            ("wl4_beige", box([-L / 2 + 0.55, 2.55, 0.05], [1.1, 0.08, 0.1])),
            ("wl4_beige", box([0, 2.88, 0.07], [L, 0.1, 0.14])),
            ("wl4_dark", box([-L / 2 + 0.9, 2.78, 0.03], [0.3, 0.08, 0.05])),
            ("wl4_pvc", cylinder([0.0, 0, 0.05], [0.0, 2.85, 0.05], 0.045, 10)),
            ("wl4_pvc", cylinder([0.17, 0, 0.05], [0.17, 2.85, 0.05], 0.04, 10)),
            ("wl4_pvc", cylinder([0.17, 0.4, 0.07], [0.17, 0.4, 0.09], 0.06, 10)),
            ("wl4_yellow", cylinder([0.45, 0.05, 0.02], [0.45, 2.85, 0.02], 0.015, 8)),
            ("wl4_pvc", box([-L / 2 + 0.2, 1.1, 0.012], [0.12, 0.12, 0.024])),
            ("wl4_dark", box([-L / 2 + 0.2, 1.1, 0.026], [0.07, 0.07, 0.006])),
            ("wl4_dark", box([0, 0.06, 0.008], [L, 0.12, 0.016])),
        ]
        return out


@dataclass
class Wl4TvScreen:
    """掛牆的黑色螢幕：銀白色窄邊框、深色螢幕、下方小標（藍牆上，照片 #1690、#1716）。原點在螢幕中心下方、牆面上，正面朝 +z；底離地 y0。"""

    width: float = 0.78
    height: float = 0.48
    y0: float = 1.5

    def parts(self) -> list[Part]:
        w, h, y0 = self.width, self.height, self.y0
        return [
            ("wl4_bezel", box([0, y0 + h / 2, 0.015], [w, h, 0.03])),
            ("wl4_screen", box([0, y0 + h / 2 + 0.01, 0.031], [w - 0.06, h - 0.07, 0.004])),
            ("wl4_bezel", box([0.15, y0 + 0.02, 0.033], [0.08, 0.012, 0.004])),
        ]


@dataclass
class Wl4BlueArt:
    """藍色海報牆的建模版：下半深藍帶（navy）、白色細線塗鴉與小圓點、黃／粉／青色大圓環、一排彩色公告紙（papers）加木牌（照片 #1092、#876、#672、#1608）。沿 x 長 length，正面朝 +z，貼牆。"""

    length: float = 4.0
    seed: int = 0
    navy: bool = True
    papers: int = 0
    plates: int = 0

    def parts(self) -> list[Part]:
        L = self.length
        rng = np.random.RandomState(self.seed)
        out: list[Part] = []
        if self.navy:
            out.append(("wl4_navy", box([0, 0.52, 0.004], [L, 0.9, 0.008])))
            out.append(("wl4_blue2", box([0, 0.985, 0.006], [L, 0.03, 0.012])))
        ring_mats = ("wl4_ringy", "wl4_ringp", "wl4_ringc")
        for i in range(max(1, int(L / 2.0))):
            x = -L / 2 + (i + 0.5) * L / max(1, int(L / 2.0)) + rng.uniform(-0.3, 0.3)
            r = rng.uniform(0.18, 0.32)
            y = rng.uniform(0.35, 0.7) if self.navy else rng.uniform(0.5, 1.0)
            m = ring_mats[int(rng.randint(3))]
            out.append((m, cylinder([x, y, 0.008], [x, y, 0.014], r, 20)))
            out.append(("wl4_navy" if self.navy else "wl4_blue0", cylinder([x, y, 0.014], [x, y, 0.018], r * 0.8, 20)))
        for _ in range(int(L * 3)):
            wdt = rng.uniform(0.25, 0.9)
            x = rng.uniform(-L / 2 + wdt / 2, L / 2 - wdt / 2)
            y = rng.uniform(0.15, 2.2)
            out.append(("wl4_white", box([x, y, 0.009], [wdt, 0.006, 0.004])))
        for _ in range(int(L * 4)):
            x, y = rng.uniform(-L / 2, L / 2), rng.uniform(0.12, 2.3)
            out.append(("wl4_white", cylinder([x, y, 0.008], [x, y, 0.012], rng.uniform(0.012, 0.025), 8)))
        pm = ("wl4_pp1", "wl4_pp2", "wl4_pp3", "wl4_pp4", "wl4_pp5")
        if self.papers:
            step = L / self.papers
            for i in range(self.papers):
                x = -L / 2 + (i + 0.5) * step + rng.uniform(-0.03, 0.03)
                pw, ph = rng.uniform(0.38, 0.56) * min(1.0, step / 0.6), rng.uniform(0.5, 0.78)
                y0 = rng.uniform(1.15, 1.35)
                out.append((pm[int(rng.randint(5))], box([x, y0 + ph / 2, 0.012], [pw, ph, 0.006])))
                out.append(("wl4_white", box([x, y0 + ph * 0.72, 0.016], [pw - 0.06, ph * 0.3, 0.004])))
                for k in range(3):
                    out.append(("wl4_ink", box([x, y0 + ph * (0.4 - 0.1 * k), 0.016], [pw - 0.1, 0.012, 0.004])))
        for i in range(self.plates):
            x = -L / 2 + (i + 0.5) * L / self.plates
            y = rng.uniform(1.25, 1.6)
            s = rng.uniform(0.2, 0.34)
            out.append(("wl4_plate", box([x, y, 0.014], [s, s * 0.7, 0.008])))
            out.append(("wl4_plate", box([x, y + s * 0.35 + s * 0.12, 0.014], [s * 0.7, s * 0.24, 0.008], yaw=0)))
            out.append(("wl4_ink", box([x, y, 0.019], [s * 0.6, 0.01, 0.003])))
        return out
