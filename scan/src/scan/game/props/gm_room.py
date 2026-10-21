"""公民素養坊教室：靠牆、吊頂的東西。
西牆整排木紋玻璃門高櫃、東牆嵌入式收納櫃（下櫃＋上層玻璃門櫃，中間凹進去放 BenQ 觸控大螢幕）、螢幕前的視訊會議棒、
壁掛冷氣、天花板方形平板燈、吊扇式排風扇、大梁（東西向、南北向、沿牆的）、掃地機器人座、牆上的小喇叭與圓形感應器。
原點都在物件正下方地面、正面朝 +z、單位公尺、高度都是離地。"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]

GAP = 0.006  # 門片之間的縫


def _disk(r: float, t: float, center, sections: int = 24) -> trimesh.Trimesh:
    """水平圓盤（法向 y）。"""
    m = trimesh.creation.cylinder(radius=r, height=t, sections=sections)
    m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    m.apply_translation(center)
    return m


def _ring(r_in: float, r_out: float, t: float, center, sections: int = 32) -> trimesh.Trimesh:
    m = trimesh.creation.annulus(r_in, r_out, t, sections=sections)
    m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    m.apply_translation(center)
    return m


def _books(x0: float, x1: float, y: float, z0: float, z1: float, seed: int) -> list[Part]:
    """一格層板上的書／檔案夾：幾疊不同高度、顏色的方塊，留一點空位（照片 #0、#2580、#4500）。"""
    out: list[Part] = []
    w = x1 - x0
    mats = ("gmRoom_book1", "gmRoom_book2", "gmRoom_book3", "gmRoom_book1")
    x = x0 + 0.02
    k = seed
    while x < x1 - 0.06:
        bw = min(0.08 + 0.05 * ((k * 7) % 4), x1 - 0.02 - x)
        if (k * 5) % 7 in (0, 2, 4):  # 大約一半有東西，其他空著（照片裡櫃子沒塞滿）
            bh = 0.20 + 0.03 * ((k * 3) % 4)
            out.append((mats[k % 4], box([x + bw / 2, y + bh / 2, (z0 + z1) / 2 + 0.02], [bw - 0.005, bh, (z1 - z0) * 0.75])))
        x += bw
        k += 1
    return out if w > 0.1 else []


def _glass_door(x0: float, x1: float, y0: float, y1: float, zf: float, pull: str, frame: float = 0.065) -> list[Part]:
    """玻璃門：木框（左右門梃、上下冒頭）＋玻璃＋門下方的直立銀色把手（pull：l／r 在左／右邊，- 沒有）。zf：門片正面。"""
    t = 0.02
    zc = zf - t / 2
    xa, xb = x0 + GAP / 2, x1 - GAP / 2
    ya, yb = y0 + GAP / 2, y1 - GAP / 2
    out: list[Part] = [
        ("gmRoom_wood", box([xa + frame / 2, (ya + yb) / 2, zc], [frame, yb - ya, t])),
        ("gmRoom_wood", box([xb - frame / 2, (ya + yb) / 2, zc], [frame, yb - ya, t])),
        ("gmRoom_wood", box([(xa + xb) / 2, ya + frame * 0.6, zc], [xb - xa - 2 * frame, frame * 1.2, t])),
        ("gmRoom_wood", box([(xa + xb) / 2, yb - frame / 2, zc], [xb - xa - 2 * frame, frame, t])),
        ("glass", box([(xa + xb) / 2, (ya + yb) / 2, zc], [xb - xa - 2 * frame + 0.01, yb - ya - 2.2 * frame + 0.01, 0.005])),
    ]
    if pull in "lr" and pull:
        px = xa + frame / 2 if pull == "l" else xb - frame / 2
        out.append(("gmRoom_pull", box([px, ya + frame * 1.2 + 0.09, zf + 0.004], [0.022, 0.11, 0.008])))
    return out


