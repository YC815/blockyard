"""跨域大房間天花板上吊掛的東西：吊掛 LED 燈管、吊頂捲線器、天花板循環扇、深灰色大梁、西牆上方的電纜架（白色保溫冷媒管＋灰色電管）、牆頂白色電管。
天花板實測（錄影深度點雲）：中央與南半邊約 3.03 m（深灰色）、西北區約 2.92 m、玻璃小房間約 2.88 m，沿牆一圈白色降板約 2.38 m。
原點在物件正下方地面、單位公尺；高度都是離地。y0、height 這兩個欄位清單的 item 可以覆寫（各區天花板高度不同）。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh
from shapely.geometry import Polygon

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def _ring(r_in: float, r_out: float, t: float, y: float, sections: int = 32) -> trimesh.Trimesh:
    """水平圓環（法向朝 y）：中心在 (0, y, 0)。"""
    m = trimesh.creation.annulus(r_in, r_out, t, sections=sections)
    m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    m.apply_translation([0, y, 0])
    return m


def _disk(r: float, t: float, center, axis: str = "y", sections: int = 32) -> trimesh.Trimesh:
    """圓盤：axis 是圓盤法向（x、y 或 z）。"""
    m = trimesh.creation.cylinder(radius=r, height=t, sections=sections)  # 預設沿 z
    if axis == "y":
        m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    elif axis == "x":
        m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
    m.apply_translation(center)
    return m


@dataclass
class KuaCeilLightRow:
    """一排吊掛 LED 燈管（照片 #1836、#320、#2930、#4892）：好幾支 T8 燈座頭尾相接排成一直線，
    每支是白色鋁燈座（上）＋發光燈管（下）＋兩端端蓋，離兩端 15 cm 各一條細鋼索吊到天花板，第一支的端頭有一段勾狀電源線。
    沿本地 x 排，length 是整排長度；y0：燈管中心離地；height：天花板離地（吊線頂）。"""

    length: float = 4.83
    units: int = 4
    y0: float = 2.75
    height: float = 3.03
    gap: float = 0.006

    def parts(self) -> list[Part]:
        n, y, top = self.units, self.y0, self.height
        ul = (self.length - (n - 1) * self.gap) / n
        out: list[Part] = []
        for k in range(n):
            x0 = -self.length / 2 + k * (ul + self.gap)
            xc = x0 + ul / 2
            out.append(("kuaCeil_lightbody", box([xc, y + 0.024, 0], [ul - 0.01, 0.022, 0.034])))  # 燈座
            out.append(("lamp_glow", cylinder([x0 + 0.012, y, 0], [x0 + ul - 0.012, y, 0], 0.0135, 10)))  # 燈管
            for xe in (x0 + 0.005, x0 + ul - 0.005):  # 端蓋
                out.append(("kuaCeil_lightbody", box([xe, y + 0.01, 0], [0.01, 0.048, 0.036])))
            for xw in (x0 + 0.15, x0 + ul - 0.15):  # 吊索
                out.append(("kuaCeil_wire", cylinder([xw, y + 0.035, 0], [xw, top, 0], 0.0018, 4)))
        # 電源線：從第一支端頭往外繞一個勾再往上接天花板（照片 #2930、#2880 燈尾的勾）
        xe = -self.length / 2
        pts = [[xe + 0.01, y + 0.02, 0], [xe - 0.05, y + 0.03, 0], [xe - 0.07, y + 0.09, 0], [xe - 0.03, y + 0.14, 0], [xe + 0.02, y + 0.12, 0]]
        for a, b in zip(pts, pts[1:]):
            out.append(("kuaCeil_cable", cylinder(a, b, 0.004, 5)))
        out.append(("kuaCeil_cable", cylinder(pts[-1], [xe + 0.06, top, 0], 0.003, 4)))
        return out


@dataclass
class KuaCeilReel:
    """吊頂延長線捲線器（照片 #320、#1520、#1836、#1992）：藍色圓鼓（輪軸沿本地 z，正面朝 +z 有白色標誌）吊在天花板的支架下，
    旁邊一顆白色圓形接線盒；電線從鼓底的導線臂垂下來，線尾是黑色插座頭。y0：插座頭底部離地；height：天花板離地。"""

    y0: float = 2.13
    height: float = 3.03
    drum_r: float = 0.15
    drum_w: float = 0.11

    def parts(self) -> list[Part]:
        top, r, w = self.height, self.drum_r, self.drum_w
        cy = top - 0.04 - r  # 鼓中心
        out: list[Part] = [
            ("kuaCeil_reel", _disk(r, w, [0, cy, 0], "z", 28)),  # 藍色鼓
            ("kuaCeil_reelDark", _disk(r * 0.55, w + 0.012, [0, cy, 0], "z", 20)),  # 兩面中間深色輪轂
            ("kuaCeil_white", _disk(r * 0.18, w + 0.02, [0, cy, 0], "z", 12)),  # 正面白色標誌
            ("kuaCeil_bracket", box([0, top - 0.012, 0], [0.12, 0.024, w + 0.04])),  # 天花板支架
            ("kuaCeil_bracket", box([0, top - 0.035, w / 2 + 0.015], [0.04, 0.05, 0.012])),
            ("kuaCeil_bracket", box([0, top - 0.035, -w / 2 - 0.015], [0.04, 0.05, 0.012])),
            ("kuaCeil_reelDark", box([r * 0.55, cy - r * 0.75, 0], [0.05, 0.09, 0.05])),  # 導線臂
            ("kuaCeil_white", _disk(0.06, 0.035, [0.24, top - 0.018, 0], "y", 16)),  # 白色接線盒
            ("kuaCeil_cable", cylinder([0.2, top - 0.03, 0], [0.06, cy + r * 0.6, 0], 0.004, 5)),
        ]
        plug_top = self.y0 + 0.09
        out.append(("kuaCeil_cable", cylinder([r * 0.6, cy - r * 0.8, 0], [r * 0.6, plug_top, 0], 0.005, 6)))  # 垂下的電線
        out.append(("kuaCeil_plug", box([r * 0.6, self.y0 + 0.045, 0], [0.055, 0.09, 0.055])))  # 插座頭
        return out


@dataclass
class KuaCeilFan:
    """天花板循環扇（輕鋼架型，照片 #320、#1520、#2880、#4892）：60 cm 白色方殼，底面圓形風罩（外圈＋平行直條格柵＋中間圓蓋），
    四角三角形出風口，四支短吊桿到天花板。y0：扇底離地；height：天花板離地。"""

    width: float = 0.60
    y0: float = 2.80
    height: float = 3.03
    body: float = 0.17
    bars: float = 2.356  # 格柵直條的方向（弧度，從本地 x 起算）

    def parts(self) -> list[Part]:
        w, y, b = self.width, self.y0, self.body
        out: list[Part] = [("kuaCeil_fan", box([0, y + 0.02 + (b - 0.02) / 2, 0], [w, b - 0.02, w]))]  # 方殼
        for sx in (-1, 1):  # 底面方框四邊
            out.append(("kuaCeil_fan", box([sx * (w / 2 - 0.02), y + 0.015, 0], [0.04, 0.03, w])))
            out.append(("kuaCeil_fan", box([0, y + 0.015, sx * (w / 2 - 0.02)], [w, 0.03, 0.04])))
        R = w * 0.40
        out.append(("kuaCeil_fanDark", _disk(R, 0.004, [0, y + 0.018, 0], "y", 32)))  # 風罩後面（暗）
        out.append(("kuaCeil_grille", _ring(R - 0.012, R + 0.004, 0.012, y + 0.012, 36)))  # 風罩外圈
        d = np.array([np.cos(self.bars), 0, np.sin(self.bars)])  # 平行格柵（照片 #1520：直條，斜放）
        n = np.array([-d[2], 0, d[0]])
        for t in np.linspace(-R + 0.02, R - 0.02, 13):
            half = np.sqrt(max(R * R - t * t, 0)) - 0.005
            c = np.array([0, y + 0.012, 0]) + n * t
            out.append(("kuaCeil_grille", cylinder(c - d * half, c + d * half, 0.004, 4)))
        out.append(("kuaCeil_fan", _disk(w * 0.075, 0.02, [0, y + 0.008, 0], "y", 16)))  # 中間圓蓋
        for sx in (-1, 1):  # 四角三角形出風口（暗色）
            for sz in (-1, 1):
                tri = trimesh.creation.extrude_polygon(Polygon([(0, 0), (-sx * 0.09, 0), (0, -sz * 0.09)]), 0.004)
                tri.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
                tri.apply_translation([sx * (w / 2 - 0.045), y + 0.018, sz * (w / 2 - 0.045)])
                out.append(("kuaCeil_fanDark", tri))
        top_body = y + b
        if self.height - top_body > 0.01:
            for sx in (-1, 1):
                for sz in (-1, 1):
                    p = np.array([sx * (w / 2 - 0.05), 0, sz * (w / 2 - 0.05)])
                    out.append(("kuaCeil_wire", cylinder(p + [0, top_body, 0], p + [0, self.height, 0], 0.004, 5)))
        return out


@dataclass
class KuaCeilBeam:
    """天花板下的深灰色大梁（照片 #1992、#1460、#320）：沿本地 x 長 length、寬 depth，從 y0（梁底）到 height（天花板）。"""

    length: float = 6.45
    depth: float = 0.40
    y0: float = 2.66
    height: float = 3.03

    def parts(self) -> list[Part]:
        h = self.height - self.y0
        return [("kuaCeil_beam", box([0, self.y0 + h / 2, 0], [self.length, h, self.depth]))]


