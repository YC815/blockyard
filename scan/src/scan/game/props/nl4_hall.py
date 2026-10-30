"""四樓內廊盡頭小區（紅籃、飲水機、茶水櫃）的東西。照片 #1060、#1100、#1120、#1160、#978、#1020。
原點在物件正下方地面、正面朝 +z、單位公尺。材質名都以 nl4_ 開頭。"""

from __future__ import annotations

from dataclasses import dataclass

import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def bx(x0, x1, y0, y1, z0, z1) -> trimesh.Trimesh:
    return box([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], [x1 - x0, y1 - y0, z1 - z0])


@dataclass
class Nl4Dispenser:
    """飲水機：白色直立櫃（上面一個斜面的機頭，深色螢幕、三顆紅綠藍指示燈、出水口發藍光、接水盤）（照片 #1060、#1120、#1160）。"""

    width: float = 0.42
    depth: float = 0.40
    base_h: float = 0.80
    top_h: float = 0.50

    def parts(self) -> list[Part]:
        w, d, bh, th = self.width, self.depth, self.base_h, self.top_h
        z0, z1 = -d / 2, d / 2
        out: list[Part] = [
            ("nl4_white", bx(-w / 2, w / 2, 0, bh, z0, z1)),
            ("nl4_tray", bx(-w / 2 - 0.01, w / 2 + 0.01, bh, bh + 0.03, z0, z1 + 0.02)),
            ("nl4_white", bx(-w / 2, w / 2, bh + 0.03, bh + th, z0, z1 - 0.05)),
            ("nl4_screen", bx(-w * 0.32, w * 0.1, bh + th - 0.16, bh + th - 0.04, z1 - 0.052, z1 - 0.046)),
            ("nl4_white", bx(-w / 2, w / 2, bh + 0.17, bh + 0.33, z1 - 0.05, z1 + 0.04)),
        ]
        for i, m in enumerate(("nl4_led_r", "nl4_led_g", "nl4_led_b")):
            out.append((m, cylinder([-0.07 + i * 0.07, bh + 0.25, z1 + 0.04], [-0.07 + i * 0.07, bh + 0.25, z1 + 0.05], 0.011, 10)))
        out.append(("nl4_glow", bx(-0.015, 0.015, bh + 0.1, bh + 0.17, z1 + 0.0, z1 + 0.03)))
        return out


@dataclass
class Nl4SinkCab:
    """茶水櫃：米白色對開門矮櫃、白色檯面嵌不鏽鋼水槽、鵝頸水龍頭、貼牆說明紙（照片 #1100、#1120）。背面（靠牆）朝 -z。"""

    width: float = 0.95
    depth: float = 0.55
    height: float = 0.86

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        out: list[Part] = [
            ("nl4_cab", bx(-w / 2, w / 2, 0.04, h - 0.03, -d / 2, d / 2)),
            ("nl4_dark", bx(-w / 2 + 0.02, w / 2 - 0.02, 0, 0.04, -d / 2 + 0.03, d / 2 - 0.03)),
            ("nl4_top", bx(-w / 2 - 0.01, w / 2 + 0.01, h - 0.03, h, -d / 2, d / 2 + 0.02)),
            ("nl4_steel", bx(-w * 0.35, w * 0.3, h, h + 0.003, -d * 0.3, d * 0.3)),
            ("nl4_dark", bx(-0.004, 0.004, 0.1, h - 0.1, d / 2 + 0.001, d / 2 + 0.004)),
            ("nl4_steel", cylinder([0, h, -d / 2 + 0.06], [0, h + 0.3, -d / 2 + 0.06], 0.012, 10)),
            ("nl4_steel", cylinder([0, h + 0.3, -d / 2 + 0.06], [0, h + 0.3, -d / 2 + 0.2], 0.01, 10)),
        ]
        return out