@dataclass
class GmRoomTallCab:
    """木紋玻璃門高櫃：西牆整排，下段木門、中段玻璃門（裡面兩層層板、檔案夾）、上段木門頂到 2.45 m（照片 #2580、#2460、#4500、#2400）。
    門片寬一樣，玻璃門下方有直立銀色把手，兩扇一組對開。length：沿牆總長、depth：深、height：總高。"""

    length: float = 3.62
    depth: float = 0.44
    height: float = 2.45
    doors: int = 9
    lower_top: float = 0.95  # 下段木門頂
    glass_top: float = 2.03  # 玻璃門頂
    plinth: float = 0.06
    shelves: list = field(default_factory=lambda: [1.33, 1.68])

    def parts(self) -> list[Part]:
        L, d, H = self.length, self.depth, self.height
        zf = d / 2  # 門片正面
        out: list[Part] = [
            ("gmRoom_inside", box([0, H / 2, -d / 2 + 0.01], [L, H, 0.02])),  # 背板
            ("gmRoom_wood", box([-L / 2 + 0.01, H / 2, 0], [0.02, H, d])),  # 側板
            ("gmRoom_wood", box([L / 2 - 0.01, H / 2, 0], [0.02, H, d])),
            ("gmRoom_wood", box([0, H - 0.01, -0.01], [L, 0.02, d - 0.02])),  # 頂板
            ("gmRoom_seam", box([0, self.plinth / 2, zf - 0.04], [L, self.plinth, 0.02])),  # 踢腳（退縮的暗色）
            ("gmRoom_seam", box([0, (self.plinth + self.lower_top) / 2, zf - 0.03], [L - 0.02, self.lower_top - self.plinth, 0.02])),  # 下段門縫背
            ("gmRoom_seam", box([0, (self.glass_top + H - 0.02) / 2, zf - 0.03], [L - 0.02, H - 0.02 - self.glass_top, 0.02])),  # 上段門縫背
            ("gmRoom_wood", box([0, self.lower_top + 0.01, -0.01], [L - 0.04, 0.02, d - 0.04])),  # 玻璃段底板
        ]
        for y in self.shelves:
            out.append(("gmRoom_wood", box([0, y, -0.02], [L - 0.04, 0.02, d - 0.06])))
        w = L / self.doors
        for i in range(self.doors):
            x0, x1 = -L / 2 + i * w, -L / 2 + (i + 1) * w
            xc = (x0 + x1) / 2
            out.append(("gmRoom_wood", box([xc, (self.plinth + self.lower_top) / 2, zf - 0.01], [w - GAP, self.lower_top - self.plinth - GAP, 0.02])))
            out.append(("gmRoom_wood", box([xc, (self.glass_top + H - 0.02) / 2, zf - 0.01], [w - GAP, H - 0.02 - self.glass_top - GAP, 0.02])))
            out += _glass_door(x0, x1, self.lower_top, self.glass_top, zf, "r" if i % 2 == 0 else "l")
            for j, y in enumerate([self.lower_top + 0.02] + [s + 0.01 for s in self.shelves]):
                out += _books(x0 + 0.01, x1 - 0.01, y, -d / 2 + 0.03, zf - 0.05, i * 3 + j)
        return out