@dataclass
class KuaCeilTray:
    """西牆上方的電纜架（照片 #5316、#4892、#1836）：灰色梯式線架（兩條側軌＋每 30 cm 一根橫檔），上面放白色保溫冷媒管（粗的一束＋細的一條），
    架子下方吊兩條灰色電管；每 1.2 m 一對螺桿吊到天花板。沿本地 x 長 length、寬 width；y0：線架底離地；height：天花板離地。"""

    length: float = 9.3
    width: float = 0.30
    y0: float = 2.30
    height: float = 2.95

    def parts(self) -> list[Part]:
        L, w, y = self.length, self.width, self.y0
        out: list[Part] = []
        for sz in (-1, 1):
            out.append(("kuaCeil_tray", box([0, y + 0.03, sz * (w / 2 - 0.008)], [L, 0.06, 0.016])))
        for x in np.arange(-L / 2 + 0.1, L / 2, 0.3):
            out.append(("kuaCeil_tray", box([x, y + 0.008, 0], [0.025, 0.016, w])))
        for zz, r in ((-0.05, 0.065), (0.08, 0.035)):  # 白色保溫管（粗的一束包膠帶，照片 #5316）
            out.append(("kuaCeil_insul", cylinder([-L / 2, y + 0.016 + r, zz], [L / 2, y + 0.016 + r, zz], r, 12)))
        for x in np.arange(-L / 2 + 0.6, L / 2, 1.5):  # 保溫管上的白色束帶
            out.append(("kuaCeil_insul", cylinder([x - 0.03, y + 0.081, -0.05], [x + 0.03, y + 0.081, -0.05], 0.072, 12)))
        for x in np.arange(-L / 2 + 0.3, L / 2, 1.2):  # 吊桿＋電管吊夾
            for sz in (-1, 1):
                out.append(("kuaCeil_rod", cylinder([x, y - 0.17, sz * (w / 2 + 0.01)], [x, self.height, sz * (w / 2 + 0.01)], 0.005, 5)))
            out.append(("kuaCeil_rod", box([x, y - 0.17, 0], [0.025, 0.012, w + 0.04])))
        for zz in (-0.07, 0.05):  # 下方兩條灰色電管（照片 #5316、#4892）
            out.append(("kuaCeil_conduit", cylinder([-L / 2, y - 0.13, zz], [L / 2, y - 0.13, zz], 0.028, 10)))
        return out


