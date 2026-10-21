"""茶水間靠牆與天花板的東西：北牆淺木紋拱形開放櫃、方格層架，東牆整排黑框窗（捲簾、白柱、窗下白牆）、窗邊木層板、排風軟管，
西翼米白電箱、牆頂米色線槽，西牆黑色百葉門，天花板的冷氣、裝飾排風扇、排風口、平板燈、嵌燈、弧形降板邊的間接燈帶。
高度一律是「離真實地板」：這段掃描的地板比 floor_y 高 3–13 cm（北邊廚房側 0.12、南邊 0.06、東南 0.0–0.03），量到的高度都先扣掉當地地板。
原點在物件正下方地面、正面朝 +z、單位公尺；整條的東西（TeaRoomCove）用 path 帶本地座標（rot 0：本地 x＝u−item.u、z＝v−item.v）。"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import trimesh
from shapely.geometry import Point, Polygon, box as sbox

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def _front_extrude(poly, z0: float, z1: float) -> list[trimesh.Trimesh]:
    """shapely 多邊形（本地 x、y＝高度）沿 z 從 z0 擠到 z1（正面的造型板：拱形框、圓角）。"""
    out = []
    for g in getattr(poly, "geoms", [poly]):
        if g.is_empty or g.area < 1e-5:
            continue
        m = trimesh.creation.extrude_polygon(g, z1 - z0)
        m.apply_translation([0, 0, z0])
        out.append(m)
    return out


def _top_extrude(poly, y0: float, y1: float) -> list[trimesh.Trimesh]:
    """shapely 多邊形（本地 x、z）→ y0 到 y1 的水平板（圓角層板）。"""
    out = []
    for g in getattr(poly, "geoms", [poly]):
        if g.is_empty or g.area < 1e-5:
            continue
        m = trimesh.creation.extrude_polygon(g, y1 - y0)
        m.vertices = m.vertices[:, [0, 2, 1]] + [0, y0, 0]
        m.invert()
        out.append(m)
    return out


def _disk(r: float, t: float, center, sections: int = 24) -> trimesh.Trimesh:
    """水平圓盤（法向 y），center 是圓盤中心。"""
    m = trimesh.creation.cylinder(radius=r, height=t, sections=sections)
    m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    m.apply_translation(center)
    return m


def _arch_hole(x0: float, x1: float, y_floor: float, spring: float, seg: int = 24) -> Polygon:
    """拱形開口（本地 x、y）：x0–x1 寬，下緣 y_floor，起拱線 spring，上面半圓。"""
    r = (x1 - x0) / 2
    xc = (x0 + x1) / 2
    pts = [(x0, y_floor), (x1, y_floor)] + [(xc + r * np.cos(a), spring + r * np.sin(a)) for a in np.linspace(0, np.pi, seg)]
    return Polygon(pts)


@dataclass
class TeaRoomArchShelf:
    """拱形開放櫃：淺木紋，一排拱形開口（照片 #2880、#2940、#3060、#3300），每個拱上半是白色拱形壁龕（放相片板、花束），
    下半兩欄小方格（每格約 22 cm 高）；拱與拱之間 25 cm 寬的實木柱，正面一路到天花板。北牆 u 7.0–10.95。
    length：總長；arches：拱數；opening：拱寬；pillar：柱寬；left_w：左端實板寬（右端補滿）；height：櫃頂（＝北側降板底）。"""

    length: float = 3.95
    depth: float = 0.37
    height: float = 2.20
    arches: int = 3
    opening: float = 1.03
    pillar: float = 0.25
    left_w: float = 0.33
    niche: float = 1.375  # 壁龕底板（上緣）離地
    boards: tuple = (0.115, 0.33, 0.565, 0.785)  # 下半格的層板上緣
    t: float = 0.025
    kick: float = 0.09

    def parts(self) -> list[Part]:
        L, d, H, t = self.length, self.depth, self.height, self.t
        x0 = -L / 2
        zb, zf = -d / 2, d / 2
        out: list[Part] = [("teaRoom_wood", box([0, H / 2, zb + 0.01], [L, H, 0.02]))]  # 背板
        spring = self.niche + 0.04 + 0.12  # 起拱線（照片：壁龕直段很短，幾乎直接起拱）
        face = sbox(x0, 0, x0 + L, H)  # 正面整片，挖掉拱形與下半格的開口
        holes = []
        for k in range(self.arches):
            a0 = x0 + self.left_w + k * (self.opening + self.pillar)
            a1 = a0 + self.opening
            holes.append(_arch_hole(a0, a1, self.niche, spring))
            holes.append(sbox(a0, self.kick, a1, self.niche))
            # 壁龕白色背板（拱形）
            for m in _front_extrude(_arch_hole(a0, a1, self.niche, spring), zb + 0.02, zb + 0.03):
                out.append(("teaRoom_niche", m))
            # 壁龕底板
            out.append(("teaRoom_wood", box([(a0 + a1) / 2, self.niche - 0.02, 0], [a1 - a0, 0.04, d - 0.02])))
            # 下半：中隔板＋層板
            out.append(("teaRoom_wood", box([(a0 + a1) / 2, (self.kick + self.niche) / 2, 0], [t, self.niche - self.kick, d - 0.02])))
            for y in self.boards:
                out.append(("teaRoom_wood", box([(a0 + a1) / 2, y - t / 2, 0], [a1 - a0, t, d - 0.02])))
        frame = face
        for h in holes:
            frame = frame.difference(h)
        # 拱的內緣（拱腹）要看得到木頭的厚度：正面板擠滿整個深度
        for m in _front_extrude(frame, zb + 0.02, zf):
            out.append(("teaRoom_wood", m))
        return out


@dataclass
class TeaRoomGridShelf:
    """方格開放層架：淺木紋，4 欄 × 5 層（照片 #2844、#2880、#3360、#1440），上兩層高（約 34–38 cm），下三層矮（約 22 cm），
    最下面一段踢腳；左端是 17 cm 寬的實板（貼著拱形櫃），層架頂上的木紋背板一路到降板底（北側低降板 1.96 m）。北牆 u 10.95–13.33。"""

    length: float = 2.38
    depth: float = 0.37
    height: float = 1.96  # 背板頂（降板底）
    top: float = 1.505  # 層架頂板上緣
    columns: int = 4
    left_w: float = 0.17
    boards: tuple = (0.115, 0.345, 0.565, 0.785, 1.165)
    t: float = 0.025
    kick: float = 0.09

    def parts(self) -> list[Part]:
        L, d, t = self.length, self.depth, self.t
        x0 = -L / 2
        zb = -d / 2
        out: list[Part] = [("teaRoom_wood", box([0, self.height / 2, zb + 0.01], [L, self.height, 0.02]))]  # 背板（含上方牆面木紋板）
        out.append(("teaRoom_wood", box([x0 + self.left_w / 2, self.top / 2, 0.01], [self.left_w, self.top, d - 0.02])))  # 左端實板
        inner0, inner1 = x0 + self.left_w, x0 + L
        cw = (inner1 - inner0) / self.columns
        for k in range(1, self.columns + 1):  # 欄隔板（含右端）
            x = inner0 + k * cw - (t / 2 if k == self.columns else 0)
            out.append(("teaRoom_wood", box([x, self.top / 2, 0.01], [t, self.top, d - 0.02])))
        for y in (*self.boards, self.top):
            out.append(("teaRoom_wood", box([(inner0 + inner1) / 2, y - t / 2, 0.01], [inner1 - inner0, t, d - 0.02])))
        out.append(("teaRoom_wood", box([(inner0 + inner1) / 2, self.kick / 2, d / 2 - 0.03], [inner1 - inner0, self.kick, 0.02])))  # 踢腳
        return out


@dataclass
class TeaRoomElecBox:
    """米白色配電箱（照片 #480、#500、#660）：淺灰米白鐵箱、外圈深一點的門框線，上方中間一個黑色小螢幕（電表），下面一張白標籤、
    門左側一個紅色指示燈；掛在西翼南牆，下緣在飲水機上方。"""

    width: float = 0.72
    height: float = 0.95
    depth: float = 0.25
    y0: float = 1.37

    def parts(self) -> list[Part]:
        w, h, d, y0 = self.width, self.height, self.depth, self.y0
        zf = d / 2
        yc = y0 + h / 2
        out: list[Part] = [("teaRoom_ebox", box([0, yc, 0], [w, h, d]))]
        for sx in (-1, 1):  # 門框線
            out.append(("teaRoom_eboxLine", box([sx * (w / 2 - 0.035), yc, zf + 0.002], [0.012, h - 0.06, 0.004])))
        for sy in (-1, 1):
            out.append(("teaRoom_eboxLine", box([0, yc + sy * (h / 2 - 0.035), zf + 0.002], [w - 0.06, 0.012, 0.004])))
        out.append(("teaRoom_screen", box([-0.03, y0 + h * 0.66, zf + 0.008], [0.12, 0.11, 0.016])))  # 電表螢幕
        out.append(("teaRoom_white", box([-0.03, y0 + h * 0.52, zf + 0.003], [0.08, 0.025, 0.006])))  # 標籤
        out.append(("teaRoom_white", box([0, y0 + h - 0.08, zf + 0.003], [0.18, 0.04, 0.006])))  # 上方警告貼紙
        out.append(("teaRoom_red", box([w / 2 - 0.09, y0 + h * 0.62, zf + 0.006], [0.025, 0.025, 0.012])))  # 紅燈
        out.append(("teaRoom_eboxLine", box([w / 2 - 0.09, y0 + h * 0.45, zf + 0.01], [0.03, 0.09, 0.02])))  # 門把
        return out


@dataclass
class TeaRoomRaceway:
    """牆頂米色線槽（照片 #480、#840、#1200、#2520）：米白方管沿牆頂走，正面每隔一段一組雙孔插座面板、偶爾一顆紅點。
    沿本地 x 排，length 長；depth：離牆深度；y0：底離地。"""

    length: float = 2.0
    depth: float = 0.12
    height: float = 0.12
    y0: float = 2.30
    outlet_gap: float = 0.55

    def parts(self) -> list[Part]:
        L, d, h, y0 = self.length, self.depth, self.height, self.y0
        out: list[Part] = [("teaRoom_raceway", box([0, y0 + h / 2, 0], [L, h, d]))]
        n = max(1, int(L / self.outlet_gap))
        for k in range(n):
            x = -L / 2 + (k + 0.5) * L / n
            out.append(("teaRoom_white", box([x, y0 + h / 2, d / 2 + 0.002], [0.07, 0.07, 0.004])))
            for sx in (-0.012, 0.012):
                out.append(("teaRoom_slot", box([x + sx, y0 + h / 2, d / 2 + 0.005], [0.005, 0.022, 0.003])))
            if k % 2 == 1:
                out.append(("teaRoom_red", box([x + 0.18, y0 + h / 2, d / 2 + 0.004], [0.015, 0.015, 0.006])))
        return out


@dataclass
class TeaRoomWindowWall:
    """東牆整排黑框窗（照片 #2316、#1524、#1692、#2364、#3540）：由北到南 A、B 兩扇捲簾放下一截（灰白捲簾布蓋住上面約 30 cm）、
    中間一支細白柱、B/C 之間黑色直框、C 捲簾收起（只剩捲軸盒，看得到上方氣窗）、一支寬白柱、D 最寬（上方氣窗、下方捲簾盒收起，排風管從氣窗出來）。
    窗外是夜景（深藍）。窗台以下是白牆（照片 #1560、#1740），窗頂到天花板一條白色窗楣。
    本地 x 沿牆（rot 90：x＝+v），原點在牆面（z＝0），往房間是 +z。"""

    sill: float = 0.91
    head: float = 2.23
    ceiling: float = 2.33
    transom: float = 1.93
    # (x0, x1, 種類)：glass＝窗、post＝白柱、bar＝黑直框
    spans: list = field(default_factory=lambda: [
        [-2.45, -1.15, "glass"], [-1.15, -1.03, "post"], [-1.03, -0.22, "glass"], [-0.22, -0.14, "bar"],
        [-0.14, 0.60, "glass"], [0.60, 0.85, "post"], [0.85, 2.45, "glass"]])
    mullions: list = field(default_factory=lambda: [-1.80, 0.10, 1.53, 2.20])
    # (x0, x1, 捲簾布下緣)；下緣＝None 只有捲軸盒
    blinds: list = field(default_factory=lambda: [[-2.45, -1.15, 1.91], [-1.03, -0.22, 1.91], [-0.14, 0.60, None]])
    low_blind: list = field(default_factory=lambda: [1.53, 2.45])  # D 南半：氣窗下方的捲簾盒（收起）
    frame: float = 0.05

    def parts(self) -> list[Part]:
        s, hd, tr, fw = self.sill, self.head, self.transom, self.frame
        X0, X1 = self.spans[0][0], self.spans[-1][1]
        out: list[Part] = []
        out.append(("teaRoom_underWin", box([(X0 + X1) / 2, s / 2, 0.01], [X1 - X0, s, 0.02])))  # 窗下白牆
        out.append(("teaRoom_white", box([(X0 + X1) / 2, s + 0.01, 0.04], [X1 - X0, 0.02, 0.08])))  # 窗台
        out.append(("teaRoom_white", box([(X0 + X1) / 2, (hd + self.ceiling) / 2, 0.02], [X1 - X0, self.ceiling - hd, 0.04])))  # 窗楣
        for x0, x1, kind in self.spans:
            xc, w = (x0 + x1) / 2, x1 - x0
            if kind == "post":
                out.append(("teaRoom_white", box([xc, (s + hd) / 2, 0.04], [w, hd - s, 0.08])))
            elif kind == "bar":
                out.append(("teaRoom_frame", box([xc, (s + hd) / 2, 0.03], [w, hd - s, 0.06])))
            else:
                out.append(("teaRoom_glass", box([xc, (s + hd) / 2, 0.005], [w, hd - s, 0.01])))
                out.append(("teaRoom_frame", box([xc, s + fw / 2, 0.03], [w, fw, 0.06])))  # 下框
                out.append(("teaRoom_frame", box([xc, hd - fw / 2, 0.03], [w, fw, 0.06])))  # 上框
                out.append(("teaRoom_frame", box([xc, tr, 0.03], [w, 0.04, 0.05])))  # 氣窗橫框
                for xe in (x0 + fw / 2, x1 - fw / 2):
                    out.append(("teaRoom_frame", box([xe, (s + hd) / 2, 0.03], [fw, hd - s, 0.06])))
        for xm in self.mullions:
            out.append(("teaRoom_frame", box([xm, (s + hd) / 2, 0.03], [0.04, hd - s, 0.05])))
        for x0, x1, low in self.blinds:
            xc, w = (x0 + x1) / 2, x1 - x0 - 0.02
            out.append(("teaRoom_white", box([xc, hd - 0.05, 0.10], [w, 0.09, 0.09])))  # 捲軸盒
            if low is not None:
                out.append(("teaRoom_blind", box([xc, (low + hd - 0.09) / 2, 0.10], [w - 0.02, hd - 0.09 - low, 0.01])))
                out.append(("teaRoom_blindBar", box([xc, low + 0.01, 0.10], [w - 0.02, 0.02, 0.02])))
        x0, x1 = self.low_blind
        out.append(("teaRoom_white", box([(x0 + x1) / 2, tr - 0.06, 0.09], [x1 - x0 - 0.04, 0.08, 0.08])))
        out.append(("teaRoom_chain", box([x1 - 0.06, (s + tr) / 2, 0.11], [0.008, tr - s - 0.12, 0.008])))  # 拉珠鏈
        return out


@dataclass
class TeaRoomWallShelf:
    """窗邊木層板（照片 #1560、#1620、#1740）：淺木紋檯面板，北端（本地 −x）前角圓弧，後緣一條擋板，下面兩支深灰 L 型鐵托架。"""

    length: float = 1.45
    depth: float = 0.40
    height: float = 1.03  # 檯面上緣
    t: float = 0.035
    r: float = 0.25

    def parts(self) -> list[Part]:
        L, d, H, t = self.length, self.depth, self.height, self.t
        # 本地 x、z 的檯面外形：左前角（−x、+z）圓弧
        poly = Polygon([(-L / 2, -d / 2), (L / 2, -d / 2), (L / 2, d / 2), (-L / 2 + self.r, d / 2)]
                       + [(-L / 2 + self.r + self.r * np.cos(a), d / 2 - self.r + self.r * np.sin(a)) for a in np.linspace(np.pi / 2, np.pi, 10)]
                       + [(-L / 2, -d / 2)])
        out: list[Part] = [("teaRoom_shelfTop", m) for m in _top_extrude(poly.buffer(0), H - t, H)]
        out.append(("teaRoom_shelfTop", box([0, H + 0.04, -d / 2 + 0.01], [L, 0.08, 0.02])))  # 後擋板
        for x in (-L / 2 + 0.33, L / 2 - 0.33):
            out.append(("teaRoom_bracket", box([x, H - t - 0.012, -d / 2 + d * 0.35], [0.025, 0.025, d * 0.7])))
            out.append(("teaRoom_bracket", box([x, H - t - 0.13, -d / 2 + 0.012], [0.025, 0.24, 0.025])))
            out.append(("teaRoom_bracket", cylinder([x, H - t - 0.22, -d / 2 + 0.02], [x, H - t - 0.02, -d / 2 + d * 0.55], 0.008, 6)))
        return out