@dataclass
class GmRoomUpperCab:
    """東牆上層櫃：坐在下櫃檯面上、頂到 2.05 m，門片照 pattern（w 木門、g 玻璃門），玻璃門裡三層層板放書（照片 #0、#540、#120）。
    pulls：每扇門把手在左（l）右（r）或沒有（-）。y0：底（下櫃檯面高）。"""

    length: float = 1.80
    depth: float = 0.44
    height: float = 2.05
    y0: float = 0.90
    pattern: str = "wggg"
    pulls: str = "-rrl"
    shelves: list = field(default_factory=lambda: [1.30, 1.66])

    def parts(self) -> list[Part]:
        L, d, H, y0 = self.length, self.depth, self.height, self.y0
        zf = d / 2
        out: list[Part] = [
            ("gmRoom_inside", box([0, (y0 + H) / 2, -d / 2 + 0.01], [L, H - y0, 0.02])),
            ("gmRoom_wood", box([-L / 2 + 0.01, (y0 + H) / 2, 0], [0.02, H - y0, d])),
            ("gmRoom_wood", box([L / 2 - 0.01, (y0 + H) / 2, 0], [0.02, H - y0, d])),
            ("gmRoom_wood", box([0, H - 0.01, 0], [L, 0.02, d])),
            ("gmRoom_wood", box([0, y0 + 0.01, -0.01], [L - 0.04, 0.02, d - 0.04])),
        ]
        for y in self.shelves:
            out.append(("gmRoom_wood", box([0, y, -0.02], [L - 0.04, 0.02, d - 0.06])))
        n = len(self.pattern)
        w = L / n
        for i, kind in enumerate(self.pattern):
            x0, x1 = -L / 2 + i * w, -L / 2 + (i + 1) * w
            pull = self.pulls[i] if i < len(self.pulls) else "-"
            if kind == "w":
                out.append(("gmRoom_wood", box([(x0 + x1) / 2, (y0 + H) / 2, zf - 0.01], [w - GAP, H - y0 - 0.02, 0.02])))
                continue
            out += _glass_door(x0, x1, y0, H - 0.01, zf, pull)
            for j, y in enumerate([y0 + 0.02] + [s + 0.01 for s in self.shelves]):
                out += _books(x0 + 0.01, x1 - 0.01, y, -d / 2 + 0.03, zf - 0.05, i * 5 + j + 2)
        return out


@dataclass
class GmRoomBaseCab:
    """東牆下櫃：木紋門片、抽屜，檯面 0.90 m，底下退縮踢腳（照片 #240、#420、#540）。
    cols：由左（-x）到右每一欄 [寬, 種類]；door＝整片門、drw2＝上面一格抽屜下面門、drw3＝三格抽屜。門片沒有外露把手（按壓式）。"""

    length: float = 4.10
    depth: float = 0.50
    height: float = 0.90
    top_t: float = 0.03
    plinth: float = 0.07
    cols: list = field(default_factory=lambda: [[0.45, "door"]] * 4 + [[0.425, "drw2"]] * 4 + [[0.30, "drw3"], [0.30, "door"]])

    def parts(self) -> list[Part]:
        L, d, H, t = self.length, self.depth, self.height, self.top_t
        zf = d / 2 - 0.02  # 門片正面（檯面多凸 2 cm）
        out: list[Part] = [
            ("gmRoom_top", box([0, H - t / 2, 0], [L, t, d])),
            ("gmRoom_seam", box([0, (self.plinth + H - t) / 2, zf - 0.03], [L - 0.01, H - t - self.plinth, 0.02])),
            ("gmRoom_inside", box([0, (H - t) / 2, -0.02], [L, H - t, d - 0.08])),
            ("gmRoom_seam", box([0, self.plinth / 2, zf - 0.06], [L, self.plinth, 0.02])),
            ("gmRoom_wood", box([-L / 2 + 0.01, (H - t) / 2, -0.01], [0.02, H - t, d - 0.02])),
            ("gmRoom_wood", box([L / 2 - 0.01, (H - t) / 2, -0.01], [0.02, H - t, d - 0.02])),
        ]
        scale = L / sum(c[0] for c in self.cols)
        x = -L / 2
        y0, y1 = self.plinth, H - t
        for w, kind in self.cols:
            w *= scale
            xc = x + w / 2
            if kind == "drw3":
                rows = [y0 + (y1 - y0) * k / 3 for k in range(4)]
            elif kind == "drw2":
                rows = [y0, y1 - 0.24, y1]
            else:
                rows = [y0, y1]
            for a, b in zip(rows[:-1], rows[1:]):
                out.append(("gmRoom_wood", box([xc, (a + b) / 2, zf - 0.01], [w - GAP, b - a - GAP, 0.02])))
            x += w
        return out


