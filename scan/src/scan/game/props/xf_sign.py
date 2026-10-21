"""協坊正門門板上的東西：門牌（藍色小牌白字＋深灰立體大字＋英文小字）與圓窗（深灰窗框、玻璃、紅色剪紙）。
原點在門板外側面（關門時朝走廊那面）的水平中點、地面高；正面朝 +z，門板厚度往 −z。圓窗是穿透門板的，兩面都畫。
門板本身由 room.py 的 doors 產生（打開 90°），這件照它算出的位置擺在門板面上；材質前綴 xfSign_。"""

from __future__ import annotations

from dataclasses import dataclass

import trimesh
from shapely import affinity
from shapely.geometry import Point
from shapely.ops import unary_union

from scan.game.mesh import box, cylinder
from scan.game.props.stage_doors import text_mesh

Part = tuple[str, trimesh.Trimesh]


def _txt(out: list, mat: str, *a, **k) -> None:
    m = text_mesh(*a, **k)
    if m is not None:
        out.append((mat, m))


def _papercut(w: float, h: float):
    """剪紙：橢圓，外圈一道鏤空細環，裡面菱形格鏤空（照片 #1000、#21100 的紅色窗花，花紋是示意）。回傳 shapely 多邊形（中心在原點）。"""
    oval = lambda s: affinity.scale(Point(0, 0).buffer(1.0, 32), w / 2 * s, h / 2 * s)
    g = oval(1.0).difference(oval(0.86).difference(oval(0.78)))
    holes = []
    step = w * 0.11
    for i in range(-4, 5):
        for j in range(-3, 4):
            if (i + j) % 2:
                continue
            c = Point(i * step, j * step * 0.85)
            if oval(0.66).contains(c):
                holes.append(affinity.scale(c.buffer(step * 0.36, 4), 1.0, 1.0))
    return g.difference(unary_union(holes)) if holes else g


def _extrude(poly, z0: float, depth: float, y: float) -> list[trimesh.Trimesh]:
    out = []
    for g in getattr(poly, "geoms", [poly]):
        if g.area < 1e-7:
            continue
        m = trimesh.creation.extrude_polygon(g, depth)
        m.apply_translation([0, y, z0])
        out.append(m)
    return out


@dataclass
class XfSignDoor:
    """協作坊門牌＋圓窗：門板上方藍色小牌（白色標誌＋白字「協作坊」）、深灰立體大字「協作坊」、英文小字「Classroom」；
    中間圓窗（深灰細框、灰玻璃、紅色橢圓剪紙，兩面都看得到）（照片 #21100、#8916、#8880、#1000；大字照使用者要求改成協作坊，原本是「學習教室」）。
    高度照 propview 疊圖對齊照片量（真實門板高約 2.2 m）；側門同款門用 plaque=False、paper=False（只有大字、英文和素面圓窗，照片 #1260）。"""

    thick: float = 0.04  # 門板厚（room.py 的門板 0.04）
    plaque_w: float = 0.15
    plaque_h: float = 0.11
    plaque_y: float = 2.08  # 小牌中心高
    plaque: bool = True
    plaque_text: str = "協作坊"
    zh_text: str = "協作坊"
    zh_size: float = 0.07
    zh_w: float = 0.22  # 大字整行寬（字距拉開排滿）
    zh_y: float = 1.99
    en_text: str = "Classroom"
    en_size: float = 0.034
    en_w: float = 0.16
    en_y: float = 1.895
    win_r: float = 0.188  # 玻璃半徑（外框直徑約 0.40）
    win_rim: float = 0.012  # 窗框寬
    win_y: float = 1.55  # 圓窗中心高
    paper: bool = True
    paper_w: float = 0.27
    paper_h: float = 0.18
    leaf: bool = False  # 只給 propview 對照用：把門板（＋門把）也畫出來
    leaf_h: float = 2.2

    def parts(self) -> list[Part]:
        out: list[Part] = []
        t, y, r = self.thick, self.win_y, self.win_r
        # 圓窗：兩面各一圈窗框＋玻璃片＋剪紙（門板是實心方塊，窗畫成貼在兩面）
        for zf, s in ((0.0, 1.0), (-t, -1.0)):
            out.append(("xfSign_rim", cylinder([0, y, zf], [0, y, zf + s * 0.004], r + self.win_rim, 40)))
            out.append(("xfSign_glass", cylinder([0, y, zf + s * 0.004], [0, y, zf + s * 0.005], r, 40)))
            if self.paper:
                z0 = zf + s * 0.005 if s > 0 else zf - 0.0058
                for m in _extrude(_papercut(self.paper_w, self.paper_h), z0, 0.0008, y):
                    out.append(("xfSign_red", m))
        # 門牌（只在外側面）：藍色小牌（白色月牙標誌＋白字）
        if self.plaque:
            pw, ph, py = self.plaque_w, self.plaque_h, self.plaque_y
            lx = -pw * 0.3
            out.append(("xfSign_navy", box([0, py, 0.002], [pw, ph, 0.004])))
            out.append(("xfSign_white", cylinder([lx, py, 0.004], [lx, py, 0.005], ph * 0.15, 20)))
            out.append(("xfSign_navy", cylinder([lx + ph * 0.05, py + ph * 0.03, 0.0045], [lx + ph * 0.05, py + ph * 0.03, 0.0055], ph * 0.11, 20)))
            _txt(out, "xfSign_white", self.plaque_text, ph * 0.26, pw * 0.12, py, 0.004, width=pw * 0.5, spread=True)
        _txt(out, "xfSign_text", self.zh_text, self.zh_size, 0, self.zh_y, 0.0, width=self.zh_w, spread=True)
        _txt(out, "xfSign_text", self.en_text, self.en_size, 0, self.en_y, 0.0, width=self.en_w)
        if self.leaf:
            out.append(("xfSign_leaf", box([0, self.leaf_h / 2 + 0.005, -t / 2], [0.78, self.leaf_h, t])))
            out.append(("black_metal", box([-0.33, 1.0, 0.02], [0.03, 0.03, 0.04])))
        return out