@dataclass
class TeaRoomFlexDuct:
    """白色伸縮排風軟管（照片 #2400、#1800、#1680）：從東南角那扇窗的氣窗水平伸出，90 度彎上去接進天花板。
    rot 90：本地 −z 是牆（窗），+z 往房間；y0：水平段中心離地；height：天花板。"""

    r: float = 0.085
    y0: float = 2.10
    height: float = 2.33
    run: float = 0.16
    bend: float = 0.17

    def parts(self) -> list[Part]:
        r, y0, top = self.r, self.y0, self.height
        pts = [np.array([0, y0, 0.0]), np.array([0, y0, self.run])]
        for a in np.linspace(0, np.pi / 2, 9)[1:]:
            pts.append(np.array([0, y0 + self.bend * (1 - np.cos(a)), self.run + self.bend * np.sin(a)]))
        pts.append(np.array([0, top + 0.02, self.run + self.bend]))
        out: list[Part] = []
        for a, b in zip(pts, pts[1:]):
            out.append(("teaRoom_duct", cylinder(a, b, r, 16)))
            # 波紋：每段中間一圈稍大的環
            for f in (0.33, 0.66):
                c = a + (b - a) * f
                dirv = (b - a) / max(np.linalg.norm(b - a), 1e-6)
                out.append(("teaRoom_duct", cylinder(c - dirv * 0.006, c + dirv * 0.006, r * 1.06, 16)))
        out.append(("teaRoom_white", box([0, y0, 0.01], [2.2 * r, 2.2 * r, 0.02])))  # 窗上的接口板
        return out