@dataclass
class GmRoomTV:
    """BenQ 觸控大螢幕：黑色窄邊框、暗色亮面螢幕、底下一條灰藍色喇叭橫條（左邊三顆紅色指示燈、中間按鍵）（照片 #0、#540、#300）。y0：螢幕底離地。"""

    width: float = 1.70
    height: float = 1.08
    depth: float = 0.08
    y0: float = 0.95

    def parts(self) -> list[Part]:
        w, h, d, y0 = self.width, self.height, self.depth, self.y0
        bar = 0.075
        top = y0 + h
        out: list[Part] = [
            ("gmRoomTV_bezel", box([0, (y0 + bar + top) / 2, 0], [w, h - bar, d])),
            ("gmRoomTV_screen", box([0, (y0 + bar + top) / 2 + 0.005, d / 2 + 0.001], [w - 0.03, h - bar - 0.04, 0.002])),
            ("gmRoomTV_bar", box([0, y0 + bar / 2, 0.005], [w + 0.01, bar, d + 0.01])),
            ("gmRoomTV_btn", box([0, y0 + bar / 2, d / 2 + 0.011], [0.16, 0.025, 0.004])),
        ]
        for k in range(3):
            out.append(("gmRoomTV_led", box([-w / 2 + 0.03, y0 + bar + 0.08 + k * 0.035, d / 2 + 0.003], [0.012, 0.012, 0.004])))
        return out


@dataclass
class GmRoomSoundbar:
    """視訊會議棒：深灰色長條、正面中間一顆圓形鏡頭（照片 #420、#540），放在下櫃檯面上（y0＝檯面高）。"""

    length: float = 0.85
    height: float = 0.085
    depth: float = 0.08
    y0: float = 0.90

    def parts(self) -> list[Part]:
        L, h, d, y0 = self.length, self.height, self.depth, self.y0
        c = [0.08, y0 + h / 2, d / 2]
        return [
            ("gmRoomBar_body", box([0, y0 + h / 2, 0], [L, h, d])),
            ("gmRoomBar_knob", cylinder(c, [c[0], c[1], c[2] + 0.012], 0.035, 20)),
            ("gmRoomBar_knob", cylinder([-0.06, c[1], c[2]], [-0.06, c[1], c[2] + 0.008], 0.018, 16)),
        ]


@dataclass
class GmRoomAC:
    """壁掛式冷氣室內機：白色機身、前面板一條橫向分線、底部深色出風口；右邊（+x）一小段白色配管蓋往下接一個白色小盒（照片 #750、#1500、#1020）。
    y0：機身底離地。原點在機身背面（貼牆），清單用 "wall": true 貼到牆上。"""

    width: float = 0.95
    height: float = 0.30
    depth: float = 0.23
    y0: float = 2.32

    def parts(self) -> list[Part]:
        w, h, d, y0 = self.width, self.height, self.depth, self.y0
        z = d / 2  # 原點在背面（貼牆）：機身中心往前半個深度
        out: list[Part] = [
            ("gmRoomAC_body", box([0, y0 + h * 0.55, z], [w, h * 0.9, d])),
            ("gmRoomAC_body", box([0, y0 + h * 0.05, z - 0.03], [w * 0.97, h * 0.1, d - 0.06])),  # 底部往內收
            ("gmRoomAC_dark", box([0, y0 + h * 0.12, z + d / 2 - 0.035], [w * 0.86, 0.035, 0.07])),  # 出風口
            ("gmRoomAC_line", box([0, y0 + h * 0.62, z + d / 2 + 0.001], [w * 0.98, 0.004, 0.003])),  # 面板分線
            ("gmRoomAC_dark", box([-w / 2 + 0.12, y0 + h * 0.8, z + d / 2 + 0.002], [0.06, 0.012, 0.003])),  # 廠牌字
            ("gmRoomAC_body", box([w / 2 - 0.06, y0 - 0.06, 0.03], [0.06, 0.12, 0.06])),  # 配管蓋
            ("gmRoomAC_box", box([w / 2 + 0.03, y0 - 0.17, 0.035], [0.11, 0.14, 0.07])),  # 小白盒
        ]
        return out


