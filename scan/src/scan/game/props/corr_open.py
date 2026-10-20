"""走廊右段：開放教室（白色拼接大圓桌、黑色網椅、講桌、掃地機器人基座）、長高桌區（木紋長高桌、棕色皮革高腳椅、黑色錐形吊燈）、
走廊末端木地板區（拱形書櫃、放乾燥花的矮櫃、飲水機）。
原點在物件正下方地面、正面朝 +z、單位公尺。材質名都以 copen_ 開頭（顏色寫在片段 colors）。"""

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


def slab(poly_xz, y0: float, y1: float) -> trimesh.Trimesh:
    """俯視多邊形（家具座標的 x、z）擠出成 y0–y1 的板。"""
    p = Polygon([(x, -z) for x, z in poly_xz]).buffer(0)
    m = trimesh.creation.extrude_polygon(p, y1 - y0)
    m.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))  # (x, y, h) → (x, h, -y)
    m.apply_translation([0, y0, 0])
    return m


def profile_x(poly_zy, x0: float, x1: float) -> trimesh.Trimesh:
    """側面輪廓（z, y）沿 x 擠出 x0–x1（講桌斜面木箱用）。"""
    p = Polygon(poly_zy).buffer(0)
    m = trimesh.creation.extrude_polygon(p, x1 - x0)  # 2D (z, y)、擠出方向 = 3D z
    T = np.array([[0, 0, 1, x0], [0, 1, 0, 0], [1, 0, 0, 0], [0, 0, 0, 1]], float)  # x ← c、y ← b、z ← a
    m.apply_transform(T)
    if m.volume < 0:
        m.invert()
    return m


def revolve(rh, sections: int = 20) -> trimesh.Trimesh:
    """（半徑, 高度）輪廓繞 y 軸轉一圈。"""
    m = trimesh.creation.revolve(np.asarray(rh, float), sections=sections)
    m.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
    return m


def tapered(x, z, y0, y1, w0, w1, t) -> trimesh.Trimesh:
    """上寬下窄的扁桌腳：底部寬 w0、頂部寬 w1（x 方向），厚 t（z）。"""
    pts = [[x + s * w / 2, y, z + q * t / 2] for y, w in ((y0, w0), (y1, w1)) for s in (-1, 1) for q in (-1, 1)]
    return trimesh.convex.convex_hull(np.array(pts))


# ───────────────────────── 開放教室 ─────────────────────────