@dataclass
class TeaRoomAcCassette:
    """四面出風嵌入式冷氣（照片 #4860、#4900、#4920）：白色方形面板（四邊出風口、中間深灰進風格柵），面板上方露出深灰機體與冷媒管，吊在藍色天花板下。
    y0：面板底離地；height：天花板離地。"""

    panel: float = 0.95
    y0: float = 2.61
    height: float = 2.98

    def parts(self) -> list[Part]:
        p, y, top = self.panel, self.y0, self.height
        out: list[Part] = [("teaRoom_acPanel", box([0, y + 0.025, 0], [p, 0.05, p]))]
        g = p * 0.55
        out.append(("teaRoom_acGrille", box([0, y - 0.002, 0], [g, 0.006, g])))
        for k in np.linspace(-g / 2 + 0.03, g / 2 - 0.03, 9):  # 格柵橫條
            out.append(("teaRoom_acPanel", box([k, y - 0.006, 0], [0.008, 0.006, g])))
        slot = 0.06
        for s in (-1, 1):  # 四邊出風口
            out.append(("teaRoom_acGrille", box([s * (g / 2 + 0.09), y - 0.002, 0], [slot, 0.006, g])))
            out.append(("teaRoom_acGrille", box([0, y - 0.002, s * (g / 2 + 0.09)], [g, 0.006, slot])))
        body = p * 0.88
        out.append(("teaRoom_acBody", box([0, (y + 0.05 + top) / 2, 0], [body, top - y - 0.05, body])))
        out.append(("teaRoom_white", cylinder([p * 0.3, y + 0.12, -body / 2], [p * 0.3, y + 0.12, -body / 2 - 0.25], 0.025, 8)))  # 冷媒管
        return out