@dataclass
class GmRoomPanelLight:
    """方形 LED 平板燈：白色鋁框、整片發光，貼在天花板（或梁底）下面（照片 #750、#4140、#2460）。height：燈頂（貼的那個面）離地。"""

    width: float = 0.60
    height: float = 2.99
    t: float = 0.05

    def parts(self) -> list[Part]:
        w, top, t = self.width, self.height, self.t
        f = 0.03
        out: list[Part] = [("gmRoomLight_frame", box([0, top - t / 2 + 0.005, 0], [w - 0.01, t - 0.01, w - 0.01]))]
        for sx, sz, a, b in ((0, 1, w, f), (0, -1, w, f), (1, 0, f, w), (-1, 0, f, w)):
            out.append(("gmRoomLight_frame", box([sx * (w - f) / 2, top - t / 2, sz * (w - f) / 2], [a, t, b])))
        out.append(("lamp_glow", box([0, top - t + 0.004, 0], [w - 2 * f, 0.004, w - 2 * f])))
        return out


@dataclass
class GmRoomFan:
    """天花板吊扇式排風扇：白色方框面板、中間圓形扇罩（同心圓環＋中心蓋）、四角鏤空看到裡面的暗色（照片 #720、#4140、#4260）。height：面板頂離地。"""

    width: float = 0.58
    height: float = 2.99

    def parts(self) -> list[Part]:
        w, top = self.width, self.height
        f = 0.04
        y = top - 0.03
        out: list[Part] = [("gmRoomFan_dark", box([0, top - 0.012, 0], [w - 2 * f, 0.024, w - 2 * f]))]
        for sx, sz, a, b in ((0, 1, w, f), (0, -1, w, f), (1, 0, f, w), (-1, 0, f, w)):
            out.append(("gmRoomFan_white", box([sx * (w - f) / 2, y + 0.005, sz * (w - f) / 2], [a, 0.05, b])))
        out.append(("gmRoomFan_white", _disk(0.06, 0.03, [0, y - 0.005, 0])))
        for r in (0.11, 0.17, 0.23):
            out.append(("gmRoomFan_white", _ring(r - 0.012, r, 0.02, [0, y, 0])))
        for a in range(4):  # 扇罩四支輻條＋四角的花瓣形撐片
            ang = a * np.pi / 2 + np.pi / 4
            out.append(("gmRoomFan_white", box([np.cos(ang) * 0.12, y, np.sin(ang) * 0.12], [0.24, 0.02, 0.02], -ang)))
            out.append(("gmRoomFan_white", box([np.cos(ang) * 0.30, y, np.sin(ang) * 0.30], [0.12, 0.02, 0.05], -ang)))
        return out


@dataclass
class GmRoomBeam:
    """天花板大梁／包樑：一個方塊，從 y0（梁底）到 height（埋進天花板），mat 指定顏色（湖水藍或白）（照片 #3000、#2460、#4140、#120）。
    length：沿 x 長、width：沿 z 寬。"""

    length: float = 3.0
    width: float = 0.4
    y0: float = 2.45
    height: float = 3.12
    mat: str = "gmRoom_beamAqua"

    def parts(self) -> list[Part]:
        return [(self.mat, box([0, (self.y0 + self.height) / 2, 0], [self.length, self.height - self.y0, self.width]))]


@dataclass
class GmRoomVacDock:
    """掃地機器人基地台：白色直立集塵座（頂上黑色蓋縫）、前面灰色斜坡底板、機器人停在上面（白色圓盤、灰藍色上蓋）（照片 #60、#240）。正面朝 +z。"""

    width: float = 0.36
    depth: float = 0.48

    def parts(self) -> list[Part]:
        w = self.width
        out: list[Part] = [
            ("gmRoomDock_mat", box([0, 0.005, 0.02], [w + 0.08, 0.01, self.depth + 0.04])),
            ("gmRoomDock_white", box([0, 0.24, -self.depth / 2 + 0.11], [w, 0.48, 0.22])),
            ("gmRoomDock_grey", box([0, 0.485, -self.depth / 2 + 0.11], [w - 0.02, 0.01, 0.2])),
            ("gmRoomDock_grey", box([0, 0.03, 0.08], [w, 0.04, 0.30])),
            ("gmRoomDock_white", cylinder([0, 0.05, 0.10], [0, 0.135, 0.10], 0.17, 28)),
            ("gmRoomDock_grey", cylinder([0, 0.135, 0.10], [0, 0.14, 0.10], 0.12, 24)),
        ]
        return out


