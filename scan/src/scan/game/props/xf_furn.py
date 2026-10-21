"""協坊（協作坊教室）落地家具（桌椅以外）：講桌＋地上線管、行動音箱、空氣清淨機、中央圓柱的踢腳環、窗下木紋矮櫃、緩降機支架與收納箱。
原點在物件正下方地面、正面朝 +z、單位公尺。材質名都以 xfFurn 開頭（顏色寫在片段 colors）。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh
from shapely.geometry import Polygon

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def bx(x0, x1, y0, y1, z0, z1) -> trimesh.Trimesh:
    """用範圍寫的長方體。"""
    return box([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], [x1 - x0, y1 - y0, z1 - z0])


def profile_x(poly_zy, x0: float, x1: float) -> trimesh.Trimesh:
    """側面輪廓（z, y）沿 x 擠出 x0–x1。"""
    p = Polygon(poly_zy).buffer(0)
    m = trimesh.creation.extrude_polygon(p, x1 - x0)
    T = np.array([[0, 0, 1, x0], [0, 1, 0, 0], [1, 0, 0, 0], [0, 0, 0, 1]], float)
    m.apply_transform(T)
    if m.volume < 0:
        m.invert()
    return m


def revolve(rh, sections: int = 24) -> trimesh.Trimesh:
    """（半徑, 高度）輪廓繞 y 軸轉一圈。"""
    m = trimesh.creation.revolve(np.asarray(rh, float), sections=sections)
    m.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
    return m


def ring(r_in: float, r_out: float, y0: float, y1: float, sections: int = 40) -> trimesh.Trimesh:
    """y0–y1 的圓環（中空）。"""
    return revolve([(r_in, y0), (r_out, y0), (r_out, y1), (r_in, y1)], sections)


# ───────────────────────── 講桌 ─────────────────────────


@dataclass
class XfFurnLectern:
    """協坊講桌（照片 #1764、#1980、#9228、#1344）：下半黑框淺灰板的櫃子（四顆輪子），上半淺灰盒、桌面往使用者那側斜下，
    兩側紅棕色木板（使用者那側下角圓弧）；左手邊（使用者看）伸出木邊淺灰面的平台（高 0.95），右手邊一片低一點的黑色托盤（高 0.73）；
    桌面上一台黑色 BenQ 螢幕、一支鵝頸麥克風。scanbox 量櫃 0.72×0.75 m、桌面 1.0–1.08 m。正面（使用者站的那側）朝 +z。"""

    width: float = 0.72  # 櫃子 x
    depth: float = 0.75  # z
    back_h: float = 1.08
    front_h: float = 1.00
    cab_h: float = 0.74

    def parts(self) -> list[Part]:
        w, d, ch = self.width, self.depth, self.cab_h
        xl, xr, zb, zf = -w / 2, w / 2, -d / 2, d / 2
        K, Pn, Wd, Tp = "xfFurnLect_black", "xfFurnLect_panel", "xfFurnLect_wood", "xfFurnLect_top"
        out: list[Part] = [(K, bx(xl, xr, 0.07, ch, zb, zf))]
        e = 0.035
        out.append((Pn, bx(xl + e, xr - e, 0.07 + e, ch - e, zf, zf + 0.006)))
        out.append((Pn, bx(xl + e, xr - e, 0.07 + e, ch - e, zb - 0.006, zb)))
        out.append((Pn, bx(xl - 0.006, xl, 0.07 + e, ch - e, zb + e, zf - e)))
        out.append((Pn, bx(xr, xr + 0.006, 0.07 + e, ch - e, zb + e, zf - e)))
        for x in (xl + 0.05, xr - 0.05):
            for z in (zb + 0.05, zf - 0.05):
                out.append(("xfFurnLect_caster", cylinder([x - 0.012, 0.035, z], [x + 0.012, 0.035, z], 0.035, 10)))
        # 上半淺灰盒：側面梯形（後高前低），正面兩條抽屜縫
        xi = w / 2 + 0.025
        out.append((Pn, profile_x([(zb, ch), (zf, ch), (zf, self.front_h), (zb, self.back_h)], -xi, xi)))
        for y in (ch + 0.05, ch + 0.13):
            out.append((K, bx(-xi + 0.03, xi - 0.03, y, y + 0.006, zf, zf + 0.003)))
        # 斜面淺灰桌面
        L = np.hypot(d, self.back_h - self.front_h)
        top = box([0, 0, 0], [2 * xi - 0.02, 0.012, L])
        T = trimesh.transformations.rotation_matrix(np.arctan2(self.back_h - self.front_h, d), [1, 0, 0])
        T[:3, 3] = [0, (self.back_h + self.front_h) / 2 + 0.006, 0]
        top.apply_transform(T)
        out.append((Tp, top))
        # 兩側紅棕色木板：使用者那側下角大圓弧，頂邊順著桌面斜、略高出桌面
        r = 0.16
        arc = [(zf + 0.015 - r + r * np.sin(a), ch - 0.03 + r - r * np.cos(a)) for a in np.linspace(0, np.pi / 2, 8)]
        prof = [(zb - 0.01, ch - 0.03), *arc, (zf + 0.015, self.front_h + 0.03), (zb - 0.01, self.back_h + 0.03)]
        for s in (-1, 1):
            out.append((Wd, profile_x(prof, s * xi - (0.03 if s < 0 else 0), s * xi + (0.03 if s > 0 else 0))))
        # 左手邊（-x）平台：木框＋淺灰面，高 0.95
        px0, px1, pz0, pz1, ph = -0.99, -xi - 0.03, -0.355, 0.165, 0.95
        out.append((Wd, bx(px0, px1, ph - 0.035, ph, pz0, pz1)))
        out.append((Tp, bx(px0 + 0.03, px1, ph, ph + 0.004, pz0 + 0.02, pz1 - 0.02)))
        # 右手邊（+x）黑色托盤，高 0.73，上面一個黑色筆盒
        tx0, tx1 = xi + 0.03, 0.84
        out.append((K, bx(tx0, tx1, 0.70, 0.73, -0.285, 0.225)))
        out.append((K, bx(tx1 - 0.015, tx1, 0.73, 0.75, -0.285, 0.225)))
        out.append((K, bx(tx0 + 0.02, tx0 + 0.22, 0.73, 0.80, -0.27, -0.12)))
        # 螢幕：黑框、略往後仰，下緣靠在桌面中段
        mw, mh = 0.55, 0.33
        sc = box([0, 0, 0], [mw, mh, 0.025])
        Tm = trimesh.transformations.rotation_matrix(-0.30, [1, 0, 0])
        Tm[:3, 3] = [0.0, 1.04 + mh / 2 * np.cos(0.30), -0.06 - mh / 2 * np.sin(0.30)]
        sc.apply_transform(Tm)
        out.append((K, sc))
        glass = box([0, 0, 0.0135], [mw - 0.02, mh - 0.03, 0.002])
        glass.apply_transform(Tm)
        out.append(("xfFurnLect_screen", glass))
        out.append((K, bx(-0.12, 0.12, 1.035, 1.05, -0.17, -0.02)))
        # 鵝頸麥克風（左前角往使用者伸出）
        p0, p1, p2 = [-0.22, 1.04, 0.20], [-0.17, 1.36, 0.36], [-0.12, 1.46, 0.47]
        out.append((K, cylinder([-0.22, 1.02, 0.20], p0, 0.02, 10)))
        out.append((K, cylinder(p0, p1, 0.006, 6)))
        out.append((K, cylinder(p1, p2, 0.006, 6)))
        out.append((K, cylinder(p2, [-0.11, 1.48, 0.51], 0.012, 8)))
        return out


@dataclass
class XfFurnConduit:
    """講桌接到牆腳的黑色蛇腹線管（照片 #9100、#1500、#9300）：從講桌靠牆那角拉到北牆腳，粗約 5 cm，貼地彎一個 S。
    路徑照規劃圖黑線描（原點＝講桌那端，x＝+u、z＝+v，請用 rot 0）。"""

    r: float = 0.025

    def parts(self) -> list[Part]:
        pts = np.array([(0.0, 0.0), (0.0, -0.30), (-0.05, -0.45), (-0.18, -0.62), (-0.38, -0.75), (-0.52, -0.86), (-0.68, -0.98), (-0.78, -1.06)])
        for _ in range(2):  # Chaikin 平滑
            q = [pts[0]]
            for a, b in zip(pts[:-1], pts[1:]):
                q += [0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b]
            q.append(pts[-1])
            pts = np.array(q)
        out: list[Part] = []
        for a, b in zip(pts[:-1], pts[1:]):
            out.append(("xfFurnConduit", cylinder([a[0], self.r, a[1]], [b[0], self.r, b[1]], self.r, 8)))
        # 接牆那端：往上折進牆腳的木板縫
        e = pts[-1]
        out.append(("xfFurnConduit", cylinder([e[0], self.r, e[1]], [e[0], 0.09, e[1] - 0.03], self.r, 8)))
        return out


# ───────────────────────── 音箱、清淨機 ─────────────────────────


@dataclass
class XfFurnSpeaker:
    """北牆白板下的黑色行動音箱（照片 #2412、#10236、#1500）：黑色塑膠箱身、正面一道道橫向凹槽，頂蓋前緣貼黃色標籤，
    靠牆那側上方一條提把，房間那側是旋鈕面板，底下兩個小輪。scanbox 量 0.32（沿牆）×0.26×0.47 m。正面（凹槽面）朝 +z。"""

    width: float = 0.32
    depth: float = 0.26
    height: float = 0.45

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        B, G = "xfFurnSpk_body", "xfFurnSpk_groove"
        out: list[Part] = [(B, bx(-w / 2, w / 2, 0.03, h - 0.04, -d / 2, d / 2))]
        # 頂蓋（略窄、分兩段）
        out.append((B, bx(-w / 2 + 0.01, w / 2 - 0.01, h - 0.04, h, -d / 2 + 0.01, d / 2 - 0.01)))
        out.append((G, bx(-w / 2 + 0.02, w / 2 - 0.02, h - 0.004, h + 0.001, -0.01, 0.0)))
        out.append(("xfFurnSpk_label", bx(-0.04, 0.04, h, h + 0.002, d / 2 - 0.08, d / 2 - 0.04)))
        # 正面橫向凹槽
        for y in np.linspace(0.08, h - 0.08, 6):
            out.append((G, bx(-w / 2 + 0.03, w / 2 - 0.03, y - 0.006, y + 0.006, d / 2, d / 2 + 0.003)))
        # +x 側提把（沿 z）
        hx = w / 2 - 0.035
        for z in (-d / 2 + 0.04, d / 2 - 0.04):
            out.append((B, bx(hx - 0.015, hx + 0.015, h, h + 0.05, z - 0.015, z + 0.015)))
        out.append((B, bx(hx - 0.018, hx + 0.018, h + 0.05, h + 0.075, -d / 2 + 0.025, d / 2 - 0.025)))
        # -x 側旋鈕面板
        out.append(("xfFurnSpk_panel", bx(-w / 2 - 0.004, -w / 2, 0.12, h - 0.08, -d / 2 + 0.04, d / 2 - 0.04)))
        for y in (0.20, 0.27, 0.34):
            for z in (-0.05, 0.03):
                out.append(("xfFurnSpk_knob", cylinder([-w / 2 - 0.004, y, z], [-w / 2 - 0.02, y, z], 0.012, 8)))
        # 底部小輪（後面）、前腳墊
        for x in (-w / 2 + 0.04, w / 2 - 0.04):
            out.append((G, cylinder([x - 0.012, 0.03, -d / 2 + 0.03], [x + 0.012, 0.03, -d / 2 + 0.03], 0.03, 10)))
            out.append((G, bx(x - 0.02, x + 0.02, 0, 0.03, d / 2 - 0.05, d / 2 - 0.01)))
        return out


@dataclass
class XfFurnPurifier:
    """柱子旁的空氣清淨機（照片 #11964、#12120、#11748，Dyson Big+Quiet 那款）：深藍黑色圓筒網孔底座，
    上面一截斜切的銀色機頭（後高前低、正面往前仰約 40°），正面銀色外環、金色圓盤、黑色中心（小螢幕）。scanbox 量底座半徑約 0.17–0.19、機頭頂 0.85 m。
    正面（機頭仰的方向）朝 +z。"""

    r: float = 0.17
    base_h: float = 0.50
    head_len: float = 0.22  # 底座頂到正面中心
    head_r: float = 0.19
    tilt_deg: float = 40.0

    def parts(self) -> list[Part]:
        r, bh = self.r, self.base_h
        out: list[Part] = [("xfFurnPur_base", cylinder([0, 0.015, 0], [0, bh, 0], r, 32)),
                           ("xfFurnPur_dark", cylinder([0, 0, 0], [0, 0.015, 0], r - 0.01, 32)),
                           ("xfFurnPur_dark", ring(r - 0.01, r + 0.004, bh - 0.02, bh, 32))]
        # 側邊一條黃色標籤＋皮革拉帶
        out.append(("xfFurnPur_tag", bx(-0.03, 0.03, bh - 0.12, bh - 0.04, r - 0.01, r + 0.006)))
        # 機頭：斜切的圓筒——底圈接在底座上，頂面（正面）中心離底座頂 head_len、往 +z 仰 tilt_deg，所以後高前低
        hl, hr = self.head_len, self.head_r
        t = np.radians(self.tilt_deg)
        n = np.array([0, np.cos(t), np.sin(t)])  # 正面法向
        e1, e2 = np.array([1.0, 0, 0]), np.array([0, -np.sin(t), np.cos(t)])
        fc = np.array([0, bh + hl, 0])
        ang = np.linspace(0, 2 * np.pi, 32, endpoint=False)
        bottom = np.c_[(r - 0.005) * np.cos(ang), np.full_like(ang, bh), (r - 0.005) * np.sin(ang)]
        top = fc + hr * (np.cos(ang)[:, None] * e1 + np.sin(ang)[:, None] * e2)
        out.append(("xfFurnPur_silver", trimesh.convex.convex_hull(np.r_[bottom, top])))
        T = np.eye(4)
        T[:3, :3] = np.c_[e1, n, np.cross(e1, n)]
        T[:3, 3] = fc
        for mat, m in (("xfFurnPur_silver", ring(hr - 0.035, hr + 0.002, 0, 0.004, 32)), ("xfFurnPur_gold", cylinder([0, 0, 0], [0, 0.006, 0], hr - 0.05, 32)),
                       ("xfFurnPur_dark", cylinder([0, 0.006, 0], [0, 0.010, 0], 0.05, 20)), ("lamp_glow", bx(-0.016, 0.016, 0.010, 0.012, -0.010, 0.010))):
            m.apply_transform(T)
            out.append((mat, m))
        return out


# ───────────────────────── 中央圓柱 ─────────────────────────


@dataclass
class XfFurnPillarBase:
    """中央圓柱底部的深古銅色踢腳環（照片 #12000、#11748）：包覆層外面一圈約 12 cm 高的金屬踢腳。
    掃描量柱面半徑 0.53（離地 0.2–1.7 m 擬合，中心 u −7.845、v 4.855）。包覆層是柱牆的牆分區（parts/xf_col.json），整根貼同一張沒字的編織紋理。"""

    r: float = 0.535
    height: float = 0.12

    def parts(self) -> list[Part]:
        return [("xfFurnPillar_base", ring(self.r - 0.03, self.r, 0.0, self.height, 48))]


# ───────────────────────── 窗下矮櫃 ─────────────────────────


@dataclass
class XfFurnLowCab:
    """南側窗下的木紋矮櫃（照片 #13500、#6500、#13440、#7164）：整排灰棕木紋門板（每扇約 0.5 m、門縫一條條直線），
    上面一片稍深色的木紋檯面（厚 3 cm、往前凸 2 cm），底下一條很細的暗色踢腳。scanbox 量深 0.38–0.41、檯面高 0.83–0.85。
    正面（門板）朝 +z。"""

    length: float = 4.0  # x
    depth: float = 0.40
    height: float = 0.84

    def parts(self) -> list[Part]:
        L, d, h = self.length, self.depth, self.height
        zb, zf = -d / 2, d / 2 - 0.02  # 門板面比檯面前緣退 2 cm
        tt = 0.03
        out: list[Part] = [("xfFurnCab_body", bx(-L / 2, L / 2, 0.025, h - tt, zb, zf)),
                           ("xfFurnCab_kick", bx(-L / 2 + 0.01, L / 2 - 0.01, 0.0, 0.025, zb, zf - 0.015)),
                           ("xfFurnCab_top", bx(-L / 2 - 0.005, L / 2 + 0.005, h - tt, h, zb, d / 2))]
        # 檯面下緣的陰影縫
        out.append(("xfFurnCab_seam", bx(-L / 2, L / 2, h - tt - 0.006, h - tt, zf, zf + 0.002)))
        n = max(1, int(round(L / 0.50)))
        for x in np.linspace(-L / 2, L / 2, n + 1)[1:-1]:
            out.append(("xfFurnCab_seam", bx(x - 0.002, x + 0.002, 0.03, h - tt - 0.006, zf, zf + 0.002)))
        return out


# ───────────────────────── 緩降機 ─────────────────────────


@dataclass
class XfFurnEscapePost:
    """緩降機支架（照片 #13440、#6936、#7000）：東段矮櫃西端旁的不鏽鋼方管直立柱，底下一片方形底板（四顆螺絲），
    上端一個不鏽鋼固定座、側面一顆紅色球形把手。scanbox 量柱位 u −6.86、v 8.17。正面朝 +z。"""

    height: float = 1.30

    def parts(self) -> list[Part]:
        h = self.height
        S = "xfFurnEsc_steel"
        out: list[Part] = [(S, bx(-0.11, 0.11, 0, 0.008, -0.11, 0.11)),
                           (S, bx(-0.03, 0.03, 0.008, h, -0.04, 0.04)),
                           (S, bx(-0.05, 0.05, h - 0.20, h - 0.02, -0.06, 0.06)),
                           (S, bx(-0.035, 0.035, h - 0.02, h, -0.045, 0.045))]
        for x in (-0.08, 0.08):
            for z in (-0.08, 0.08):
                out.append(("xfFurnEsc_bolt", cylinder([x, 0.008, z], [x, 0.02, z], 0.008, 8)))
        # 側面紅色球形把手（＋x）
        out.append((S, cylinder([0.03, h - 0.33, 0], [0.09, h - 0.33, 0], 0.012, 8)))
        out.append(("xfFurnEsc_red", trimesh.creation.icosphere(2, radius=0.025).apply_translation([0.10, h - 0.33, 0])))
        # 綠色檢查標籤
        out.append(("xfFurnEsc_tag", bx(-0.02, 0.02, h - 0.30, h - 0.24, 0.04, 0.042)))
        return out


@dataclass
class XfFurnEscapeCase:
    """緩降機收納箱（照片 #13440、#6936）：米白偏綠的塑膠手提箱直立在地上，頂部一個提把，正面一枚圓形藍白標籤。
    scanbox 量約 0.30×0.15、高 0.36 m。正面朝 +z。"""

    width: float = 0.30
    depth: float = 0.15
    height: float = 0.36

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        C = "xfFurnCase_body"
        out: list[Part] = [(C, bx(-w / 2, w / 2, 0.0, h, -d / 2, d / 2)),
                           ("xfFurnCase_seam", bx(-w / 2 - 0.002, w / 2 + 0.002, h * 0.55, h * 0.55 + 0.006, -d / 2 - 0.002, d / 2 + 0.002))]
        for x in (-0.06, 0.06):
            out.append((C, bx(x - 0.012, x + 0.012, h, h + 0.035, -0.015, 0.015)))
        out.append((C, bx(-0.075, 0.075, h + 0.035, h + 0.055, -0.015, 0.015)))
        out.append(("xfFurnCase_label", cylinder([0.05, h * 0.42, d / 2], [0.05, h * 0.42, d / 2 + 0.003], 0.05, 20)))
        return out
