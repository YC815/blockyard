"""自主教室回報修正（zz_fix）：空氣清淨機、整組 U 形卡座（轉角無接縫、左段靠背後整塊平台＋嵌燈）。
原點在物件正下方地面、正面朝 +z、單位公尺。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh
from shapely.geometry import LineString, Point, Polygon, box as sbox
from shapely.ops import unary_union

from scan.game.mesh import box

Part = tuple[str, trimesh.Trimesh]


def rounded_square(w: float, d: float, y0: float, y1: float, r: float, shrink: float = 0.0, n: int = 6) -> trimesh.Trimesh:
    """圓角長方柱：俯視 w×d、四角半徑 r，底部往內縮 shrink。"""
    pts = []
    for y, s in ((y0, shrink), (y1, 0.0)):
        for cx, cz, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
            for a in np.radians(np.linspace(a0, a0 + 90, n)):
                pts.append([cx * (w / 2 - r - s) + r * np.cos(a), y, cz * (d / 2 - r - s) + r * np.sin(a)])
    return trimesh.convex.convex_hull(np.array(pts))


def prism(geom, y0: float, y1: float) -> list[trimesh.Trimesh]:
    """俯視多邊形（本地 x、z）擠出成 y0–y1 的柱體；MultiPolygon 每塊一個。"""
    out = []
    for g in getattr(geom, "geoms", [geom]):
        if g.is_empty or g.area < 1e-5 or g.geom_type != "Polygon":
            continue
        flip = Polygon([(x, -z) for x, z in g.exterior.coords], [[(x, -z) for x, z in r.coords] for r in g.interiors])
        m = trimesh.creation.extrude_polygon(flip, y1 - y0)
        m.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))  # (x, −z, h) → (x, h, z)
        m.apply_translation([0, y0, 0])
        out.append(m)
    return out


# ---------- 空氣清淨機 ----------

@dataclass
class ZzFixAirPurifier:
    """空氣清淨機（照片 #6564、#6396、#276、#6552）：香檳金拉絲金屬的圓角方形機身，頂上一圈深灰上蓋、中間方形出風格柵，
    底下一片淺灰底座（比機身略大）。scanbox：俯視約 0.32×0.32、高 0.70。"""

    width: float = 0.32
    depth: float = 0.32
    height: float = 0.70

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        cap = 0.075
        out: list[Part] = [
            ("zzfix_pur_base", rounded_square(w + 0.02, d + 0.02, 0.0, 0.018, 0.05)),
            ("zzfix_pur_body", rounded_square(w, d, 0.018, h - cap, 0.055, shrink=0.008)),
            ("zzfix_pur_top", rounded_square(w, d, h - cap, h - 0.012, 0.055)),
            ("zzfix_pur_top", rounded_square(w - 0.02, d - 0.02, h - 0.012, h, 0.045)),
        ]
        g = min(w, d) - 0.09  # 出風格柵：淺灰方格
        out.append(("zzfix_pur_grille", box([0, h + 0.001, 0], [g, 0.002, g])))
        for k in np.linspace(-g / 2, g / 2, 9):
            out.append(("zzfix_pur_top", box([k, h + 0.0025, 0], [0.006, 0.003, g])))
            out.append(("zzfix_pur_top", box([0, h + 0.0025, k], [g, 0.003, 0.006])))
        out.append(("zzfix_pur_top", box([0, h + 0.004, 0], [0.07, 0.004, 0.07])))  # 格柵中間的方塊
        out.append(("zzfix_pur_top", box([0, 0.06, d / 2 - 0.004], [0.06, 0.012, 0.004])))  # 機身下方的小標牌
        return out


# ---------- U 形卡座 ----------

@dataclass
class ZzFixSofa:
    """靠牆軟墊卡座（照片 #1464、#9432、#312、#288、#276）：沿左牆、窗牆、右牆一整組 U 形，兩個轉角是整塊直角（沒有接縫），
    椅背每約 1.45 m 一段（段縫只在直段上）；座墊下木紋底座＋內縮深色踢腳。
    左牆那段靠背和牆之間是一整塊平台（頂面約 0.88），貼牆那邊嵌一條燈帶往上打亮牆面。
    座標：放在房間原點、rot 0，本地 x＝u、本地 z＝v。face：靠背正面（坐的人靠的那面）的折線；
    room：房間牆線（walls.json），座墊、靠背、平台都裁在牆裡面，不穿牆。"""

    face: tuple = ()
    room: tuple = ()
    seams: tuple = ()  # 椅背段縫（靠背正面上的點）
    led_box: tuple = ()  # 燈帶範圍 [x0, x1, z0, z1]：平台貼牆的那一條
    seat_h: float = 0.45
    seat_d: float = 0.44  # 從靠背正面量到座墊前緣
    back_h: float = 0.90
    back_t: float = 0.10
    ledge_h: float = 0.88

    def parts(self) -> list[Part]:
        line = LineString(self.face)
        room = Polygon(self.room).buffer(-0.006, join_style=2)
        side = 1.0  # 房間在折線哪一側：shapely 單側 buffer 正值在左側，座墊那塊大半在房間裡的那側就是
        inner = line.buffer(self.seat_d, single_sided=True, join_style=2)
        if inner.intersection(room).area < 0.5 * inner.area:
            side = -1.0
            inner = line.buffer(-self.seat_d, single_sided=True, join_style=2)

        def rear(d):
            return line.buffer(-side * d, single_sided=True, join_style=2)
        seat = unary_union([inner, rear(0.05)]).intersection(room)  # 往後多 5 cm 藏進靠背，圓角內縮時後緣不會露縫
        back = rear(self.back_t).intersection(room)
        ledge = rear(0.8).difference(rear(self.back_t - 0.01)).intersection(room)
        sh, bh = self.seat_h, self.back_h
        out: list[Part] = []
        out += [("zz_kick", m) for m in prism(seat.buffer(-0.08, join_style=2), 0.0, 0.07)]
        out += [("bench_wood", m) for m in prism(seat.buffer(-0.035, join_style=2), 0.07, sh - 0.10)]
        out += [("fabric_light", m) for m in prism(seat, sh - 0.10, sh - 0.03)]
        out += [("fabric_light", m) for m in prism(seat.buffer(-0.012, join_style=2), sh - 0.03, sh - 0.012)]
        out += [("fabric_light", m) for m in prism(seat.buffer(-0.03, join_style=2), sh - 0.012, sh)]
        out += [("fabric_light", m) for m in prism(back, 0.07, bh - 0.02)]
        out += [("fabric_light", m) for m in prism(back.buffer(-0.015, join_style=2), bh - 0.02, bh)]
        out += [("zzfix_ledge", m) for m in prism(ledge, 0.0, self.ledge_h)]
        if self.led_box:
            x0, x1, z0, z1 = self.led_box
            led = ledge.intersection(Polygon(self.room).exterior.buffer(0.045)).intersection(sbox(x0, z0, x1, z1))
            out += [("lamp_glow", m) for m in prism(led, self.ledge_h - 0.01, self.ledge_h + 0.004)]
        for p in self.seams:  # 段縫：靠背正面一條深色細線、座墊上一條
            q = np.array(p, float)
            s = line.project(Point(*q))
            a, b = np.array(line.interpolate(max(s - 0.05, 0)).coords[0]), np.array(line.interpolate(s + 0.05).coords[0])
            t = (b - a) / np.linalg.norm(b - a)
            yaw = np.arctan2(-t[1], t[0])  # 本地 x 對齊折線方向
            n = np.array([-t[1], t[0]]) * side  # 往房間裡
            c = np.array(line.interpolate(s).coords[0])
            fc = c + n * 0.002
            out.append(("zzfix_seam", box([fc[0], (sh + bh - 0.02) / 2, fc[1]], [0.006, bh - 0.04 - sh, 0.006], yaw)))
            sc = c + n * (self.seat_d / 2)
            out.append(("zzfix_seam", box([sc[0], sh + 0.001, sc[1]], [0.006, 0.004, self.seat_d - 0.04], yaw)))
        return out

