"""協坊：白色環形拼接圓桌（六塊 60° 扇形拼成、中間正六角形洞）。
原點在桌子正下方地面、正面朝 +z、單位公尺。材質名沿用走廊開放教室的 copen_（同款桌子，顏色寫在片段 colors）。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh
from shapely.geometry import Polygon

from scan.game.mesh import cylinder

Part = tuple[str, trimesh.Trimesh]


def _slab(poly: Polygon, y0: float, y1: float) -> trimesh.Trimesh:
    """俯視多邊形（座標 (x, -z)）擠出成 y0–y1 的板。"""
    m = trimesh.creation.extrude_polygon(poly, y1 - y0)
    m.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))  # (x, y, h) → (x, h, -y)
    m.apply_translation([0, y0, 0])
    return m


@dataclass
class XfRingTable:
    """白色拼接環形圓桌（照片 #4704、#12408、#2160、#1296、#7428、#7296）：六塊 60° 的扇形桌拼成一個圓，
    中間正六角形洞（每塊的內緣是洞的一邊），拼縫從洞的每個角往外；拼得不完全齊，桌緣在拼縫處常有 1–2 cm 錯位。
    每塊底下兩支銀白色斜腳（往外斜到地面）、腳底黑色輪子，桌面下一圈灰色封邊。
    照片反投影量桌面半徑約 0.92 m、洞外接圓半徑約 0.35 m；走廊同款 scanbox 量桌高 0.775 m。
    hex0：洞的一個角（＝一條拼縫）的角度（度，從 +x 往 -z 量）。gap_at／gap：某條拼縫被推開的角度與縫寬（公尺）。"""

    radius: float = 0.92
    height: float = 0.775
    hole: float = 0.35
    hex0: float = 0.0
    seam: float = 0.010
    gap_at: float = -1.0  # <0：沒有被推開的縫
    gap: float = 0.0
    top_t: float = 0.028

    def parts(self) -> list[Part]:
        R, h, t = self.radius, self.height, self.top_t
        out: list[Part] = []
        for k in range(6):
            a0 = np.radians(self.hex0 + 60 * k)
            a1 = a0 + np.pi / 3
            arc = [(R * np.cos(a), R * np.sin(a)) for a in np.linspace(a0, a1, 16)]
            poly = Polygon(arc + [(self.hole * np.cos(a1), self.hole * np.sin(a1)), (self.hole * np.cos(a0), self.hole * np.sin(a0))])
            poly = poly.buffer(-self.seam / 2, join_style=2)
            if self.gap_at >= 0:  # 被推開的那條縫：兩邊各讓一半
                for a in (a0, a1):
                    if abs((np.degrees(a) - self.gap_at + 180) % 360 - 180) < 1:
                        n = np.array([-np.sin(a), np.cos(a)]) * (1 if a == a0 else -1)  # 指向這塊裡面
                        cut = Polygon([np.array([np.cos(a), np.sin(a)]) * r + n * s for r, s in ((0, 0), (2, 0), (2, self.gap / 2), (0, self.gap / 2))])
                        poly = poly.difference(cut)
            out.append(("copen_table_top", _slab(poly, h - t, h)))
            out.append(("copen_table_edge", _slab(poly.buffer(-0.012, join_style=2), h - t - 0.012, h - t)))
            # 兩支斜腳：桌面下 r≈0.55，往外斜到地面 r≈0.70，腳底一顆輪子；兩腳頂之間一根橫樑
            tops = []
            for f in (0.28, 0.72):
                a = a0 + f * (a1 - a0)
                c, s = np.cos(a), -np.sin(a)
                top = np.array([0.55 * c, h - t - 0.03, 0.55 * s])
                foot = np.array([0.70 * c, 0.07, 0.70 * s])
                tops.append(top)
                out.append(("copen_frame", cylinder(top, foot, 0.015, 10)))
                out.append(("copen_caster", cylinder(foot + [0, -0.035, -0.012], foot + [0, -0.035, 0.012], 0.03, 10)))
                out.append(("copen_caster", cylinder(foot, foot + [0, -0.02, 0], 0.008, 6)))
            out.append(("copen_frame", cylinder(tops[0], tops[1], 0.012, 8)))
        return out