@dataclass
class TeaRoomCeilFan:
    """裝飾型天花板排風扇（照片 #2316、#5040、#2340）：白色方框，四角與四邊挖花瓣形鏤空，中間一圈圓形格柵＋中心圓蓋。
    y0：底面離地；height：天花板離地（凸出天花板的部分是白色方盒）。"""

    width: float = 0.62
    y0: float = 2.31
    height: float = 2.33

    def parts(self) -> list[Part]:
        w, y, top = self.width, self.y0, self.height
        out: list[Part] = [("teaRoom_fan", box([0, (y + max(top, y + 0.02)) / 2, 0], [w, max(top - y, 0.02), w]))]
        R = w * 0.28
        out.append(("teaRoom_fanDark", _disk(R, 0.004, [0, y - 0.002, 0], 28)))
        for k in np.linspace(-R + 0.02, R - 0.02, 9):  # 圓形格柵直條
            half = np.sqrt(max(R * R - k * k, 0))
            out.append(("teaRoom_fan", box([k, y - 0.005, 0], [0.006, 0.004, 2 * half])))
        out.append(("teaRoom_fan", _disk(R * 0.22, 0.012, [0, y - 0.008, 0], 16)))
        for sx in (-1, 1):  # 鏤空花瓣（深色）
            for sz in (-1, 1):
                out.append(("teaRoom_fanDark", box([sx * w * 0.36, y - 0.002, sz * w * 0.36], [w * 0.13, 0.004, w * 0.13])))
            out.append(("teaRoom_fanDark", box([sx * w * 0.38, y - 0.002, 0], [w * 0.08, 0.004, w * 0.28])))
            out.append(("teaRoom_fanDark", box([0, y - 0.002, sx * w * 0.38], [w * 0.28, 0.004, w * 0.08])))
        return out