@dataclass
class Nl4BasketCart:
    """黑色雙層置物推車：上層紅色塑膠提籃（裡面紙餐盒）、下層灰籃、四個小輪（照片 #1060、#1100、#1080）。"""

    width: float = 0.5
    depth: float = 0.36
    height: float = 0.78

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        out: list[Part] = []
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append(("nl4_dark", cylinder([sx * (w / 2 - 0.015), 0.05, sz * (d / 2 - 0.015)], [sx * (w / 2 - 0.015), h, sz * (d / 2 - 0.015)], 0.01, 8)))
                out.append(("nl4_dark", cylinder([sx * (w / 2 - 0.015), 0.0, sz * (d / 2 - 0.015)], [sx * (w / 2 - 0.015), 0.05, sz * (d / 2 - 0.015)], 0.025, 8)))
        for y in (0.25, h - 0.28):
            out.append(("nl4_gray", bx(-w / 2, w / 2, y, y + 0.025, -d / 2, d / 2)))
        by = h - 0.26
        out += [
            ("nl4_red", bx(-w / 2 - 0.03, w / 2 + 0.03, by, by + 0.03, -d / 2 - 0.03, d / 2 + 0.03)),
            ("nl4_red", bx(-w / 2 - 0.03, -w / 2 - 0.01, by, by + 0.2, -d / 2 - 0.03, d / 2 + 0.03)),
            ("nl4_red", bx(w / 2 + 0.01, w / 2 + 0.03, by, by + 0.2, -d / 2 - 0.03, d / 2 + 0.03)),
            ("nl4_red", bx(-w / 2 - 0.03, w / 2 + 0.03, by, by + 0.2, -d / 2 - 0.03, -d / 2 - 0.01)),
            ("nl4_red", bx(-w / 2 - 0.03, w / 2 + 0.03, by, by + 0.2, d / 2 + 0.01, d / 2 + 0.03)),
            ("nl4_paper", bx(-0.15, 0.15, by + 0.03, by + 0.1, -0.1, 0.1)),
            ("nl4_gray", bx(-w / 2, w / 2, 0.25, 0.42, -d / 2, -d / 2 + 0.015)),
            ("nl4_gray", bx(-w / 2, w / 2, 0.25, 0.42, d / 2 - 0.015, d / 2)),
        ]
        return out


@dataclass
class Nl4Mops:
    """靠牆的三支拖把／刮水棒（紫色握把、銀色桿）（照片 #1120、#1160）。原點在靠牆那面的地上，牆在 -z。"""

    def parts(self) -> list[Part]:
        out: list[Part] = []
        for x, lean in ((-0.25, 0.05), (0.0, 0.1), (0.25, 0.03)):
            out.append(("nl4_steel", cylinder([x, 0.0, -0.02], [x, 1.25, -0.02 - lean], 0.009, 8)))
            out.append(("nl4_purple", cylinder([x, 1.05, -0.02 - lean * 0.85], [x, 1.35, -0.02 - lean], 0.013, 8)))
        return out


@dataclass
class Nl4Slab:
    """單一材質的實心板：小樹屋的隔牆、教室側玻璃後的暗板、出口燈。寬 width（x）、深 depth（z）、高 height，底部離地 y0，材質 nl4_<mat>。"""

    width: float = 0.06
    depth: float = 1.8
    height: float = 2.4
    y0: float = 0.0
    mat: str = "part"

    def parts(self) -> list[Part]:
        return [(f"nl4_{self.mat}", bx(-self.width / 2, self.width / 2, self.y0, self.y0 + self.height, -self.depth / 2, self.depth / 2))]


@dataclass
class Nl4TreeTable:
    """小樹屋的白色長桌：白色桌面、黑色細金屬腳（照片 #950、#624）。長邊沿 x，靠牆那邊在 -z。"""

    width: float = 1.2
    depth: float = 0.6
    height: float = 0.74

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        out: list[Part] = [("nl4_tbl_top", bx(-w / 2, w / 2, h - 0.03, h, -d / 2, d / 2))]
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append(("nl4_tbl_leg", bx(sx * (w / 2 - 0.05) - 0.02, sx * (w / 2 - 0.05) + 0.02, 0, h - 0.03, sz * (d / 2 - 0.05) - 0.02, sz * (d / 2 - 0.05) + 0.02)))
        return out


@dataclass
class Nl4YellowChair:
    """小樹屋的黃色塑膠椅：黃色座面與弧形椅背、黑色細腳（照片 #600、#950）。正面朝 +z，椅背在 -z。"""

    def parts(self) -> list[Part]:
        out: list[Part] = [("nl4_chair", bx(-0.22, 0.22, 0.44, 0.47, -0.22, 0.22)), ("nl4_chair", bx(-0.22, 0.22, 0.47, 0.86, -0.24, -0.20))]
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append(("nl4_tbl_leg", bx(sx * 0.19 - 0.015, sx * 0.19 + 0.015, 0, 0.44, sz * 0.19 - 0.015, sz * 0.19 + 0.015)))
        return out