@dataclass
class GmRoomSpeaker:
    """牆角的白色方形小喇叭（吸頂角落那種），貼牆、底面朝下（照片 #750、#2400）。y0：底離地。原點在背面（貼牆）。"""

    width: float = 0.24
    height: float = 0.16
    depth: float = 0.16
    y0: float = 2.30

    def parts(self) -> list[Part]:
        w, h, d, y0 = self.width, self.height, self.depth, self.y0
        return [
            ("gmRoomSpk_white", box([0, y0 + h / 2, d / 2], [w, h, d])),
            ("gmRoomSpk_grille", box([0, y0 + h / 2, d + 0.002], [w - 0.03, h - 0.03, 0.004])),
        ]


@dataclass
class GmRoomDisc:
    """牆上的白色圓形壁掛感應器／喇叭：白色圓盤＋灰色內圈（照片 #1500、#528、#2400）。y0：圓心離地。原點在背面（貼牆）。"""

    width: float = 0.20  # 直徑
    depth: float = 0.05
    y0: float = 2.45

    def parts(self) -> list[Part]:
        r, d, y0 = self.width / 2, self.depth, self.y0
        return [
            ("gmRoomSpk_white", cylinder([0, y0, 0], [0, y0, d], r, 28)),
            ("gmRoomSpk_grille", cylinder([0, y0, d], [0, y0, d + 0.004], r * 0.62, 24)),
            ("gmRoomSpk_white", cylinder([0, y0, d], [0, y0, d + 0.012], r * 0.3, 20)),
        ]


for _c in (GmRoomPanelLight, GmRoomFan, GmRoomBeam, GmRoomAC, GmRoomSpeaker, GmRoomDisc):
    _c.no_fit = True
del _c


@dataclass
class GmRoomDoorFace:
    """關著的門正面（不開洞，貼在牆線上）：深灰門框、木紋門板、圓窗（淺卡其霧面玻璃）、黑色水平把手（照片 #1500、#2400、#2180）。
    原點在背面（貼牆）。width：門框外寬；height：門框外高。"""

    width: float = 1.08
    height: float = 2.15
    depth: float = 0.02
    frame: float = 0.06
    win_r: float = 0.16
    win_h: float = 1.55  # 圓窗中心離地

    def parts(self) -> list[Part]:
        w, h, d, f = self.width, self.height, self.depth, self.frame
        out: list[Part] = [
            ("gmRoomDoor_frame", box([-(w - f) / 2, h / 2, d / 2], [f, h, d])),
            ("gmRoomDoor_frame", box([(w - f) / 2, h / 2, d / 2], [f, h, d])),
            ("gmRoomDoor_frame", box([0, h - f / 2, d / 2], [w, f, d])),
            ("gmRoomDoor_leaf", box([0, (h - f) / 2, d / 2 - 0.003], [w - 2 * f, h - f, d - 0.006])),
            ("gmRoomDoor_glass", cylinder([0, self.win_h, d - 0.006], [0, self.win_h, d - 0.004], self.win_r, 32)),
            ("gmRoomDoor_handle", box([-(w / 2 - f - 0.12), 0.98, d + 0.03], [0.13, 0.02, 0.02])),
            ("gmRoomDoor_handle", cylinder([-(w / 2 - f - 0.07), 0.98, d - 0.006], [-(w / 2 - f - 0.07), 0.98, d + 0.03], 0.025, 16)),
        ]
        return out


GmRoomDoorFace.no_fit = True