@dataclass
class TeaRoomGrille:
    """方形排風口（照片 #2364、#2316 右上）：白色外框，中間一排平行百葉。"""

    width: float = 0.58
    y0: float = 2.31

    def parts(self) -> list[Part]:
        w, y = self.width, self.y0
        out: list[Part] = [("teaRoom_fan", box([0, y + 0.01, 0], [w, 0.02, w])), ("teaRoom_fanDark", box([0, y - 0.002, 0], [w - 0.08, 0.004, w - 0.08]))]
        for k in np.linspace(-(w - 0.1) / 2, (w - 0.1) / 2, 12):
            out.append(("teaRoom_fan", box([0, y - 0.006, k], [w - 0.08, 0.006, 0.012])))
        return out


@dataclass
class TeaRoomPanelLight:
    """LED 平板燈（照片 #2460、#2520、#5100）：白色細框＋整片發光。y0：燈面離地。"""

    width: float = 0.60
    y0: float = 2.95

    def parts(self) -> list[Part]:
        w, y = self.width, self.y0
        return [("teaRoom_fan", box([0, y + 0.015, 0], [w, 0.03, w])), ("lamp_glow", box([0, y - 0.001, 0], [w - 0.05, 0.004, w - 0.05]))]


@dataclass
class TeaRoomDownlight:
    """嵌燈（照片 #2280、#2400、#2880、#3300）：白色細圈＋發光圓面，貼在天花板／降板底。y0：天花板離地。"""

    y0: float = 2.33
    r: float = 0.06

    def parts(self) -> list[Part]:
        return [("teaRoom_fan", _disk(self.r + 0.015, 0.008, [0, self.y0 - 0.004, 0], 20)), ("lamp_glow", _disk(self.r, 0.004, [0, self.y0 - 0.009, 0], 20))]


@dataclass
class TeaRoomCove:
    """降板邊的間接燈帶（照片 #2280、#4920、#5040、#2520）：白色降板邊緣往上的凹槽裡藏 LED，看起來是沿著降板邊一條發光的帶子。
    path：降板邊緣的折線（本地 x、z，rot 0 時＝房間座標減 item 的 u、v）；side：燈帶在折線哪一側（+1 左手、−1 右手，沿 path 前進方向看，往挑高那側）；
    y0：降板底離地；glow：發光帶高度。"""

    path: list = field(default_factory=lambda: [[0, 0], [1, 0]])
    side: int = 1
    y0: float = 2.33
    glow: float = 0.12
    offset: float = 0.03

    def parts(self) -> list[Part]:
        P = np.asarray(self.path, float)
        out: list[Part] = []
        for a, b in zip(P, P[1:]):
            d = b - a
            n = np.linalg.norm(d)
            if n < 1e-3:
                continue
            t = d / n
            nrm = np.array([-t[1], t[0]]) * self.side  # 本地 (x, z) 平面的左手法向
            c = (a + b) / 2 + nrm * self.offset
            yaw = -np.arctan2(t[1], t[0])  # box 本地 x 沿線段
            out.append(("lamp_glow", box([c[0], self.y0 + 0.02 + self.glow / 2, c[1]], [n + 0.01, self.glow, 0.015], yaw)))
        return out


