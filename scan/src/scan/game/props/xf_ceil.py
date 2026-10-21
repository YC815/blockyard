"""協坊天花板：湖水藍明架天花板（樓板直接漆藍）＋白色降板（中間挖六個圓角方洞），洞裡吊冷氣、循環扇、LED 平板燈；降板上有筒燈、軌道燈、喇叭、監視器、PTZ 攝影機。
實測（主掃描深度＋天花板那段的單幀深度）：降板底 2.23 m、藍色樓板 2.98 m（降板到樓板 0.75 m，每張仰拍幀的深度都量到 0.74–0.78）。
降板上方是空的：從洞裡看得到吊桿、後面的藍色牆，所以降板做成 8 cm 厚的白板＋洞邊一排淺藍吊桿＋外圈牆面上段漆藍。
原點都在物件正下方地面、單位公尺、高度都是離地；整片的東西（XfCeilSlab、XfCeilSoffit）用 outline／holes 帶本地座標（rot 0：本地 x＝u、z＝v）。"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import trimesh
from shapely.geometry import Polygon, box as sbox
from shapely.ops import unary_union

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def _slab(poly, y0: float, y1: float) -> list[trimesh.Trimesh]:
    """shapely 多邊形（本地 x、z）→ 從 y0 到 y1 的水平板。"""
    out = []
    for g in getattr(poly, "geoms", [poly]):
        if g.is_empty or g.area < 1e-4:
            continue
        m = trimesh.creation.extrude_polygon(g, y1 - y0)  # 頂點 (x, z, e)
        m.vertices = m.vertices[:, [0, 2, 1]] + [0, y0, 0]  # → (x, e, z)：對調兩軸是鏡射，要翻面
        m.invert()
        out.append(m)
    return out


def _disk(r: float, t: float, center, sections: int = 24) -> trimesh.Trimesh:
    """水平圓盤（法向 y），center 是圓盤中心。"""
    m = trimesh.creation.cylinder(radius=r, height=t, sections=sections)
    m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    m.apply_translation(center)
    return m


def _ring(r_in: float, r_out: float, t: float, y: float, sections: int = 32) -> trimesh.Trimesh:
    m = trimesh.creation.annulus(r_in, r_out, t, sections=sections)
    m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    m.apply_translation([0, y, 0])
    return m


def round_rect(x0: float, x1: float, z0: float, z1: float, r=(0.3, 0.3, 0.3, 0.3), seg: int = 8) -> Polygon:
    """圓角長方形（本地 x、z）。r：四角半徑，順序 (x0,z0)、(x1,z0)、(x1,z1)、(x0,z1)（俯視：西北、東北、東南、西南）。"""
    pts = []
    corners = [((x0, z0), (1, 1), np.pi), ((x1, z0), (-1, 1), 1.5 * np.pi), ((x1, z1), (-1, -1), 0.0), ((x0, z1), (1, -1), 0.5 * np.pi)]
    for (cx, cz), (sx, sz), a0, rr in [(*c, rk) for c, rk in zip(corners, r)]:
        if rr <= 0:
            pts.append((cx, cz))
            continue
        ox, oz = cx + sx * rr, cz + sz * rr
        for a in np.linspace(a0, a0 + np.pi / 2, seg):
            pts.append((ox + rr * np.cos(a), oz + rr * np.sin(a)))
    return Polygon(pts).buffer(0)


@dataclass
class XfCeilSlab:
    """藍色天花板：樓板底漆的湖水藍／薄荷綠（照片 #15000、#16200、#18800），做成一片 1 cm 薄板貼在天花板下 1 cm。
    outline：範圍（本地 x、z 的多邊形）；height：板頂離地。"""

    outline: list = field(default_factory=lambda: [[-1, -1], [1, -1], [1, 1], [-1, 1]])
    height: float = 2.98
    t: float = 0.01

    def parts(self) -> list[Part]:
        return [("xfCeil_slab", m) for m in _slab(Polygon(self.outline).buffer(0), self.height - self.t, self.height)]


@dataclass
class XfCeilSoffit:
    """白色降板：整間外圈＋中間十字帶的白色平頂（照片 #16500、#16900、#14600），挖六個圓角方洞露出藍色樓板（照片 #15000、#19500 圓弧角）。
    板厚 t（洞邊看到的白色收邊），板上方是空的：洞邊每隔 post_gap 一支淺藍方管吊桿往上到樓板（照片 #16200、#16300），
    外圈牆面在降板以上漆藍（照片 #18800 左、#14600 上）。
    outline：外框（本地 x、z）；holes：[[x0, x1, z0, z1, r西北, r東北, r東南, r西南], …]；y0：降板底離地；height：樓板離地。"""

    outline: list = field(default_factory=lambda: [[-1, -1], [1, -1], [1, 1], [-1, 1]])
    holes: list = field(default_factory=list)
    y0: float = 2.23
    height: float = 2.98
    t: float = 0.08
    post_gap: float = 0.9

    def parts(self) -> list[Part]:
        top = self.y0 + self.t
        area = Polygon(self.outline).buffer(0)
        hs = [round_rect(*h[:4], r=tuple(h[4:8]) if len(h) >= 8 else (0.3,) * 4) for h in self.holes]
        board = area.difference(unary_union(hs))
        out: list[Part] = [("xfCeil_soffit", m) for m in _slab(board, self.y0, top)]
        # 洞邊吊桿：離洞邊 6 cm，沿邊每 post_gap 一支（角落圓弧上不放）
        for h in self.holes:
            x0, x1, z0, z1 = h[:4]
            rr = max(h[4:8]) if len(h) >= 8 else 0.3
            for xa, xb, z, along_x in ((x0, x1, z0 - 0.06, True), (x0, x1, z1 + 0.06, True), (z0, z1, x0 - 0.06, False), (z0, z1, x1 + 0.06, False)):
                n = max(int((xb - xa - 2 * rr) / self.post_gap), 1)
                for s in np.linspace(xa + rr, xb - rr, n + 1):
                    p = (s, z) if along_x else (z, s)
                    out.append(("xfCeil_post", box([p[0], (top + self.height) / 2, p[1]], [0.035, self.height - top, 0.035])))
                # 吊桿頂端一條橫向淺藍管（照片 #16200、#18800）
                a = np.array([xa + rr, self.height - 0.12, z]) if along_x else np.array([z, self.height - 0.12, xa + rr])
                b = np.array([xb - rr, self.height - 0.12, z]) if along_x else np.array([z, self.height - 0.12, xb - rr])
                out.append(("xfCeil_post", cylinder(a, b, 0.012, 6)))
        # 外圈牆面降板以上漆藍：沿外框內縮 1 cm 的一圈薄牆
        ring = area.buffer(-0.01).exterior
        cs = np.array(ring.coords)
        for p, q in zip(cs[:-1], cs[1:]):
            L = np.linalg.norm(q - p)
            if L < 0.05:
                continue
            c = (p + q) / 2
            yaw = -np.arctan2(q[1] - p[1], q[0] - p[0])
            out.append(("xfCeil_slab", box([c[0], (top + self.height) / 2, c[1]], [L, self.height - top, 0.01], yaw)))
        return out


@dataclass
class XfCeilLed:
    """方形 LED 平板燈（照片 #18100、#16200、#14000）：60×60 cm 嵌在藍色明架上，白色窄邊框＋整面發光；深度量發光面 0.56–0.58 m 見方。
    y0：燈面離地；height：樓板離地（燈座頂）。"""

    width: float = 0.62
    y0: float = 2.94
    height: float = 2.98

    def parts(self) -> list[Part]:
        w, y = self.width, self.y0
        out: list[Part] = [("xfCeil_white", box([0, (y + self.height) / 2 + 0.002, 0], [w, self.height - y - 0.004, w]))]
        for s in (-1, 1):  # 白色邊框（比發光面低 3 mm）
            out.append(("xfCeil_white", box([s * (w / 2 - 0.012), y - 0.0015, 0], [0.024, 0.003, w])))
            out.append(("xfCeil_white", box([0, y - 0.0015, s * (w / 2 - 0.012)], [w, 0.003, 0.024])))
        out.append(("lamp_glow", box([0, y - 0.001, 0], [w - 0.05, 0.002, w - 0.05])))
        return out


@dataclass
class XfCeilCassette:
    """嵌入式四面出風冷氣（cassette，照片 #14000、#18750、#19800）：灰色鍍鋅機身吊在樓板下，底部白色 95 cm 方面板，
    中間方形回風格柵（細橫條），四邊各一條長出風口＋白色導風葉片，四角圓弧飾板；四支吊桿到樓板。
    y0：面板底離地（實測 2.59–2.60）；height：樓板離地。"""

    width: float = 0.95
    body: float = 0.84
    y0: float = 2.60
    height: float = 2.98

    def parts(self) -> list[Part]:
        w, b, y = self.width, self.body, self.y0
        body_top = min(y + 0.30, self.height - 0.04)
        out: list[Part] = [
            ("xfCeil_acBody", box([0, (y + 0.05 + body_top) / 2, 0], [b, body_top - y - 0.05, b])),  # 機身
            ("xfCeil_white", box([0, y + 0.03, 0], [w, 0.04, w])),  # 面板
            ("xfCeil_white", box([0, y + 0.006, 0], [w - 0.12, 0.012, w - 0.12])),  # 面板下凸的內框
            ("xfCeil_acGrille", box([0, y - 0.001, 0], [0.50, 0.004, 0.50])),  # 回風格柵
        ]
        for k in np.linspace(-0.22, 0.22, 12):  # 格柵橫條
            out.append(("xfCeil_white", box([0, y - 0.004, k], [0.50, 0.004, 0.008])))
        for s in (-1, 1):  # 四邊出風口（深色長槽）＋導風葉片
            out.append(("xfCeil_acDark", box([s * 0.335, y - 0.001, 0], [0.07, 0.004, 0.56])))
            out.append(("xfCeil_acDark", box([0, y - 0.001, s * 0.335], [0.56, 0.004, 0.07])))
            out.append(("xfCeil_white", box([s * 0.335, y - 0.012, 0], [0.05, 0.008, 0.54], 0.0)))
            out.append(("xfCeil_white", box([0, y - 0.012, s * 0.335], [0.54, 0.008, 0.05])))
        for sx in (-1, 1):  # 四角弧形飾板（凸起的圓角塊）
            for sz in (-1, 1):
                out.append(("xfCeil_white", _disk(0.07, 0.012, [sx * 0.33, y - 0.004, sz * 0.33], 16)))
        if self.height - body_top > 0.01:  # 吊桿
            for sx in (-1, 1):
                for sz in (-1, 1):
                    p = np.array([sx * (b / 2 + 0.03), 0, sz * (b / 2 - 0.08)])
                    out.append(("xfCeil_rod", cylinder(p + [0, body_top - 0.05, 0], p + [0, self.height, 0], 0.005, 5)))
        return out


@dataclass
class XfCeilFan:
    """吸頂循環扇（方形格柵扇，照片 #18000、#19800、#1650）：60 cm 白色方框，框上四個弧形鏤空（扇葉型），中間圓形白色風罩（同心圈＋輻條）、中心圓蓋；
    方框後面一個淺盒子吊在樓板下。y0：扇面離地（實測約 2.80）；height：樓板離地。"""

    width: float = 0.60
    y0: float = 2.80
    height: float = 2.98

    def parts(self) -> list[Part]:
        w, y = self.width, self.y0
        top = min(y + 0.16, self.height)
        out: list[Part] = [("xfCeil_fanBox", box([0, (y + 0.03 + top) / 2, 0], [w - 0.06, top - y - 0.03, w - 0.06]))]
        for s in (-1, 1):  # 外框
            out.append(("xfCeil_white", box([s * (w / 2 - 0.03), y + 0.015, 0], [0.06, 0.03, w])))
            out.append(("xfCeil_white", box([0, y + 0.015, s * (w / 2 - 0.03)], [w, 0.03, 0.06])))
        R = w * 0.33
        out.append(("xfCeil_fanDark", _disk(R, 0.004, [0, y + 0.02, 0], 32)))  # 風罩後面
        for rr in (R, R * 0.72, R * 0.45):  # 同心圈
            out.append(("xfCeil_white", _ring(rr - 0.008, rr, 0.01, y + 0.012, 36)))
        for a in np.linspace(0, np.pi, 6, endpoint=False):  # 輻條
            d = np.array([np.cos(a), 0, np.sin(a)]) * R
            out.append(("xfCeil_white", cylinder(-d + [0, y + 0.012, 0], d + [0, y + 0.012, 0], 0.003, 4)))
        out.append(("xfCeil_white", _disk(w * 0.07, 0.02, [0, y + 0.006, 0], 16)))  # 中心圓蓋
        # 方框四角：白色實心板＋扇葉形鏤空（深色）
        for sx in (-1, 1):
            for sz in (-1, 1):
                tri = Polygon([(0, 0), (-sx * 0.15, 0), (0, -sz * 0.15)])
                m = _slab(tri, 0, 0.02)[0]
                m.apply_translation([sx * (w / 2 - 0.06), y, sz * (w / 2 - 0.06)])
                out.append(("xfCeil_white", m))
                hole = Polygon([(0, 0), (-sx * 0.09, 0), (0, -sz * 0.09)]).buffer(0.008)
                mh = _slab(hole, 0, 0.004)[0]
                mh.apply_translation([sx * (w / 2 - 0.085), y - 0.001, sz * (w / 2 - 0.085)])
                out.append(("xfCeil_fanDark", mh))
        for a in np.linspace(np.pi / 4, 2 * np.pi + np.pi / 4, 4, endpoint=False):  # 四邊中間的弧形鏤空
            d = np.array([np.cos(a - np.pi / 4), 0, np.sin(a - np.pi / 4)])
            out.append(("xfCeil_fanDark", box(d * (w / 2 - 0.09) + [0, y - 0.001, 0], [0.16, 0.004, 0.035], -np.arctan2(d[2], d[0]) + np.pi / 2)))
        if self.height - top > 0.01:
            for sx in (-1, 1):
                for sz in (-1, 1):
                    p = np.array([sx * (w / 2 - 0.06), 0, sz * (w / 2 - 0.06)])
                    out.append(("xfCeil_rod", cylinder(p + [0, top, 0], p + [0, self.height, 0], 0.004, 5)))
        return out


@dataclass
class XfCeilHeatEx:
    """全熱交換器（照片 #14000、#14200、#14400）：白色長方盒吊在樓板下，盒側有標籤與接線盒，一端接白色伸縮風管，風管往本地 −x 越過降板接到牆。
    y0：盒底離地；height：樓板離地；length：風管水平長度。"""

    y0: float = 2.58
    height: float = 2.98
    length: float = 1.1

    def parts(self) -> list[Part]:
        y = self.y0
        h = 0.30
        out: list[Part] = [
            ("xfCeil_white", box([0, y + h / 2, 0], [0.62, h, 0.40])),
            ("xfCeil_white", box([0.18, y + h / 2, 0.205], [0.16, 0.12, 0.01])),  # 接線盒蓋
            ("xfCeil_label", box([-0.08, y + h * 0.6, 0.202], [0.12, 0.08, 0.004])),  # 黃色警告標籤
            ("xfCeil_white", cylinder([-0.31, y + 0.15, 0], [-0.40, y + 0.15, 0], 0.11, 16)),  # 接管口
        ]
        # 伸縮風管：從接管口往 −x，略往下再越過降板（照片 #14200 風管貼著圓弧降板上緣）
        pts = [[-0.40, y + 0.15, 0], [-0.75, y + 0.05, 0.05], [-0.40 - self.length, y - 0.02, 0.1]]
        for a, b in zip(pts, pts[1:]):
            out.append(("xfCeil_duct", cylinder(a, b, 0.10, 16)))
            for t in np.linspace(0.1, 0.9, 5):  # 伸縮管的環紋
                c = np.array(a) + (np.array(b) - np.array(a)) * t
                out.append(("xfCeil_white", cylinder(c - (np.array(b) - np.array(a)) * 0.01, c + (np.array(b) - np.array(a)) * 0.01, 0.106, 16)))
        for sx in (-1, 1):  # 吊桿
            for sz in (-1, 1):
                p = np.array([sx * 0.33, 0, sz * 0.15])
                out.append(("xfCeil_rod", cylinder(p + [0, y + h, 0], p + [0, self.height, 0], 0.005, 5)))
        return out


@dataclass
class XfCeilDownlight:
    """筒燈（照片 #16500、#17700、#14100）：降板上的圓形崁燈，白色外環＋發光圓面。y0：降板底離地。"""

    y0: float = 2.23
    width: float = 0.16

    def parts(self) -> list[Part]:
        r = self.width / 2
        return [("xfCeil_white", _ring(r * 0.72, r, 0.012, self.y0 - 0.006, 24)),
                ("lamp_glow", _disk(r * 0.74, 0.004, [0, self.y0 - 0.003, 0], 20))]