@dataclass
class KuaCeilConduit:
    """沿牆頂走的電管（照片 #276、#1046、#1102）：沿本地 x 一根（或並排兩根）圓管，每 1 m 一個管夾。y0：管中心離地；mat：材質名。"""

    length: float = 3.0
    y0: float = 2.33
    radius: float = 0.012
    pipes: int = 2
    mat: str = "kuaCeil_pvc"

    def parts(self) -> list[Part]:
        L, r, y = self.length, self.radius, self.y0
        out: list[Part] = []
        for k in range(self.pipes):
            z = (k - (self.pipes - 1) / 2) * (2 * r + 0.012)
            out.append((self.mat, cylinder([-L / 2, y, z], [L / 2, y, z], r, 8)))
        for x in np.arange(-L / 2 + 0.2, L / 2, 1.0):
            out.append((self.mat, box([x, y, 0], [0.02, 2 * r + 0.012, self.pipes * (2 * r + 0.012) + 0.01])))
        return out


@dataclass
class KuaCeilJBox:
    """牆頂電管上的白色接線盒（照片 #276、#970、#1460）：方盒背貼牆（本地 z = 0）、正面朝 +z，蓋子一圈稍微凸出；
    length > 0 時盒底往下接兩條並排的白色電管（長 length）。y0：盒中心離地。"""

    y0: float = 2.40
    width: float = 0.12
    length: float = 0.0

    def parts(self) -> list[Part]:
        w, y = self.width, self.y0
        out: list[Part] = [("kuaCeil_pvc", box([0, y, 0.03], [w, w, 0.06])),
                           ("kuaCeil_white", box([0, y, 0.062], [w + 0.01, w + 0.01, 0.008]))]  # 蓋子
        for x in (-0.018, 0.018):
            if self.length > 0:
                out.append(("kuaCeil_pvc", cylinder([x, y - w / 2, 0.025], [x, y - w / 2 - self.length, 0.025], 0.012, 8)))
            out.append(("kuaCeil_pvc", cylinder([x, y - w / 2 + 0.005, 0.025], [x, y - w / 2 - 0.025, 0.025], 0.016, 8)))  # 接頭
        return out