_SEG = {1: "bc", 2: "abged", 3: "abgcd", 4: "fgbc", 5: "afgcd", 6: "afgedc", 7: "abc", 8: "abcdefg"}


def _digit(n: int, cx: float, y0: float, h: float, z: float) -> list[Part]:
    """七段數字貼膜（白色半透明薄片），貼在 z 面上、中心 cx、底 y0、高 h。"""
    w, t = h * 0.5, h * 0.16
    half = (h - t) / 2
    box_of = {"a": (0, h - t / 2, w, t), "g": (0, h / 2, w, t), "d": (0, t / 2, w, t),
              "f": (-w / 2 + t / 2, h / 2 + half / 2, t, half), "b": (w / 2 - t / 2, h / 2 + half / 2, t, half),
              "e": (-w / 2 + t / 2, h / 2 - half / 2, t, half), "c": (w / 2 - t / 2, h / 2 - half / 2, t, half)}
    return [("nl4_digit", box([cx + x, y0 + y, z], [sx, sy, 0.004])) for k in _SEG[n] for x, y, sx, sy in [box_of[k]]]


@dataclass
class Nl4Front:
    """小樹屋面向內廊的玻璃隔間：黑框、東段清玻璃（貼白色數字貼膜，數字在房間中心偏東 0.12 m）、西端 0.7 m 的門洞＋一扇開著的玻璃門（門板往房間內倒）
    （照片 #640、#720、#1200~#1440）。圖案膜另用 PhotoBox 貼照片。沿 x（+x＝+u 東）長 width，z=0 是玻璃面，+z 朝內廊、房間在 -z。"""

    width: float = 1.65
    height: float = 2.25
    digit: int = 0
    door_w: float = 0.7

    def parts(self) -> list[Part]:
        W, h, f = self.width, self.height, 0.05
        x0, x1 = -W / 2, W / 2
        xd = x0 + self.door_w  # 門洞東緣
        out: list[Part] = []
        for x in (x0 + f / 2, xd, x1 - f / 2):
            out.append(("black_metal", box([x, h / 2, 0], [f, h, f])))
        out.append(("black_metal", box([(xd + x1) / 2, 0.04, 0], [x1 - xd, 0.08, f])))
        out.append(("black_metal", box([0, h - f / 2, 0], [W, f, f])))
        out.append(("glass", box([(xd + x1) / 2, h / 2, 0], [x1 - xd - f, h - 0.14, 0.01])))
        if self.digit:
            out += _digit(self.digit, 0.12, 0.25, 0.55, 0.013)
        lw = self.door_w - 0.08  # 開著的門板：鉸鏈在西端柱子，倒向房間（-z）
        out.append(("glass", box([x0 + 0.05, h / 2 - 0.05, -lw / 2 - 0.02], [0.012, h - 0.2, lw])))
        out.append(("black_metal", box([x0 + 0.05, 0.02, -lw / 2 - 0.02], [0.04, 0.04, lw])))
        out.append(("black_metal", box([x0 + 0.05, h - 0.12, -lw / 2 - 0.02], [0.04, 0.05, lw])))
        out.append(("black_metal", box([x0 + 0.05, h / 2 - 0.05, -lw - 0.02], [0.04, h - 0.15, 0.05])))
        return out