@dataclass
class TeaRoomLouverDoor:
    """黑色百葉門（照片 #1140、#1200、#1020、#5220）：深炭灰外框，整片水平百葉，左側一個小把手；在西牆（掃除用具區後面）。"""

    width: float = 0.65
    height: float = 1.72
    t: float = 0.04

    def parts(self) -> list[Part]:
        w, h, t = self.width, self.height, self.t
        f = 0.06
        out: list[Part] = []
        for sx in (-1, 1):
            out.append(("teaRoom_louver", box([sx * (w / 2 - f / 2), h / 2, 0], [f, h, t])))
        out.append(("teaRoom_louver", box([0, h - f / 2, 0], [w, f, t])))
        out.append(("teaRoom_louver", box([0, 0.08, 0], [w, 0.16, t])))
        out.append(("teaRoom_louverDark", box([0, h / 2, -0.01], [w - 2 * f, h, 0.01])))  # 百葉後面（暗）
        n = int((h - 0.16 - f) / 0.045)
        for k in range(n):
            y = 0.16 + (k + 0.5) * (h - 0.16 - f) / n
            sl = box([0, 0, 0], [w - 2 * f, 0.035, 0.008])
            sl.apply_transform(trimesh.transformations.rotation_matrix(-0.6, [1, 0, 0]))
            sl.apply_translation([0, y, 0.005])
            out.append(("teaRoom_louver", sl))
        out.append(("teaRoom_steel", box([-w / 2 + 0.1, h * 0.5, t / 2 + 0.01], [0.02, 0.1, 0.02])))
        return out


@dataclass
class TeaRoomHydrant:
    """消防栓箱（照片 #1020、#1080、#600）：米白鐵箱嵌在西南角牆凹裡，正面上段紅字「消防栓 Hydrant」、右上角紅色警鈴（圓）與紅色指示燈（半球）、
    下段一個深色長條把手孔；前面常年擋著清潔推車。"""

    width: float = 1.05
    height: float = 1.70
    depth: float = 0.28

    def parts(self) -> list[Part]:
        w, h, d = self.width, self.height, self.depth
        zf = d / 2
        out: list[Part] = [("teaRoom_hydrant", box([0, h / 2, 0], [w, h, d]))]
        out.append(("teaRoom_eboxLine", box([0, h * 0.62, zf + 0.002], [w - 0.04, 0.01, 0.004])))  # 上下門分隔
        for x in np.linspace(-0.30, 0.06, 3):  # 紅字「消防栓」：每個字用一橫一豎兩筆細線示意
            out.append(("teaRoom_red", box([x, h * 0.81, zf + 0.003], [0.10, 0.012, 0.004])))
            out.append(("teaRoom_red", box([x, h * 0.81, zf + 0.003], [0.012, 0.10, 0.004])))
        out.append(("teaRoom_red", box([-0.12, h * 0.73, zf + 0.003], [0.34, 0.012, 0.004])))  # Hydrant
        bell = trimesh.creation.cylinder(radius=0.075, height=0.04, sections=20)
        bell.apply_translation([w / 2 - 0.13, h * 0.86, zf + 0.02])
        out.append(("teaRoom_red", bell))
        lamp = trimesh.creation.icosphere(subdivisions=2, radius=0.055)
        lamp.apply_translation([w / 2 - 0.13, h * 0.70, zf + 0.01])
        out.append(("teaRoom_red", lamp))
        out.append(("teaRoom_slot", box([-w / 2 + 0.12, h * 0.35, zf + 0.004], [0.04, 0.14, 0.006])))
        return out


@dataclass
class TeaRoomPaintBand:
    """挑高區牆面上段漆的灰藍色（照片 #2460、#2520）：降板高度以上整段牆漆成跟天花板同色，做成貼在牆面的一片薄板。
    沿本地 x 排；y0：下緣離地；height：上緣離地。"""

    length: float = 2.5
    y0: float = 2.40
    height: float = 2.98

    def parts(self) -> list[Part]:
        return [("teaRoom_blueWall", box([0, (self.y0 + self.height) / 2, 0.005], [self.length, self.height - self.y0, 0.01]))]


def _lean(parts: list[Part], y0: float, deg: float) -> list[Part]:
    """靠牆斜放：以底邊（y0、z 0）為軸，上緣往後（−z）倒 deg 度。"""
    T = trimesh.transformations.rotation_matrix(-np.radians(deg), [1, 0, 0], [0, y0, 0])
    out = []
    for mat, m in parts:
        m = m.copy()
        m.apply_transform(T)
        out.append((mat, m))
    return out


def _ball(r, center, scale=(1.0, 1.0, 1.0)) -> trimesh.Trimesh:
    m = trimesh.creation.icosphere(subdivisions=2, radius=r)
    m.apply_scale(scale)
    m.apply_translation(center)
    return m