@dataclass
class KuaCeilDome:
    """牆角的監視器球機（照片 #276、#1082、#1102）：白色方形壁掛座背貼牆、正面朝 +z，前面一顆白色半球殼，黑色鏡頭朝前下方。y0：球心離地。"""

    y0: float = 2.33

    def parts(self) -> list[Part]:
        y = self.y0
        shell = trimesh.creation.icosphere(2, radius=0.065)
        shell.vertices[:, 1] = np.maximum(shell.vertices[:, 1], -0.02)  # 下緣切平
        shell.apply_translation([0, y, 0.11])
        lens = trimesh.creation.icosphere(2, radius=0.03).apply_translation([0, y - 0.01, 0.165])
        return [("kuaCeil_white", box([0, y + 0.03, 0.04], [0.09, 0.11, 0.08])), ("kuaCeil_white", shell),
                ("kuaCeil_white", _disk(0.072, 0.02, [0, y + 0.045, 0.11], "y", 20)), ("kuaCeil_lens", lens)]


@dataclass
class KuaCeilAC:
    """分離式冷氣室內機（照片 #2484，南牆高處）：白色長方殼背貼牆、正面朝 +z，正面上半一片面板、下緣深色出風口與導風板。
    width：寬；height：高；depth：厚；y0：底部離地。"""

    width: float = 0.95
    height: float = 0.30
    depth: float = 0.22
    y0: float = 2.58

    def parts(self) -> list[Part]:
        w, h, d, y = self.width, self.height, self.depth, self.y0
        return [
            ("kuaCeil_white", box([0, y + h / 2 + 0.02, d / 2], [w, h - 0.04, d])),  # 主殼
            ("kuaCeil_white", box([0, y + 0.03, d / 2 - 0.02], [w - 0.02, 0.06, d - 0.04])),  # 下緣往內收
            ("kuaCeil_acPanel", box([0, y + h * 0.62, d + 0.004], [w - 0.03, h * 0.62, 0.008])),  # 正面面板
            ("kuaCeil_acDark", box([0, y + 0.035, d - 0.03], [w - 0.12, 0.04, 0.03])),  # 出風口
            ("kuaCeil_white", box([0, y + 0.03, d - 0.005], [w - 0.12, 0.012, 0.05])),  # 導風板
            ("kuaCeil_acDark", box([w * 0.35, y + h * 0.45, d + 0.009], [0.04, 0.012, 0.004])),  # 顯示窗
        ]


# 天花板上的東西：不讓擬合移動或刪掉
for _c in (KuaCeilLightRow, KuaCeilReel, KuaCeilFan, KuaCeilBeam, KuaCeilTray, KuaCeilConduit, KuaCeilJBox, KuaCeilDome, KuaCeilAC):
    _c.no_fit = True
del _c