@dataclass
class Nl4Film:
    """小樹屋玻璃上的圖案膜：0.25 m 一格，每格半圓／四分之一圓／整圓，灰綠、米棕、白三色，底下一層半透明霧面（照片 #640、#912）。
    正面朝 +z，原點在膜下緣中心，沿 x 長 width、沿 y 高 height。"""

    width: float = 0.8
    height: float = 0.75
    cell: float = 0.25
    y0: float = 1.2

    def parts(self) -> list[Part]:
        from shapely.affinity import rotate
        from shapely.geometry import Point, box as sbox

        W, H, c = self.width, self.height, self.cell
        out: list[Part] = [("nl4_film", bx(-W / 2, W / 2, 0, H, 0, 0.003))]
        nx, ny = max(1, int(round(W / c))), max(1, int(round(H / c)))
        mats = ("nl4_pat_a", "nl4_pat_b", "nl4_pat_c")
        for i in range(nx):
            for j in range(ny):
                k = (i * 5 + j * 3) % 7
                cx, cy = -W / 2 + (i + 0.5) * W / nx, (j + 0.5) * H / ny
                r = min(W / nx, H / ny) * 0.42
                disk = Point(0, 0).buffer(r, 24)
                shape = (disk, disk.intersection(sbox(-r, 0, r, r)), disk.intersection(sbox(0, 0, r, r)), disk.intersection(sbox(-r, -r, 0, r)))[k % 4]
                shape = rotate(shape, 90 * ((i + 2 * j) % 4), origin=(0, 0))
                if shape.is_empty or shape.area < 1e-5:
                    continue
                m = trimesh.creation.extrude_polygon(shape, 0.003)
                m.apply_translation([cx, cy, 0.003])
                out.append((mats[(i + j + k) % 3], m))
        return [(n, g.copy().apply_translation([0, self.y0, 0])) for n, g in out]


@dataclass
class Nl4TvCart:
    """電視推車：黑色立柱＋底座＋小輪、掛一台黑色螢幕（正面朝 +z）（照片 #230、#400）。"""

    width: float = 0.9
    height: float = 0.55

    def parts(self) -> list[Part]:
        w, h = self.width, self.height
        out: list[Part] = [("nl4_dark", bx(-0.3, 0.3, 0.05, 0.09, -0.25, 0.25)), ("nl4_dark", bx(-0.03, 0.03, 0.09, 1.6, -0.03, 0.03)),
                           ("nl4_dark", bx(-w / 2, w / 2, 1.0, 1.0 + h, -0.06, 0.0)), ("nl4_tvscreen", bx(-w / 2 + 0.02, w / 2 - 0.02, 1.02, 0.98 + h, 0.0, 0.004))]
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append(("nl4_dark", cylinder([sx * 0.26, 0.0, sz * 0.2], [sx * 0.26, 0.05, sz * 0.2], 0.03, 8)))
        return out


@dataclass
class Nl4Dolphin:
    """藍色海豚玩偶（長條身體、尾鰭、背鰭），堆在電視推車旁（照片 #230）。"""

    def parts(self) -> list[Part]:
        return [("nl4_dolphin", bx(-0.4, 0.4, 0.0, 0.22, -0.12, 0.12)), ("nl4_dolphin", bx(0.4, 0.62, 0.1, 0.3, -0.1, 0.1)),
                ("nl4_dolphin", bx(-0.1, 0.1, 0.22, 0.36, -0.03, 0.03)), ("nl4_white", bx(-0.3, 0.0, 0.22, 0.4, -0.12, 0.12))]


@dataclass
class Nl4Downlight:
    """天花板嵌燈（白色圓環、發光）＋吊在天花板的出風口方格（照片 #500、#624）。ceil＝天花板高度。"""

    ceil: float = 2.29
    vent: bool = False

    def parts(self) -> list[Part]:
        c = self.ceil
        if self.vent:
            return [("nl4_vent", bx(-0.3, 0.3, c - 0.015, c, -0.3, 0.3)), ("nl4_dark", bx(-0.24, 0.24, c - 0.018, c - 0.015, -0.24, 0.24))]
        return [("nl4_ring", cylinder([0, c - 0.012, 0], [0, c, 0], 0.1, 16)), ("lamp_glow", cylinder([0, c - 0.016, 0], [0, c - 0.012, 0], 0.07, 16))]


@dataclass
class Nl4Mat:
    """飲水機前的灰藍色地墊（照片 #1000）。"""

    def parts(self) -> list[Part]:
        return [("nl4_mat", bx(-0.28, 0.28, 0, 0.012, -0.22, 0.22))]


for _c in (Nl4Film, Nl4TvCart, Nl4Dolphin, Nl4Front, Nl4Downlight, Nl4Mat, Nl4Dispenser, Nl4Slab, Nl4TreeTable, Nl4YellowChair, Nl4SinkCab, Nl4BasketCart, Nl4Mops):
    _c.no_fit = True
del _c