@dataclass
class TeaRoomPhotoBoard:
    """壁龕裡斜靠牆的灰色毛氈相片板（照片 #3060、#2940）：圓角灰板，上面用圖釘釘了十張生活照（白邊＋深色人像），
    排成上 4、中 2、下 4。y0：壁龕底板離地；lean：往後靠的角度。原點在板子底邊中點。"""

    width: float = 0.48
    height: float = 0.36
    t: float = 0.02
    y0: float = 1.375
    lean: float = 10.0
    # 相片（板子比例座標 x −0.5…0.5、y 0…1；寬、高公尺）：照 #3060 的排法
    photos: tuple = ((-0.33, 0.74, 0.08, 0.06), (-0.09, 0.76, 0.05, 0.07), (0.12, 0.75, 0.05, 0.07), (0.33, 0.77, 0.08, 0.055),
                     (0.0, 0.5, 0.07, 0.055), (0.22, 0.52, 0.07, 0.055),
                     (-0.36, 0.26, 0.06, 0.06), (-0.09, 0.24, 0.05, 0.07), (0.13, 0.27, 0.07, 0.05), (0.33, 0.25, 0.05, 0.07))

    def parts(self) -> list[Part]:
        w, h, t, y0 = self.width, self.height, self.t, self.y0
        r = 0.03
        face = sbox(-w / 2 + r, y0 + r, w / 2 - r, y0 + h - r).buffer(r, 8)
        out: list[Part] = [("teaRoom_felt", m) for m in _front_extrude(face, -t / 2, t / 2)]
        pins = ("teaRoom_red", "teaRoom_deco3", "teaRoom_deco4")
        for k, (fx, fy, pw, ph) in enumerate(self.photos):
            x, y = fx * w, y0 + fy * h
            out.append(("teaRoom_photo", box([x, y, t / 2 + 0.002], [pw, ph, 0.004])))  # 白邊相紙
            out.append(("teaRoom_photoDark", box([x, y - ph * 0.05, t / 2 + 0.005], [pw * 0.8, ph * 0.7, 0.003])))  # 人像
            out.append((pins[k % 3], box([x, y + ph / 2 - 0.006, t / 2 + 0.009], [0.012, 0.012, 0.008])))  # 圖釘
        return _lean(out, y0, self.lean)


@dataclass
class TeaRoomGiftBag:
    """白色禮品紙袋（照片 #3060）：正面開一個大透明窗，看得到裡面坐著一隻淺棕色泰迪熊（穿條紋衣），袋口上面一條白色提繩。
    y0：壁龕底板離地。原點在袋底中心。"""

    width: float = 0.30
    height: float = 0.34
    depth: float = 0.13
    y0: float = 1.375
    t: float = 0.006

    def parts(self) -> list[Part]:
        w, h, d, y0, t = self.width, self.height, self.depth, self.y0, self.t
        yc = y0 + h / 2
        out: list[Part] = [("teaRoom_bag", box([0, yc, -d / 2 + t / 2], [w, h, t])),  # 背面
                           ("teaRoom_bag", box([0, y0 + t / 2, 0], [w, t, d]))]  # 袋底
        for s in (-1, 1):
            out.append(("teaRoom_bag", box([s * (w / 2 - t / 2), yc, 0], [t, h, d])))  # 側面
        # 正面：透明窗四周的白框（窗左右各留 3.5 cm、下 3.5 cm、上 6 cm）
        side, bot, top = 0.035, 0.035, 0.06
        zf = d / 2 - t / 2
        out.append(("teaRoom_bag", box([0, y0 + bot / 2, zf], [w, bot, t])))
        out.append(("teaRoom_bag", box([0, y0 + h - top / 2, zf], [w, top, t])))
        for s in (-1, 1):
            out.append(("teaRoom_bag", box([s * (w / 2 - side / 2), yc, zf], [side, h, t])))
        # 提繩：袋口上方一條拱起的白繩（三段細圓柱）
        hy = y0 + h
        for a, b in (([-0.05, hy, 0], [-0.03, hy + 0.06, 0]), ([-0.03, hy + 0.06, 0], [0.03, hy + 0.06, 0]), ([0.03, hy + 0.06, 0], [0.05, hy, 0])):
            out.append(("teaRoom_bag", cylinder(a, b, 0.003, 6)))
        # 泰迪熊：坐姿，身體（條紋上衣）、頭、耳朵、口鼻、手腳
        b0 = y0 + t
        out.append(("teaRoom_bearShirt", _ball(0.06, [0, b0 + 0.085, -0.005], (1.0, 1.1, 0.85))))
        out.append(("teaRoom_bear", _ball(0.055, [0, b0 + 0.19, -0.005], (1.0, 0.95, 0.85))))
        for s in (-1, 1):
            out.append(("teaRoom_bear", _ball(0.02, [s * 0.042, b0 + 0.24, -0.01])))  # 耳朵
            out.append(("teaRoom_bear", _ball(0.022, [s * 0.065, b0 + 0.09, 0.01])))  # 手
            out.append(("teaRoom_bear", _ball(0.025, [s * 0.035, b0 + 0.025, 0.03], (1.0, 0.8, 1.2))))  # 腳
        out.append(("teaRoom_bearSnout", _ball(0.022, [0, b0 + 0.175, 0.04], (1.2, 0.9, 0.8))))
        return out