@dataclass
class XfCeilSpeaker:
    """吸頂喇叭（照片 #2350、#17700、#18800）：降板上的白色圓形網罩，外圈一圈薄框。y0：降板底離地。"""

    y0: float = 2.23
    width: float = 0.26

    def parts(self) -> list[Part]:
        r = self.width / 2
        return [("xfCeil_white", _ring(r * 0.86, r, 0.012, self.y0 - 0.006, 32)),
                ("xfCeil_grille", _disk(r * 0.87, 0.008, [0, self.y0 - 0.004, 0], 32)),
                ("xfCeil_white", _disk(0.012, 0.012, [0, self.y0 - 0.01, 0], 10))]


@dataclass
class XfCeilDome:
    """吸頂半球監視器（照片 #3950、#4000、#18200）：白色圓座＋白色半球殼，黑色鏡頭朝下斜看。y0：降板底離地。"""

    y0: float = 2.23

    def parts(self) -> list[Part]:
        y = self.y0
        shell = trimesh.creation.icosphere(2, radius=0.055)
        shell.vertices[:, 1] = np.minimum(shell.vertices[:, 1], 0.0)
        shell.apply_translation([0, y - 0.02, 0])
        lens = trimesh.creation.icosphere(2, radius=0.03).apply_translation([0, y - 0.055, 0.02])
        return [("xfCeil_white", _disk(0.065, 0.02, [0, y - 0.01, 0], 24)), ("xfCeil_white", shell), ("xfCeil_lens", lens)]