@dataclass
class CorrOpenRoundTable:
    """白色拼接大圓桌（照片 #17748、#18360、#17664）：三塊 120° 的扇形桌拼成一個圓，中間六角形洞，拼縫從洞的角往外；
    每塊底下兩支銀白色斜腳，腳底一條橫桿＋兩顆黑色輪子。scanbox 量桌面半徑 0.92–0.94 m、高 0.775 m、洞半徑約 0.22–0.35 m。"""

    radius: float = 0.93
    height: float = 0.775
    hole: float = 0.36  # 六角洞外接圓半徑
    pieces: int = 3
    seam0: float = 0.0  # 第一條拼縫的角度（度，從 +x 往 -z 量）
    top_t: float = 0.028

    def parts(self) -> list[Part]:
        R, h, n = self.radius, self.height, self.pieces
        out: list[Part] = []
        corners = 2 * n  # 洞的角數
        for k in range(n):
            a0 = np.radians(self.seam0) + k * 2 * np.pi / n
            a1 = a0 + 2 * np.pi / n
            arc = [(R * np.cos(a), R * np.sin(a)) for a in np.linspace(a0, a1, 24)]
            inner = [(self.hole * np.cos(a), self.hole * np.sin(a)) for a in np.linspace(a1, a0, corners // n + 1)]
            poly = Polygon(arc + inner).buffer(-0.006)  # 拼縫留 12 mm
            xz = [(x, -y) for x, y in poly.exterior.coords[:-1]]
            out.append(("copen_table_top", slab(xz, h - self.top_t, h)))
            out.append(("copen_table_edge", slab([(x * 0.985, z * 0.985) for x, z in xz], h - self.top_t - 0.012, h - self.top_t)))
            # 兩支腳：桌面下 r≈0.55，往外斜到地面 r≈0.68
            for f in (0.27, 0.73):
                a = a0 + f * (a1 - a0)
                c, s = np.cos(a), -np.sin(a)
                top = np.array([0.55 * c, h - self.top_t - 0.03, 0.55 * s])
                foot = np.array([0.68 * c, 0.07, 0.68 * s])
                out.append(("copen_frame", cylinder(top, foot, 0.016, 10)))
                tg = np.array([-s, 0, c]) * 0.17  # 切線方向
                out.append(("copen_frame", cylinder(foot - tg, foot + tg, 0.014, 8)))
                for e in (-1, 1):
                    w = foot + e * tg
                    out.append(("copen_caster", cylinder(w + [0, -0.035, -0.012], w + [0, -0.035, 0.012], 0.03, 10)))
                    out.append(("copen_caster", cylinder(w, w + [0, -0.02, 0], 0.008, 6)))
            # 桌面下兩支腳之間的橫樑
            p0 = np.array([0.55 * np.cos(a0 + 0.27 * (a1 - a0)), h - self.top_t - 0.03, -0.55 * np.sin(a0 + 0.27 * (a1 - a0))])
            p1 = np.array([0.55 * np.cos(a0 + 0.73 * (a1 - a0)), h - self.top_t - 0.03, -0.55 * np.sin(a0 + 0.73 * (a1 - a0))])
            out.append(("copen_frame", cylinder(p0, p1, 0.013, 8)))
        return out


@dataclass
class CorrOpenMeshChair:
    """黑色網布會議椅（照片 #17748、#18360、#17976）：黑色軟墊座面、黑色網布椅背（略往後仰、上緣彎弧），
    銀灰色鋼管側框：扶手（上面白色扶手墊）往前折下成前腳、座面後方一支後腳，四腳都是黑色輪子。
    scanbox：座面高約 0.47 m、椅背頂約 0.93 m。正面（坐的人面向）朝 +z。"""

    seat_h: float = 0.47
    width: float = 0.48
    depth: float = 0.46
    back_top: float = 0.93
    arm_h: float = 0.66

    def parts(self) -> list[Part]:
        sh, w, d = self.seat_h, self.width, self.depth
        out: list[Part] = [("copen_seat", bx(-w / 2, w / 2, sh - 0.07, sh, -d / 2 + 0.02, d / 2))]
        out.append(("copen_seat", cylinder([-w / 2, sh - 0.035, d / 2], [w / 2, sh - 0.035, d / 2], 0.035, 10)))  # 圓弧前緣
        # 椅背：下窄上寬、往後仰的網布，分五條沿弧排（下緣離座面 6 cm 的空隙）；上緣一圈黑色塑膠框
        yb, yt = sh + 0.06, self.back_top - 0.01
        zb_, zt_ = -d / 2 + 0.01, -d / 2 - 0.17
        wb, wt = 0.34, 0.45

        def bp(k, y, z, wd):  # 椅背弧面上的點：k ∈ [-1, 1]
            a = k * 0.55
            return np.array([np.sin(a) * wd / 2 / np.sin(0.55), y, z + (1 - np.cos(a)) * 0.10])

        ks = np.linspace(-1, 1, 6)
        for k0, k1 in zip(ks[:-1], ks[1:]):
            pts = [bp(k, y, z, wd) + [0, 0, dz] for k in (k0, k1) for y, z, wd in ((yb, zb_, wb), (yt, zt_, wt)) for dz in (-0.012, 0.012)]
            out.append(("copen_mesh", trimesh.convex.convex_hull(np.array(pts))))
        rim = [bp(k, yt, zt_, wt) for k in np.linspace(-1, 1, 7)]
        for a, b in zip(rim[:-1], rim[1:]):
            out.append(("copen_seat", cylinder(a, b, 0.016, 8)))
        for k in (-1, 1):
            out.append(("copen_seat", cylinder(bp(k, yb, zb_, wb), bp(k, yt, zt_, wt), 0.014, 8)))
        out.append(("copen_seat", cylinder(bp(-1, yb, zb_, wb), bp(1, yb, zb_, wb), 0.014, 8)))
        F = "copen_frame"
        for sx in (-1, 1):
            x = sx * (w / 2 + 0.02)
            A = np.array([x, self.arm_h, -d / 2 + 0.02])  # 扶手後端（接椅背）
            B = np.array([x, self.arm_h, d / 2 - 0.05])  # 扶手前端
            Fr = np.array([sx * (w / 2 + 0.04), 0.06, d / 2 + 0.06])  # 前腳底
            J = np.array([x, sh - 0.08, -d / 2 + 0.05])  # 座面後方接點
            Rr = np.array([sx * (w / 2 + 0.04), 0.06, -d / 2 - 0.14])  # 後腳底
            out.append((F, cylinder(A, B, 0.012, 8)))
            out.append((F, cylinder(B, Fr, 0.012, 8)))
            out.append((F, cylinder(J, Rr, 0.012, 8)))
            out.append((F, cylinder(J, A, 0.012, 8)))
            out.append((F, cylinder(J, J + [0, 0, d - 0.12], 0.011, 8)))  # 座面下側管
            out.append(("copen_armpad", bx(x - 0.025, x + 0.025, self.arm_h + 0.005, self.arm_h + 0.03, -0.10, d / 2 - 0.02)))
            for p in (Fr, Rr):
                out.append(("copen_caster", cylinder(p + [-0.012, -0.03, 0], p + [0.012, -0.03, 0], 0.028, 10)))
        out.append((F, cylinder([-w / 2 - 0.02, sh - 0.08, d / 2 - 0.08], [w / 2 + 0.02, sh - 0.08, d / 2 - 0.08], 0.01, 8)))
        return out


@dataclass
class CorrOpenLectern:
    """講桌（照片 #20952、#17976）：下半是黑框白板的櫃子（四顆輪子），上半紅棕色木箱、桌面往使用者那側斜下（後高 1.12、前低 0.98），
    前方左側伸出一片木邊淺灰面的平台（高 0.90）、後角一支黑色鵝頸麥克風。scanbox 量櫃 0.70×0.62 m、平台伸出 0.63 m。
    正面（使用者站的那側、平台伸出的方向）朝 +z。"""

    width: float = 0.70  # x
    depth: float = 0.62  # z
    back_h: float = 1.12
    front_h: float = 0.98
    cab_h: float = 0.75

    def parts(self) -> list[Part]:
        w, d, ch = self.width, self.depth, self.cab_h
        xl, xr, zb, zf = -w / 2, w / 2, -d / 2, d / 2
        K, Wt, Wd = "copen_lect_black", "copen_lect_panel", "copen_lect_wood"
        out: list[Part] = [(K, bx(xl, xr, 0.07, ch, zb, zf))]
        e = 0.035
        out.append((Wt, bx(xl + e, xr - e, 0.07 + e, ch - e, zf, zf + 0.006)))
        out.append((Wt, bx(xl + e, xr - e, 0.07 + e, ch - e, zb - 0.006, zb)))
        out.append((Wt, bx(xl - 0.006, xl, 0.07 + e, ch - e, zb + e, zf - e)))
        out.append((Wt, bx(xr, xr + 0.006, 0.07 + e, ch - e, zb + e, zf - e)))
        for x in (xl + 0.05, xr - 0.05):
            for z in (zb + 0.05, zf - 0.05):
                out.append(("copen_caster", cylinder([x - 0.012, 0.035, z], [x + 0.012, 0.035, z], 0.035, 10)))
        # 上半木箱：側面梯形
        out.append((Wd, profile_x([(zb - 0.01, ch), (zf + 0.01, ch), (zf + 0.01, self.front_h), (zb - 0.01, self.back_h)], xl - 0.01, xr + 0.01)))
        # 斜面上的淺灰桌面（內縮）
        L = np.hypot(d, self.back_h - self.front_h)
        top = box([0, 0, 0], [w - 0.06, 0.01, L - 0.06])
        T = trimesh.transformations.rotation_matrix(np.arctan2(self.back_h - self.front_h, d), [1, 0, 0])
        T[:3, 3] = [0, (self.back_h + self.front_h) / 2 + 0.004, 0]
        top.apply_transform(T)
        out.append(("copen_lect_top", top))
        # 前方伸出的平台：x −0.36～0.16、z 0.31～0.94
        out.append((Wd, bx(-0.36, 0.16, 0.86, 0.90, zf, zf + 0.63)))
        out.append(("copen_lect_top", bx(-0.35, 0.15, 0.90, 0.905, zf, zf + 0.62)))
        # 鵝頸麥克風
        out.append((K, cylinder([xr - 0.08, self.back_h, zb + 0.08], [xr - 0.08, self.back_h + 0.25, zb + 0.13], 0.006, 6)))
        out.append((K, cylinder([xr - 0.08, self.back_h + 0.25, zb + 0.13], [xr - 0.08, self.back_h + 0.33, zb + 0.22], 0.012, 8)))
        return out


@dataclass
class CorrOpenVacDock:
    """掃地拖地機器人基座（照片 #17748 左下）：白色直立基座（0.47 寬、0.28 深、0.42 高），前面一片深灰底盤，上面停著白色圓形機器人。
    scanbox 量 u 21.70–22.20、v −1.05～−0.58。正面（機器人出入那側）朝 +z。"""

    width: float = 0.47
    depth: float = 0.28
    height: float = 0.42
    base: float = 0.24  # 前面底盤長

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        z0 = -(d + self.base) / 2
        out: list[Part] = [("copen_vac_white", bx(-w / 2, w / 2, 0, h, z0, z0 + d))]
        out.append(("copen_vac_grey", bx(-w / 2 + 0.02, w / 2 - 0.02, 0, 0.03, z0 + d, z0 + d + self.base)))
        out.append(("copen_vac_white", cylinder([0, 0.03, z0 + d + 0.15], [0, 0.12, z0 + d + 0.15], 0.17, 24)))
        out.append(("copen_vac_grey", cylinder([0, 0.12, z0 + d + 0.15], [0, 0.125, z0 + d + 0.15], 0.06, 16)))
        out.append(("copen_vac_grey", bx(-w / 2 + 0.03, w / 2 - 0.03, h - 0.005, h + 0.003, z0 + 0.03, z0 + d - 0.03)))
        return out


# ───────────────────────── 長高桌區 ─────────────────────────


@dataclass
class CorrOpenBarTable:
    """長高桌（照片 #14460、#5508）：淺色木紋桌面（3.0×0.56 m、高 1.03 m），黑色上寬下窄的扁腳：兩端各一對、中間一對，
    桌面下一圈黑色框。scanbox 量桌面 u 20.81–23.80、v 4.67–5.23；黑腳在 u 20.98、22.2–22.4、23.6。"""

    length: float = 3.0
    depth: float = 0.56
    height: float = 1.03
    top_t: float = 0.04

    def parts(self) -> list[Part]:
        L, d, h, t = self.length, self.depth, self.height, self.top_t
        out: list[Part] = [("copen_bar_wood", bx(-L / 2, L / 2, h - t, h, -d / 2, d / 2))]
        K = "copen_black"
        zs = d / 2 - 0.07
        for x in (-L / 2 + 0.18, 0.0, L / 2 - 0.18):
            for z in (-zs, zs):
                out.append((K, tapered(x, z, 0.0, h - t - 0.05, 0.05, 0.10, 0.04)))
            out.append((K, bx(x - 0.03, x + 0.03, h - t - 0.05, h - t, -zs - 0.02, zs + 0.02)))
        for z in (-zs, zs):
            out.append((K, bx(-L / 2 + 0.15, L / 2 - 0.15, h - t - 0.05, h - t, z - 0.02, z + 0.02)))
        return out


@dataclass
class CorrOpenBarStool:
    """棕色皮革高腳椅（照片 #14460、#5508）：一體的皮革座面＋彎弧椅背（椅背頂約 0.95 m，推進桌下時剛好在桌緣下），
    四支黑色細鋼腳往外斜、離地 0.3 m 一圈方形踏腳。scanbox：座面高約 0.72 m。正面朝 +z。"""

    seat_h: float = 0.72
    width: float = 0.44
    depth: float = 0.42
    back_top: float = 0.95

    def parts(self) -> list[Part]:
        sh, w, d = self.seat_h, self.width, self.depth
        M = "copen_leather"
        out: list[Part] = [(M, bx(-w / 2, w / 2, sh - 0.05, sh, -d / 2 + 0.02, d / 2))]
        out.append((M, cylinder([-w / 2, sh - 0.025, d / 2], [w / 2, sh - 0.025, d / 2], 0.025, 8)))
        bh = self.back_top - sh + 0.04
        for k in np.linspace(-1, 1, 5):
            ang = k * 0.55
            x, z = np.sin(ang) * w / 2, -d / 2 + (1 - np.cos(ang)) * w / 2 * 0.7
            panel = box([0, 0, 0], [w / 4.0, bh, 0.035])
            T = trimesh.transformations.rotation_matrix(-0.12, [1, 0, 0])
            T = trimesh.transformations.rotation_matrix(-ang, [0, 1, 0]) @ T
            T[:3, 3] = [x, sh - 0.04 + bh / 2, z]
            panel.apply_transform(T)
            out.append((M, panel))
        K = "copen_black"
        feet = []
        for sx in (-1, 1):
            for sz in (-1, 1):
                top = np.array([sx * (w / 2 - 0.06), sh - 0.05, sz * (d / 2 - 0.06)])
                foot = np.array([sx * (w / 2 + 0.03), 0.0, sz * (d / 2 + 0.03)])
                out.append((K, cylinder(top, foot, 0.009, 8)))
                feet.append(top + (foot - top) * (1 - 0.30 / (sh - 0.05)))
        for i in range(4):
            a, b = feet[[0, 1, 3, 2][i]], feet[[1, 3, 2, 0][i]]
            out.append((K, cylinder(a, b, 0.008, 6)))
        return out


@dataclass
class CorrOpenConeLamp:
    """黑色錐形吊燈（照片 #14460、#5508）：上面細管、往下張開成喇叭形，燈罩外黑內金、底部發光；細線吊到天花板。原點在燈正下方地面。"""

    bottom: float = 1.80  # 燈罩下緣離地
    ceiling: float = 2.30
    shade_h: float = 0.40
    radius: float = 0.10

    def parts(self) -> list[Part]:
        b, H, r = self.bottom, self.shade_h, self.radius
        prof = [(0.0, 0.004), (r, 0.0), (r * 0.82, 0.10), (r * 0.5, 0.22), (r * 0.3, 0.30), (0.025, H), (0.0, H)]
        shade = revolve(prof, 24).apply_translation([0, b, 0])
        out: list[Part] = [("copen_lamp_black", shade)]
        out.append(("copen_lamp_gold", cylinder([0, b - 0.002, 0], [0, b + 0.002, 0], r * 0.95, 24)))
        out.append(("lamp_glow", cylinder([0, b - 0.004, 0], [0, b - 0.002, 0], r * 0.45, 16)))
        out.append(("copen_lamp_black", cylinder([0, b + H, 0], [0, self.ceiling, 0], 0.003, 6)))
        out.append(("copen_lamp_black", cylinder([0, self.ceiling - 0.02, 0], [0, self.ceiling, 0], 0.04, 12)))
        return out


# ───────────────────────── 走廊末端 ─────────────────────────


@dataclass
class CorrOpenArchShelf:
    """拱形開放書櫃（照片 #4940、#4824、#4908）：淺灰木色，每一格是一個上緣半圓拱的大框，框裡左右兩欄、六層層板，
    最上面一層是放展示品的高格；框跟框之間是厚立柱。背板同色。沿 x 排 bays 格、靠牆側 −z。"""

    bays: int = 2
    bay_w: float = 0.82  # 一格（含一支立柱）的寬
    height: float = 2.35
    depth: float = 0.30
    post: float = 0.10

    def parts(self) -> list[Part]:
        n, bw, H, D, p = self.bays, self.bay_w, self.height, self.depth, self.post
        L = n * bw + p
        S, Bk, Bd = "copen_shelf", "copen_shelf_back", "copen_shelf_board"
        out: list[Part] = [(Bk, bx(-L / 2, L / 2, 0, H, -D / 2, -D / 2 + 0.02))]
        for i in range(n + 1):
            x = -L / 2 + i * bw
            out.append((S, bx(x, x + p, 0, H, -D / 2, D / 2)))
        out.append((S, bx(-L / 2, L / 2, 0, 0.08, -D / 2, D / 2 - 0.02)))  # 踢腳
        r = (bw - p) / 2  # 拱半徑
        spring = H - r - 0.06  # 拱起點
        for i in range(n):
            x0 = -L / 2 + i * bw + p
            x1 = x0 + bw - p
            xc = (x0 + x1) / 2
            # 拱：用一層層水平條把拱外的角填起來
            for y in np.linspace(spring, H, 9)[:-1]:
                y2 = y + (H - spring) / 8
                ym = (y + y2) / 2 - spring
                half = np.sqrt(max(r * r - ym * ym, 0.0)) if ym < r else 0.0
                for a, c in ((x0, xc - half), (xc + half, x1)):
                    if c - a > 0.003:
                        out.append((S, bx(a, c, y, y2, -D / 2, D / 2)))
            for y in (0.08, 0.40, 0.72, 1.04, 1.36, 1.68):  # 層板
                out.append((Bd, bx(x0, x1, y, y + 0.025, -D / 2 + 0.02, D / 2 - 0.01)))
            out.append((Bd, bx(xc - 0.012, xc + 0.012, 0.08, 1.70, -D / 2 + 0.02, D / 2 - 0.01)))  # 中間隔板
        return out


@dataclass
class CorrOpenCabinet:
    """末端牆邊的淺灰木色矮櫃（照片 #15552、#4908）：方正的櫃子，上面一個玻璃花瓶插著乾燥花。scanbox 量 0.85×0.5 m、高 0.95 m。"""

    width: float = 0.85
    depth: float = 0.50
    height: float = 0.95
    vase_x: float = 0.0

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        out: list[Part] = [("copen_cab", bx(-w / 2, w / 2, 0.06, h, -d / 2, d / 2)),
                           ("copen_cab_dark", bx(-w / 2 + 0.02, w / 2 - 0.02, 0, 0.06, -d / 2 + 0.02, d / 2 - 0.04))]
        vx = self.vase_x
        out.append(("glass", cylinder([vx, h, 0], [vx, h + 0.16, 0], 0.06, 16)))
        rng = np.random.default_rng(3)
        for k in range(9):
            a = rng.uniform(0, 2 * np.pi)
            tip = np.array([vx + np.cos(a) * rng.uniform(0.10, 0.25), h + rng.uniform(0.40, 0.60), np.sin(a) * rng.uniform(0.08, 0.2)])
            out.append(("copen_twig", cylinder([vx, h + 0.05, 0], tip, 0.004, 5)))
            out.append(("copen_flower", trimesh.creation.icosphere(1, radius=rng.uniform(0.05, 0.08)).apply_translation(tip)))
        return out


@dataclass
class CorrOpenWaterDispenser:
    """飲水機：矮櫃左邊的黑色落地型冰溫熱飲水機（照片 #15548、#15560、#15530）。下半是黑色櫃身，櫃頂前半是灰色格柵接水盤；
    後半往上是較窄的機頭塔，機頭往前凸出蓋住出水區，底下三支出水口（冰、溫、熱），機頭正面三顆彩色按鍵、上方彩色標示面板＋小螢幕，
    出水區背板貼紅色警告貼紙。scanbox 機身前緣 v 3.82、u 28.0–28.32，接水盤高約 0.85，頂約 1.42。正面朝 +z。"""

    width: float = 0.32
    depth: float = 0.42
    height: float = 1.42
    cab_h: float = 0.85  # 下櫃（接水盤）高
    head_y0: float = 1.06  # 機頭下緣（出水區上緣）
    head_front: float = 0.17  # 機頭前緣（本地 z）

    def parts(self) -> list[Part]:
        w, d, h, ch = self.width, self.depth, self.height, self.cab_h
        zf, zb = d / 2, -d / 2
        out: list[Part] = []
        # 下櫃：微內縮的踢腳＋櫃身，正面一條門縫
        out.append(("copen_black", bx(-w / 2 + 0.015, w / 2 - 0.015, 0, 0.05, zb + 0.01, zf - 0.02)))
        out.append(("copen_black", bx(-w / 2, w / 2, 0.05, ch, zb, zf)))
        out.append(("copenDisp_seam", bx(-w / 2 + 0.03, w / 2 - 0.03, 0.12, 0.122, zf, zf + 0.003)))
        out.append(("copenDisp_seam", bx(-0.001, 0.001, 0.12, ch - 0.06, zf, zf + 0.003)))
        # 接水盤：櫃頂前半的灰色淺盤＋格柵條
        tz0, tz1 = -0.02, zf - 0.015
        out.append(("copenDisp_tray", bx(-w / 2 + 0.015, w / 2 - 0.015, ch, ch + 0.02, tz0, tz1)))
        for x in np.linspace(-w / 2 + 0.04, w / 2 - 0.04, 7):
            out.append(("copenDisp_grille", bx(x - 0.006, x + 0.006, ch + 0.02, ch + 0.026, tz0 + 0.015, tz1 - 0.015)))
        # 機頭塔：櫃頂後半往上
        out.append(("copen_black", bx(-w / 2 + 0.01, w / 2 - 0.01, ch, h - 0.02, zb + 0.01, tz0)))
        # 機頭：往前凸出蓋住出水區
        hf = self.head_front
        out.append(("copen_black", bx(-w / 2 + 0.01, w / 2 - 0.01, self.head_y0, h - 0.02, tz0, hf)))
        out.append(("copenDisp_top", bx(-w / 2 + 0.005, w / 2 - 0.005, h - 0.02, h, zb + 0.005, hf + 0.005)))
        # 出水口：三支（冰藍、溫白、熱紅），銀色管＋顏色環
        for x, col in ((-0.085, "copenDisp_blue"), (0.0, "copenDisp_white"), (0.085, "copenDisp_red")):
            out.append(("copenDisp_metal", cylinder([x, self.head_y0, hf - 0.06], [x, self.head_y0 - 0.045, hf - 0.06], 0.011, 10)))
            out.append((col, cylinder([x, self.head_y0 - 0.002, hf - 0.06], [x, self.head_y0 - 0.012, hf - 0.06], 0.016, 10)))
        # 出水區背板的紅色警告貼紙（小心燙口）
        out.append(("copenDisp_red", bx(-0.07, 0.07, ch + 0.07, ch + 0.15, tz0, tz0 + 0.003)))
        out.append(("copenDisp_white", bx(-0.05, 0.05, ch + 0.09, ch + 0.11, tz0 + 0.003, tz0 + 0.005)))
        # 機頭正面：按鍵列（藍、白、紅）＋上方面板（彩色標示、小螢幕）
        fz = hf
        for x, col in ((-0.085, "copenDisp_blue"), (0.0, "copenDisp_white"), (0.085, "copenDisp_red")):
            out.append((col, bx(x - 0.03, x + 0.03, self.head_y0 + 0.05, self.head_y0 + 0.09, fz, fz + 0.008)))
            out.append(("copenDisp_seam", bx(x - 0.022, x + 0.022, self.head_y0 + 0.11, self.head_y0 + 0.118, fz, fz + 0.004)))
        py0 = self.head_y0 + 0.15
        out.append(("copenDisp_panel", bx(-w / 2 + 0.03, w / 2 - 0.03, py0, h - 0.05, fz, fz + 0.004)))
        out.append(("copenDisp_pink", bx(0.02, w / 2 - 0.045, py0 + 0.03, h - 0.08, fz + 0.004, fz + 0.007)))
        out.append(("copenDisp_blue", bx(-w / 2 + 0.045, -0.02, py0 + 0.03, py0 + 0.10, fz + 0.004, fz + 0.007)))
        out.append(("lamp_glow", bx(-w / 2 + 0.045, -0.02, py0 + 0.12, h - 0.08, fz + 0.004, fz + 0.007)))
        return out


# 吊燈：不讓擬合移動或刪掉
CorrOpenConeLamp.no_fit = True