@dataclass
class TeaRoomKidFrame:
    """小朋友做的彩色裝飾相框（照片 #2940）：外圈一段段彩色泡棉框（黃、粉、綠、藍、橘輪流），角上翹出幾顆星星，
    框裡並排兩張白紙圖畫（左邊藍灰色小動物、右邊黑色小動物）。斜靠在壁龕背板上。y0：壁龕底板離地；原點在相框底邊中點。"""

    width: float = 0.44
    height: float = 0.38
    t: float = 0.02
    border: float = 0.05
    y0: float = 1.375
    lean: float = 8.0

    def parts(self) -> list[Part]:
        w, h, t, b, y0 = self.width, self.height, self.t, self.border, self.y0
        out: list[Part] = [("teaRoom_paper", box([0, y0 + h / 2, 0], [w - 2 * b + 0.01, h - 2 * b + 0.01, t * 0.6]))]  # 框裡的底紙
        cols = [f"teaRoom_deco{k}" for k in range(1, 6)]
        k = 0
        for y in (y0 + h - b / 2, y0 + b / 2):  # 上下邊各 5 段
            step = w / 5
            for i in range(5):
                out.append((cols[k % 5], box([-w / 2 + (i + 0.5) * step, y, 0], [step, b, t])))
                k += 1
        for sx in (-1, 1):  # 左右邊各 3 段（角已經算在上下邊）
            step = (h - 2 * b) / 3
            for i in range(3):
                out.append((cols[k % 5], box([sx * (w / 2 - b / 2), y0 + b + (i + 0.5) * step, 0], [b, step, t])))
                k += 1
        for x, y, s, c in ((-w / 2 + 0.02, y0 + h + 0.01, 0.06, 0), (w / 2 - 0.05, y0 + h + 0.02, 0.05, 2), (-0.04, y0 + h + 0.015, 0.045, 3)):  # 翹出框的星星
            out.append((cols[c], box([x, y, 0.004], [s, s, t * 0.8], np.pi / 4)))
        pw, ph = (w - 2 * b - 0.03) / 2, h - 2 * b - 0.03
        for sx, ink in ((-1, "teaRoom_drawBlue"), (1, "teaRoom_photoDark")):  # 兩張圖畫：白紙＋一團小動物
            cx = sx * (pw / 2 + 0.008)
            out.append(("teaRoom_paper", box([cx, y0 + h / 2, t * 0.3 + 0.002], [pw, ph, 0.004])))
            blob = Point(0, 0).buffer(1.0, 12)
            for m in _front_extrude(blob, t * 0.3 + 0.004, t * 0.3 + 0.008):
                m.apply_scale([pw * 0.26, ph * 0.28, 1.0])
                m.apply_translation([cx, y0 + h / 2 - ph * 0.04, 0])
                out.append((ink, m))
            out.append((ink, _ball(pw * 0.2, [cx, y0 + h / 2 + ph * 0.3, t * 0.3 + 0.004], (1.0, 1.0, 0.15))))  # 頭
        return _lean(out, y0, self.lean)


@dataclass
class TeaRoomBouquet:
    """灰色包裝紙包的白花束（照片 #2940）：立在壁龕底板上，上面一團白、米白的花，銀灰色緞帶從底部拖過壁龕底板、垂到前緣外。
    y0：壁龕底板離地；ribbon_z：花束中心到壁龕底板前緣的距離。原點在花束底部中心。"""

    height: float = 0.30
    r: float = 0.12
    y0: float = 1.375
    ribbon_z: float = 0.21
    ribbon_drop: float = 0.22

    def parts(self) -> list[Part]:
        h, r, y0 = self.height, self.r, self.y0
        wrap = trimesh.creation.cone(radius=r, height=h, sections=16)  # 尖端朝下的包裝紙
        wrap.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))  # 圓錐沿 +z → 尖端朝 −y
        wrap.apply_translation([0, y0 + h, 0])
        out: list[Part] = [("teaRoom_wrap", wrap)]
        rng = np.random.default_rng(7)
        for k in range(9):  # 花：包裝紙口上一圈＋中間幾朵
            a, rr = k * 2.4, (0.065 if k < 6 else 0.02)
            out.append(("teaRoom_flower" if k % 3 else "teaRoom_paper", _ball(0.045 + 0.01 * rng.random(), [rr * np.cos(a), y0 + h + 0.03 + 0.04 * (k >= 6), rr * np.sin(a)])))
        for x in (-0.02, 0.025):  # 緞帶：沿底板拖到前緣，再垂下去
            out.append(("teaRoom_ribbon", box([x, y0 + 0.003, self.ribbon_z / 2], [0.02, 0.004, self.ribbon_z])))
            out.append(("teaRoom_ribbon", box([x, y0 - self.ribbon_drop / 2, self.ribbon_z + 0.004], [0.02, self.ribbon_drop, 0.004])))
        return out


@dataclass
class TeaRoomPlaque:
    """壁龕裡立著的小牌子（照片 #2940：中間壁龕深藍色桌牌、右邊壁龕紅色紅包袋）：一塊有顏色的薄板。mat：材質名；y0：底部離地。"""

    width: float = 0.17
    height: float = 0.06
    depth: float = 0.03
    y0: float = 1.375
    mat: str = "teaRoom_blueSign"

    def parts(self) -> list[Part]:
        return [(self.mat, box([0, self.y0 + self.height / 2, 0], [self.width, self.height, self.depth]))]


for _c in (TeaRoomAcCassette, TeaRoomCeilFan, TeaRoomGrille, TeaRoomPanelLight, TeaRoomDownlight, TeaRoomCove, TeaRoomFlexDuct, TeaRoomRaceway):
    _c.no_fit = True
del _c