@dataclass
class XfCeilTrack:
    """軌道燈（照片 #2850、#2350、#1650）：黑色軌道貼在降板底、沿本地 x 長 length，黑色筒形投射燈（短桿＋可轉燈頭、白色發光面），
    燈頭位置 heads（本地 x）。y0：降板底離地。"""

    length: float = 7.6
    y0: float = 2.23
    heads: list = field(default_factory=list)

    def parts(self) -> list[Part]:
        y = self.y0
        out: list[Part] = [("xfCeil_track", box([0, y - 0.018, 0], [self.length, 0.035, 0.035]))]
        for x in self.heads:
            out += [("xfCeil_track", box([x, y - 0.045, 0], [0.04, 0.025, 0.05])),  # 轉接頭
                    ("xfCeil_track", cylinder([x, y - 0.055, 0.0], [x, y - 0.10, 0.02], 0.008, 6)),  # 短桿
                    ("xfCeil_track", cylinder([x, y - 0.10, 0.03], [x, y - 0.24, 0.06], 0.035, 14)),  # 燈頭（略朝牆外的 +z 傾）
                    ("lamp_glow", cylinder([x, y - 0.238, 0.059], [x, y - 0.243, 0.06], 0.028, 14))]
        return out


@dataclass
class XfCeilPTZ:
    """吊在圓柱前的 PTZ 攝影機（照片 #11850、#15600、#19200）：降板下一片深灰鋼板＋伸縮吊管，白色 U 形機身，中間黑色圓鏡頭朝 +z。
    y0：機身底離地；height：降板底離地。"""

    y0: float = 1.85
    height: float = 2.23

    def parts(self) -> list[Part]:
        y, top = self.y0, self.height
        out: list[Part] = [
            ("xfCeil_mount", box([0, top - 0.008, 0], [0.24, 0.016, 0.16])),  # 吊頂鋼板
            ("xfCeil_mount", cylinder([0, top - 0.016, 0], [0, y + 0.22, 0], 0.022, 10)),  # 吊管
            ("xfCeil_white", box([0, y + 0.20, 0], [0.24, 0.04, 0.17])),  # 頂蓋（倒裝底座）
        ]
        for s in (-1, 1):  # U 形支架兩臂
            out.append(("xfCeil_white", box([s * 0.08, y + 0.11, 0], [0.04, 0.16, 0.12])))
        out.append(("xfCeil_white", cylinder([-0.06, y + 0.07, 0], [0.06, y + 0.07, 0], 0.075, 20)))  # 鏡頭球座
        out.append(("xfCeil_lens", cylinder([0, y + 0.07, 0.04], [0, y + 0.07, 0.085], 0.05, 20)))
        return out


# 天花板上的東西：不讓擬合移動或刪掉
for _c in (XfCeilSlab, XfCeilSoffit, XfCeilLed, XfCeilCassette, XfCeilFan, XfCeilHeatEx, XfCeilDownlight, XfCeilSpeaker, XfCeilDome, XfCeilTrack, XfCeilPTZ):
    _c.no_fit = True
del _c
