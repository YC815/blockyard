"""茶水間的檯面與設備：彎吧台（含後側水槽工作檯）、窗邊 L 形檯面、高腳椅、小冰箱＋微波爐、小烤箱、窗台吧檯板、
飲水機、放花的木箱、黃色平板推車＋藍色籃、藍色垃圾桶、黑色錐形吊燈、雲朵吊燈。
原點在物件正下方地面、正面朝 +z、單位公尺。材質名都以 teaBar 開頭（顏色寫在片段 colors）。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh
from shapely.geometry import Point, Polygon

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def bx(x0, x1, y0, y1, z0, z1) -> trimesh.Trimesh:
    """用範圍寫的長方體。"""
    return box([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], [x1 - x0, y1 - y0, z1 - z0])


def prism(poly_xz, y0: float, y1: float) -> trimesh.Trimesh:
    """俯視輪廓（x, z）往上擠出 y0–y1。"""
    p = Polygon(poly_xz).buffer(0)
    m = trimesh.creation.extrude_polygon(p, y1 - y0)
    m.apply_transform(np.array([[1, 0, 0, 0], [0, 0, 1, y0], [0, 1, 0, 0], [0, 0, 0, 1]], float))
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


def chaikin(pts, n: int = 3) -> np.ndarray:
    """折線圓滑（頭尾不動）。"""
    p = np.asarray(pts, float)
    for _ in range(n):
        q = [p[0]]
        for a, b in zip(p[:-1], p[1:]):
            q += [0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b]
        q.append(p[-1])
        p = np.array(q)
    return p


def normals(p) -> np.ndarray:
    """折線每點往「外」（行進方向的右手邊，＝吧台的座位側）的單位法向量。"""
    t = np.gradient(p, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    return np.stack([-t[:, 1], t[:, 0]], 1)


def strip(p, n, a, b) -> np.ndarray:
    """沿折線 p、法向量 n，從偏移 a 到 b 的帶狀輪廓（a、b 可以是每點各自的值）。"""
    a = np.broadcast_to(np.asarray(a, float), (len(p),))[:, None]
    b = np.broadcast_to(np.asarray(b, float), (len(p),))[:, None]
    return np.vstack([p + n * a, (p + n * b)[::-1]])


# 房間座標量的輪廓（scanbox／自寫切片，離地 0.3–0.6 m 的板面線）。吧台模型原點放在 (u, v) = (11.0, −0.8)、rot 0：本地 x = u − 11、z = v + 0.8。
BAR_O = (11.0, -0.8)
BAR_FRONT = [(8.83, -1.62), (8.86, -1.5), (8.90, -1.4), (8.95, -1.3), (9.01, -1.2), (9.07, -1.1), (9.15, -1.0), (9.25, -0.9),
             (9.36, -0.8), (9.50, -0.70), (9.65, -0.63), (9.80, -0.575), (10.0, -0.54), (10.2, -0.51), (10.5, -0.50), (12.97, -0.50)]
BAR_BACK = [(9.58, -1.62), (9.61, -1.5), (9.67, -1.4), (9.76, -1.3), (9.85, -1.2), (9.97, -1.12), (10.2, -1.063), (10.4, -1.025),
            (11.0, -0.995), (11.6, -0.96), (12.0, -0.915), (12.4, -0.88), (12.97, -0.865)]


def _local(pts) -> np.ndarray:
    return np.asarray(pts, float) - BAR_O


@dataclass
class TeaBarCounter:
    """彎吧台：座位側是琥珀色木紋直條側板＋白色踢腳，頂上一片往座位側懸出 35 cm 的淺木紋高檯面（1.10 m），
    高檯面後面立一道白木紋擋板，再往後是低一階的工作檯（0.85 m，淺灰木紋門片下櫃，東端嵌不鏽鋼水槽、
    下面開放格放藍色烘碗機）；西端往北彎成弧形，頭上座位側外角收成圓鼓（側板包過去），朝後通道那面是平的木紋門片
    （照片 #1440、#2880、#4800、#4400、#2916、#4032、#3850、#4100）。
    輪廓照掃描切片描（BAR_FRONT／BAR_BACK），模型原點 (u, v) = (11.0, −0.8)、rot 0。
    高度都扣掉當地地板：這段掃描地板南低北高（座位側 +0.03～0.07、吧台後 +0.12～0.15），量到的高檯面 1.18、工作檯 0.93 換成實高 1.10、0.85。"""

    top_h: float = 1.10
    top_t: float = 0.05
    work_h: float = 0.85
    overhang: float = 0.35  # 高檯面往座位側懸出（直段）
    overhang_w: float = 0.24  # 西端（彎段頭）懸出
    upstand: float = 0.07  # 擋板厚（高檯面往工作檯那側多出的部分）
    end_r: float = 0.12  # 西端座位側外角的圓鼓半徑（再大側板會縮到藍牌後面太遠，照片牌子貼著側板）

    def parts(self) -> list[Part]:
        F = chaikin(_local(BAR_FRONT), 3)
        B = chaikin(_local(BAR_BACK), 3)
        nF, nB = normals(F), normals(B)
        out: list[Part] = []
        # 西端：北面（朝後通道）是平的木紋門片，座位側那個外角收成半徑 end_r 的圓鼓（照片 #4400、#4800、#4320、#2916）
        z0 = F[0, 1]  # 掃描側板頭、背面頭都在 v −1.62
        Fc = F[F[:, 1] >= z0 + self.end_r]
        cx, cz = Fc[0, 0] + self.end_r, Fc[0, 1]
        th = np.linspace(np.pi, np.pi / 2, 9)
        A = np.stack([cx + self.end_r * np.cos(th), cz - self.end_r * np.sin(th)], 1)  # 從側板往北轉到朝東
        body = np.vstack([A[::-1], Fc[1:], B[::-1]])  # 北面（B 頭回到 A 尾）是平的
        out.append(("teaBar_cab", prism(body, 0.0, self.work_h - 0.03)))
        out.append(("teaBar_top", prism(Polygon(body).buffer(0.015, join_style=2).exterior.coords[:-1], self.work_h - 0.03, self.work_h)))
        # 座位側：琥珀色側板＋白色踢腳，連西端圓鼓一起包
        C = np.vstack([A[::-1], Fc[1:]])
        nC = normals(C)
        out.append(("teaBar_kick", prism(strip(C, nC, 0.0, 0.022), 0.0, 0.07)))
        out.append(("teaBar_amber", prism(strip(C, nC, 0.0, 0.02), 0.07, self.top_h - self.top_t)))
        # 擋板（工作檯面到高檯面底）
        out.append(("teaBar_top", prism(strip(Fc, normals(Fc), -self.upstand, 0.0), self.work_h, self.top_h - self.top_t)))
        # 高檯面：沿整條側板線（到 v −1.62，掃描高檯面北緣 −1.68），彎段頭懸出較少、到 u = 10 變成直段的懸出；外角倒圓
        u = F[:, 0] + BAR_O[0]
        k = np.clip((u - 8.83) / (10.0 - 8.83), 0, 1)
        oh = self.overhang_w + (self.overhang - self.overhang_w) * k
        top = Polygon(strip(F, nF, -self.upstand, oh)).buffer(0).buffer(-0.06).buffer(0.06)
        if top.geom_type == "MultiPolygon":  # 倒角時邊緣剝下來的碎片不要
            top = max(top.geoms, key=lambda g: g.area)
        out.append(("teaBar_top", prism(np.array(top.exterior.coords[:-1]), self.top_h - self.top_t, self.top_h)))
        # 後側門片縫：沿背面每 ~0.5 m 一道（烘碗機開口那段不畫）
        seg = np.linalg.norm(np.diff(B, axis=0), axis=1)
        s = np.concatenate([[0], np.cumsum(seg)])
        for d in np.arange(0.45, s[-1] - 0.1, 0.5):
            i = min(np.searchsorted(s, d), len(B) - 1)
            p, nn = B[i], nB[i]
            if 11.80 - BAR_O[0] < p[0] < 12.44 - BAR_O[0]:
                continue
            c = p - nn * 0.004
            yaw = np.arctan2(nn[0], nn[1])  # 方塊本地 z 對齊法向量
            out.append(("teaBar_seam", box([c[0], 0.08 + (self.work_h - 0.11) / 2, c[1]], [0.008, self.work_h - 0.11, 0.01], yaw)))
        # 後側踢腳（深色、內縮）
        out.append(("teaBar_seam", prism(strip(B, nB, 0.0, 0.03), 0.0, 0.06)))
        # 烘碗機：u 11.85–12.35 背面開放格裡，藍色機身＋上緣不鏽鋼面板
        zb = np.interp(12.1 - BAR_O[0], B[:, 0], B[:, 1])
        out.append(("teaBar_steril", bx(11.84 - 11, 12.40 - 11, 0.08, 0.84, zb - 0.01, zb + 0.32)))
        out.append(("teaBar_steel", bx(11.84 - 11, 12.40 - 11, 0.72, 0.84, zb - 0.015, zb - 0.005)))
        out.append(("teaBar_label", bx(11.98 - 11, 12.26 - 11, 0.40, 0.62, zb - 0.014, zb - 0.01)))
        out.append(("teaBar_handle", bx(11.87 - 11, 11.90 - 11, 0.25, 0.55, zb - 0.03, zb - 0.01)))
        # 水槽：u 12.43–12.90、工作檯中間；不鏽鋼框＋深一點的槽底色，東側鵝頸龍頭
        x0, x1 = 12.43 - 11, 12.90 - 11
        za = np.interp(12.66 - 11, B[:, 0], B[:, 1]) + 0.03
        zf = np.interp(12.66 - 11, F[:, 0], F[:, 1]) - self.upstand - 0.03
        h = self.work_h
        out.append(("teaBar_steel", bx(x0, x1, h, h + 0.006, za, zf)))
        out.append(("teaBar_sinkin", bx(x0 + 0.035, x1 - 0.035, h + 0.006, h + 0.008, za + 0.035, zf - 0.035)))
        fx, fz = 12.94 - 11, (za + zf) / 2 + 0.02
        out.append(("teaBar_steel", cylinder([fx, h, fz], [fx, h + 0.30, fz], 0.014, 10)))
        out.append(("teaBar_steel", cylinder([fx, h + 0.30, fz], [fx - 0.17, h + 0.30, fz], 0.011, 8)))
        out.append(("teaBar_steel", cylinder([fx - 0.17, h + 0.30, fz], [fx - 0.17, h + 0.22, fz], 0.011, 8)))
        return out


@dataclass
class TeaBarSideCounter:
    """窗邊檯面：吧台工作檯東端轉 90° 沿窗牆往北的一段下櫃（淺灰木紋兩扇門，照片 #4140、#3456），
    檯面跟工作檯同高；上面放兩個白色回收籃（照片 #1464、#4140）。沿 x 長 length、正面朝 +z。"""

    length: float = 1.35
    depth: float = 0.58
    height: float = 0.85
    crates: bool = True

    def parts(self) -> list[Part]:
        L, d, h = self.length, self.depth, self.height
        out: list[Part] = [("teaBar_cab", bx(-L / 2, L / 2, 0.06, h - 0.03, -d / 2, d / 2 - 0.02)),
                           ("teaBar_seam", bx(-L / 2, L / 2, 0.0, 0.06, -d / 2, d / 2 - 0.06)),
                           ("teaBar_top", bx(-L / 2, L / 2, h - 0.03, h, -d / 2, d / 2 + 0.01))]
        # 正面看得到的是北段（本地 x < 0.3，南段藏在吧台尾後面）：兩扇門＋門縫
        for x in (-L / 2 + 0.01, -L / 2 + 0.49, -L / 2 + 0.97):
            out.append(("teaBar_seam", bx(x - 0.004, x + 0.004, 0.08, h - 0.05, d / 2 - 0.02, d / 2 - 0.012)))
        if self.crates:
            for x in (-L / 2 + 0.24, -L / 2 + 0.64):
                out.append(("teaBar_crate", bx(x - 0.19, x + 0.19, h, h + 0.24, -0.18, 0.16)))
                out.append(("teaBar_crate", bx(x - 0.19, x + 0.19, h + 0.24, h + 0.30, -0.18, -0.02)))
        return out


@dataclass
class TeaBarStool:
    """茶水間高腳椅：淺棕色仿皮一體座面，椅背往上包成碗形（照片 #1440、#2688、#4800），
    四支黑色細腳往外斜、前面與兩側有踏腳橫桿。scan 座面 0.74、椅背頂 1.02，扣當地地板（+0.04）→ 0.70、0.97。正面（坐的人面向）朝 +z。"""

    seat_h: float = 0.70
    width: float = 0.44
    depth: float = 0.44
    back_top: float = 0.97

    def parts(self) -> list[Part]:
        sh, w, d = self.seat_h, self.width, self.depth
        out: list[Part] = [("teaBar_stoolSeat", box([0, sh - 0.035, 0.01], [w, 0.07, d - 0.02]))]
        # 椅背：五片沿弧排的薄板（兩側往前包成碗形），往後仰
        bh = self.back_top - sh + 0.04
        R = w / 2
        for k in np.linspace(-1, 1, 5):
            ang = k * 0.75
            x, z = np.sin(ang) * R * 0.95, -np.cos(ang) * R * 0.95 + R * 0.95 - d / 2 + 0.02
            hk = bh * (1 - 0.12 * abs(k))
            m = box([0, hk / 2, 0], [w / 4.0, hk, 0.035])
            T = trimesh.transformations.rotation_matrix(-0.22, [1, 0, 0])
            T = trimesh.transformations.rotation_matrix(-ang, [0, 1, 0]) @ T
            T[:3, 3] = [x, sh - 0.05, z]
            m.apply_transform(T)
            out.append(("teaBar_stoolSeat", m))
        tops, feet = [], []
        for sx in (-1, 1):
            for sz in (-1, 1):
                top = np.array([sx * (w / 2 - 0.06), sh - 0.07, sz * (d / 2 - 0.06)])
                foot = np.array([sx * (w / 2 + 0.03), 0.0, sz * (d / 2 + 0.03)])
                out.append(("black_metal", cylinder(top, foot, 0.011, 8)))
                tops.append(top); feet.append(top + (foot - top) * 0.62)
        fl, fr_, bl, br = feet[1], feet[3], feet[0], feet[2]  # (sx, sz)：(-1,1)、(1,1)、(-1,-1)、(1,-1)
        for a, b in ((fl, fr_), (fl, bl), (fr_, br)):
            out.append(("black_metal", cylinder(a, b, 0.009, 6)))
        return out


@dataclass
class TeaBarFridge:
    """小冰箱＋微波爐：白色小冰箱（上面一道冷凍庫門縫、側邊把手），上面放米黃色微波爐（左邊深色玻璃窗、右邊兩顆旋鈕）
    （照片 #1464、#2688、#2748）。scan 正面線 u 13.08、冰箱 0.47×0.47、微波爐頂 1.05，扣當地地板（+0.05）→ 冰箱高 0.73、微波爐頂 1.00。正面朝 +z。"""

    width: float = 0.47
    depth: float = 0.47
    height: float = 0.73

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        out: list[Part] = [("teaBar_fridge", bx(-w / 2, w / 2, 0.02, h, -d / 2, d / 2)),
                           ("black_metal", bx(-w / 2 + 0.02, w / 2 - 0.02, 0.0, 0.02, -d / 2 + 0.03, d / 2 - 0.05)),
                           ("teaBar_seam", bx(-w / 2 + 0.01, w / 2 - 0.01, h - 0.20, h - 0.193, d / 2, d / 2 + 0.003)),
                           ("teaBar_knob", bx(w / 2 - 0.05, w / 2 - 0.03, h - 0.45, h - 0.25, d / 2, d / 2 + 0.02))]
        mw, md, mh = 0.45, 0.34, 0.27
        z0 = d / 2 - md
        out += [("teaBar_mwBody", bx(-mw / 2, mw / 2, h, h + mh, z0, d / 2)),
                ("teaBar_mwWin", bx(-mw / 2 + 0.03, mw / 2 - 0.13, h + 0.04, h + mh - 0.04, d / 2, d / 2 + 0.004))]
        for y in (h + 0.18, h + 0.09):
            out.append(("teaBar_knob", cylinder([mw / 2 - 0.065, y, d / 2], [mw / 2 - 0.065, y, d / 2 + 0.018], 0.022, 12)))
        return out


@dataclass
class TeaBarOven:
    """小烤箱：黑色方盒（正面深色玻璃門、右側控制面板），上面蓋一條藍色抹布（照片 #1464、#2688、#3650）。放在窗邊檯面上（底 0.85）。正面朝 +z。"""

    width: float = 0.46
    depth: float = 0.36
    height: float = 0.30
    y0: float = 0.85

    def parts(self) -> list[Part]:
        w, d, h, y = self.width, self.depth, self.height, self.y0
        return [("teaBar_ovenBody", bx(-w / 2, w / 2, y + 0.02, y + h, -d / 2, d / 2)),
                ("black_metal", bx(-w / 2 + 0.02, w / 2 - 0.02, y, y + 0.02, -d / 2 + 0.02, d / 2 - 0.02)),
                ("teaBar_ovenGlass", bx(-w / 2 + 0.03, w / 2 - 0.12, y + 0.05, y + h - 0.05, d / 2, d / 2 + 0.004)),
                ("teaBar_cloth", bx(-w / 2 + 0.03, w / 2 + 0.01, y + h, y + h + 0.012, -d / 2 - 0.01, d / 2 + 0.01)),
                ("teaBar_cloth", bx(-w / 2 + 0.03, w / 2 + 0.01, y + h - 0.08, y + h, d / 2 + 0.002, d / 2 + 0.012))]


@dataclass
class TeaBarLedge:
    """窗台吧檯板：貼窗牆的一片淺木紋板（頂 1.0 m、深 0.38），靠冰箱那端圓角，下面兩支深棕色 L 形托架（照片 #1464、#2688、#1512）。
    沿 x 長 length，靠牆側 −z、正面朝 +z。"""

    length: float = 1.30
    depth: float = 0.38
    height: float = 0.97

    def parts(self) -> list[Part]:
        L, d, h = self.length, self.depth, self.height
        r = 0.16
        p = Polygon([(-L / 2, -d / 2), (L / 2, -d / 2), (L / 2, d / 2), (-L / 2, d / 2)])
        # 靠冰箱那端（本地 −x）的外角（+z）切圓
        cut = Polygon([(-L / 2 - 0.01, d / 2 - r), (-L / 2 - 0.01, d / 2 + 0.01), (-L / 2 + r, d / 2 + 0.01), (-L / 2 + r, d / 2 - r)]).difference(
            Point(-L / 2 + r, d / 2 - r).buffer(r, 16))
        top = p.difference(cut)
        out: list[Part] = [("teaBar_top", prism(np.array(top.exterior.coords[:-1]), h - 0.035, h))]
        for x in (-L / 2 + 0.30, L / 2 - 0.30):
            out.append(("teaBar_bracket", bx(x - 0.012, x + 0.012, h - 0.30, h - 0.035, -d / 2, -d / 2 + 0.025)))
            out.append(("teaBar_bracket", bx(x - 0.012, x + 0.012, h - 0.06, h - 0.035, -d / 2, d / 2 - 0.08)))
        return out


@dataclass
class TeaBarDispenser:
    """飲水機：深灰色直立機身。下段櫃身正面最凸（0–0.92 m），頂上不鏽鋼接水盤；中段出水口內凹 14 cm（0.92–1.25 m）；
    上段面板內縮 10 cm，有粉紅數字螢幕、紅框警告貼紙、綠色說明貼紙（照片 #396、#4824）。
    u = 6.5 剖面量正面輪廓（櫃身正面 v 0.0、接水盤 0.92、凹槽到 1.25、頂 1.50；當地地板 +0.08，實高 1.42），寬用 #396 正面四角打到正面平面量 0.52～0.56。正面朝 +z。"""

    width: float = 0.54
    depth: float = 0.45
    height: float = 1.42

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        zf = d / 2
        k = h / 1.50  # 下面的高度照掃描剖面寫（頂 1.50），整體依實高縮
        return [(m, g.apply_scale([1, k, 1])) for m, g in self._parts(w, d, 1.50, zf)]

    @staticmethod
    def _parts(w, d, h, zf) -> list[Part]:
        return [("teaBar_disp", bx(-w / 2, w / 2, 0.0, 0.92, -d / 2, zf)),
                ("teaBar_dispDark", bx(-w / 2 + 0.03, w / 2 - 0.03, 0.06, 0.86, zf, zf + 0.004)),
                ("teaBar_steel", bx(-w / 2 + 0.02, w / 2 - 0.02, 0.92, 0.94, zf - 0.16, zf)),
                ("teaBar_dispDark", bx(-w / 2, w / 2, 0.92, 1.25, -d / 2, zf - 0.14)),
                ("teaBar_disp", bx(-w / 2, -w / 2 + 0.03, 0.92, 1.25, zf - 0.14, zf - 0.04)),
                ("teaBar_disp", bx(w / 2 - 0.03, w / 2, 0.92, 1.25, zf - 0.14, zf - 0.04)),
                ("teaBar_steel", cylinder([-0.06, 1.25, zf - 0.11], [-0.06, 1.17, zf - 0.11], 0.012, 8)),
                ("teaBar_steel", cylinder([0.06, 1.25, zf - 0.11], [0.06, 1.17, zf - 0.11], 0.012, 8)),
                ("teaBar_disp", bx(-w / 2, w / 2, 1.25, h, -d / 2, zf - 0.10)),
                ("lamp_glow", bx(-0.06, 0.04, 1.36, 1.43, zf - 0.10, zf - 0.096)),
                ("teaBar_sticker", bx(-0.10, 0.10, 1.04, 1.12, zf - 0.14, zf - 0.135)),
                ("teaBar_label", bx(0.10, 0.22, 1.32, 1.46, zf - 0.10, zf - 0.095))]


@dataclass
class TeaBarPlinth:
    """放花的木箱：淺木紋方箱（側面一片百葉通風口），上面一瓶粉紅色假花（照片 #396、#432、#4824）。scan u 7.2–8.0、頂 0.98（當地地板 +0.10 → 實高 0.88）。正面朝 +z。"""

    width: float = 0.80
    depth: float = 0.50
    height: float = 0.88

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        out: list[Part] = [("teaBar_plinth", bx(-w / 2, w / 2, 0.0, h, -d / 2, d / 2)),
                           ("teaBar_seam", bx(w / 2, w / 2 + 0.004, 0.15, 0.55, -0.10, 0.10)),
                           ("glass", cylinder([0, h, 0], [0, h + 0.18, 0], 0.05, 12))]
        rng = np.random.default_rng(3)
        for _ in range(9):
            c = np.array([rng.uniform(-0.18, 0.18), h + rng.uniform(0.25, 0.45), rng.uniform(-0.14, 0.14)])
            out.append(("teaBar_flower", trimesh.creation.icosphere(1, radius=rng.uniform(0.06, 0.09)).apply_translation(c)))
            out.append(("teaBar_stem", cylinder([0, h + 0.15, 0], c, 0.004, 4)))
        return out


@dataclass
class TeaBarCart:
    """黃色平板推車＋藍色塑膠籃：黃色平板（四顆黑輪）上放一個裝紙箱的藍色鏤空籃（照片 #1464、#2748、#1560）。
    scan 平板頂 0.20、籃頂 0.50，範圍 0.60×0.90（籃放南段，北端露出平板）。沿 x 長 length、正面朝 +z。"""

    length: float = 0.90
    width: float = 0.60

    def parts(self) -> list[Part]:
        L, w = self.length, self.width
        out: list[Part] = [("teaBar_dolly", bx(-L / 2, L / 2, 0.13, 0.19, -w / 2, w / 2))]
        for sx in (-1, 1):
            for sz in (-1, 1):
                x, z = sx * (L / 2 - 0.08), sz * (w / 2 - 0.08)
                out.append(("black_metal", cylinder([x - 0.015, 0.05, z], [x + 0.015, 0.05, z], 0.05, 10)))
                out.append(("black_metal", bx(x - 0.03, x + 0.03, 0.08, 0.13, z - 0.03, z + 0.03)))
        cl, cw = 0.66, w - 0.06
        x0 = L / 2 - 0.02 - cl
        out.append(("teaBar_crateBlue", bx(x0, x0 + cl, 0.19, 0.22, -cw / 2, cw / 2)))
        for z in (-cw / 2, cw / 2 - 0.015):
            out.append(("teaBar_crateBlue", bx(x0, x0 + cl, 0.22, 0.50, z, z + 0.015)))
        for x in (x0, x0 + cl - 0.015):
            out.append(("teaBar_crateBlue", bx(x, x + 0.015, 0.22, 0.50, -cw / 2, cw / 2)))
        out.append(("teaBar_paper", bx(x0 + 0.05, x0 + cl - 0.1, 0.40, 0.56, -cw / 2 + 0.05, cw / 2 - 0.08)))
        return out


@dataclass
class TeaBarBin:
    """藍色圓形垃圾桶（有蓋，兩側提把）：照片 #1752、#2184。scan 半徑 0.21、高 0.60（當地地板 +0.05 → 0.55）。"""

    radius: float = 0.21
    height: float = 0.55

    def parts(self) -> list[Part]:
        r, h = self.radius, self.height
        out: list[Part] = [("teaBar_bin", revolve([(0, 0), (r * 0.85, 0), (r, h - 0.05), (r + 0.015, h - 0.05), (r + 0.015, h - 0.02),
                                                    (r * 0.6, h), (0, h + 0.01)], 24))]
        for sx in (-1, 1):
            out.append(("teaBar_bin", bx(sx * r - 0.02, sx * r + 0.02, h - 0.12, h - 0.07, -0.05, 0.05)))
        return out


@dataclass
class TeaBarRoundTable:
    """南區小圓桌：木紋圓桌面（深色封邊），黑色單柱、黑色圓盤底座（照片 #2052、#2184）。scan 桌面 0.80、直徑 0.64（當地地板 +0.04 → 實高 0.76）。"""

    radius: float = 0.32
    height: float = 0.76

    def parts(self) -> list[Part]:
        r, h = self.radius, self.height
        return [("teaBar_tableTop", revolve([(0, h - 0.028), (r - 0.01, h - 0.028), (r - 0.01, h), (0, h)], 40)),
                ("teaBar_tableEdge", ring(r - 0.012, r, h - 0.03, h - 0.002, 40)),
                ("black_metal", cylinder([0, 0.03, 0], [0, h - 0.03, 0], 0.035, 16)),
                ("black_metal", revolve([(0, 0), (0.22, 0), (0.23, 0.01), (0.20, 0.03), (0, 0.035)], 32))]


@dataclass
class TeaBarYellowChair:
    """黃色塑膠椅：一體成型的淺黃色殼（座面＋往後仰、兩側微包的椅背，背上一道提把槽），灰色金屬管雪橇腳（照片 #2052、#2184）。
    scan 座面 ~0.45、椅背頂 ~0.85、寬 0.48。正面（坐的人面向）朝 +z。"""

    seat_h: float = 0.43
    width: float = 0.48
    depth: float = 0.48
    back_top: float = 0.83

    def parts(self) -> list[Part]:
        sh, w, d = self.seat_h, self.width, self.depth
        out: list[Part] = [("teaBar_yellow", box([0, sh - 0.015, 0.01], [w, 0.03, d - 0.04]))]
        bh = self.back_top - sh + 0.02
        for k in np.linspace(-1, 1, 5):
            ang = k * 0.35
            x = np.sin(ang) * w * 0.55
            z = -d / 2 + 0.03 + (1 - np.cos(ang)) * w * 0.55
            m = box([0, bh / 2, 0], [w / 4.6, bh, 0.025])
            T = trimesh.transformations.rotation_matrix(-0.18, [1, 0, 0])
            T = trimesh.transformations.rotation_matrix(-ang, [0, 1, 0]) @ T
            T[:3, 3] = [x, sh - 0.02, z]
            m.apply_transform(T)
            out.append(("teaBar_yellow", m))
        for sx in (-1, 1):  # 雪橇腳：前腳斜下、地上一段、後腳斜上到座面後緣
            x = sx * (w / 2 - 0.04)
            a, b = np.array([x, sh - 0.03, d / 2 - 0.06]), np.array([x, 0.01, d / 2 - 0.02])
            c, e = np.array([x, 0.01, -d / 2 + 0.02]), np.array([x, sh - 0.03, -d / 2 + 0.08])
            for p0, p1 in ((a, b), (b, c), (c, e), (e, a)):
                out.append(("teaBar_chrome", cylinder(p0, p1, 0.011, 8)))
        return out


@dataclass
class TeaBarJanitorCart:
    """清潔推車：黑色塑膠車架（三層：底層放橘色水管捲、中層、頂層放橘色水桶＋藍色桶口），北側一個黑色推把框，
    車上插幾支拖把（紫色頭）（照片 #912、#1020、#1044、#576）。scan 車身 u 8.3–8.85、v 2.0–2.45，頂 1.0，水桶頂 1.25（當地地板 +0.1 → 車高 0.90）。正面朝 +z。"""

    width: float = 0.55
    depth: float = 0.45
    height: float = 0.90

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        K = "teaBar_cartBlack"
        out: list[Part] = []
        for sx in (-1, 1):
            for sz in (-1, 1):
                x, z = sx * (w / 2 - 0.015), sz * (d / 2 - 0.015)
                out.append((K, bx(x - 0.015, x + 0.015, 0.05, h, z - 0.015, z + 0.015)))
                out.append(("black_metal", cylinder([sx * (w / 2 - 0.04), 0.04, sz * (d / 2 - 0.04) - 0.015], [sx * (w / 2 - 0.04), 0.04, sz * (d / 2 - 0.04) + 0.015], 0.04, 10)))
        for y in (0.10, 0.55, h - 0.03):
            out.append((K, bx(-w / 2, w / 2, y, y + 0.03, -d / 2, d / 2)))
        # 推把框（北側＝本地 −z）
        for y in (h - 0.04, h + 0.0):
            out.append((K, bx(-w / 2, w / 2, y, y + 0.03, -d / 2 - 0.25, -d / 2 - 0.22)))
        for sx in (-1, 1):
            out.append((K, bx(sx * w / 2 - 0.015, sx * w / 2 + 0.015, h - 0.04, h + 0.03, -d / 2 - 0.25, -d / 2)))
        out.append(("teaBar_orange", cylinder([0, 0.13, 0], [0, 0.13 + 0.15, 0], 0.15, 16)))  # 水管捲
        out.append(("teaBar_orange", revolve([(0, h), (0.13, h), (0.16, h + 0.22), (0.15, h + 0.22), (0.12, h + 0.01), (0, h + 0.01)], 20)
                    .apply_translation([0.08, 0, 0.02])))
        out.append(("teaBar_crateBlue", ring(0.15, 0.17, h + 0.19, h + 0.24, 20).apply_translation([0.08, 0, 0.02])))
        for x, z in ((-0.18, 0.12), (-0.10, 0.18), (0.20, -0.15)):  # 拖把：桿子＋紫色拖把頭（頭朝下插在車邊）
            out.append(("teaBar_chrome", cylinder([x, 0.12, z], [x + 0.02, 1.50, z - 0.03], 0.012, 6)))
            out.append(("teaBar_purple", cylinder([x, 0.05, z], [x, 0.17, z], 0.06, 10)))
        return out


@dataclass
class TeaBarMopBucket:
    """旋轉拖把桶：灰色橢圓桶、白色脫水籃（照片 #1044、#912）。height：桶高（疊兩個就高）。"""

    height: float = 0.26

    def parts(self) -> list[Part]:
        h = self.height
        tub = revolve([(0, 0), (0.15, 0), (0.18, h), (0.17, h), (0.14, 0.02), (0, 0.02)], 24)
        tub.apply_scale([1.35, 1, 1])
        return [("teaBar_bucket", tub),
                ("teaBar_crate", cylinder([0.10, h - 0.10, 0], [0.10, h - 0.01, 0], 0.11, 16)),
                ("teaBar_bucket", cylinder([-0.17, h, 0], [-0.17, h + 0.04, 0], 0.015, 6))]


@dataclass
class TeaBarBroomRow:
    """站立式掃具一排：幾組長柄畚箕（灰色，一支紅色）各夾一支掃把，立在清潔推車北側（照片 #576、#912、#1020）。沿 x 排、畚箕口朝 +z。"""

    length: float = 0.60
    count: int = 5

    def parts(self) -> list[Part]:
        out: list[Part] = []
        for i, x in enumerate(np.linspace(-self.length / 2 + 0.06, self.length / 2 - 0.06, self.count)):
            m = "teaBar_panRed" if i == 1 else "teaBar_pan"
            pan = box([0, 0.12, 0], [0.24, 0.24, 0.02])
            pan.apply_transform(trimesh.transformations.rotation_matrix(0.35, [1, 0, 0]))
            pan.apply_translation([x, 0, 0.05])
            out.append((m, pan))
            out.append((m, bx(x - 0.12, x + 0.12, 0.0, 0.02, 0.05, 0.20)))
            out.append(("teaBar_chrome", cylinder([x, 0.2, 0.0], [x, 0.95, -0.03], 0.011, 6)))
            out.append(("teaBar_chrome", cylinder([x + 0.03, 0.08, -0.04], [x + 0.03, 1.15, -0.07], 0.011, 6)))
            out.append(("teaBar_cartBlack", bx(x - 0.09 + 0.03, x + 0.09 + 0.03, 0.02, 0.10, -0.06, -0.03)))
        return out


@dataclass
class TeaBarWireCart:
    """不鏽鋼折疊線籃推車：銀色鋼線框（籃框收合成薄薄一片）、四顆小輪、橘色把手（照片 #1728、#1752）。正面朝 +z。"""

    width: float = 0.45
    depth: float = 0.30
    height: float = 1.00

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        out: list[Part] = []
        for sx in (-1, 1):
            out.append(("teaBar_chrome", cylinder([sx * w / 2, 0.08, d / 2], [sx * w / 2, h, -d / 2 + 0.05], 0.008, 6)))
            out.append(("teaBar_chrome", cylinder([sx * w / 2, 0.08, -d / 2], [sx * w / 2, 0.75, d / 2 - 0.05], 0.008, 6)))
            for sz in (-1, 1):
                out.append(("black_metal", cylinder([sx * w / 2 - 0.01, 0.035, sz * d / 2], [sx * w / 2 + 0.01, 0.035, sz * d / 2], 0.035, 8)))
        for y in np.linspace(0.15, 0.70, 6):
            z = d / 2 - (y - 0.08) / (h - 0.08) * (d - 0.05)
            out.append(("teaBar_chrome", cylinder([-w / 2, y, z], [w / 2, y, z], 0.005, 4)))
        out.append(("teaBar_orange", cylinder([-w / 2 - 0.03, h, -d / 2 + 0.05], [w / 2 + 0.03, h, -d / 2 + 0.05], 0.018, 10)))
        return out


@dataclass
class TeaBarHandTruck:
    """黑色兩輪手推車：黑色方管車架斜靠窗牆、底下一片鐵托板、兩顆黑輪、頂上 U 形把手（照片 #1728、#1560）。正面（托板那側）朝 +z。"""

    width: float = 0.42
    height: float = 1.15

    def parts(self) -> list[Part]:
        w, h = self.width, self.height
        lean = 0.18  # 頂端往牆（−z）靠
        out: list[Part] = []
        for sx in (-1, 1):
            out.append(("black_metal", cylinder([sx * w / 2, 0.08, 0.05], [sx * w / 2, h, 0.05 - lean], 0.015, 8)))
            out.append(("black_metal", cylinder([sx * (w / 2 + 0.03), 0.09, -0.02], [sx * (w / 2 + 0.08), 0.09, -0.02], 0.09, 12)))
        for t in (0.3, 0.6, 0.95):
            out.append(("black_metal", cylinder([-w / 2, 0.08 + t * (h - 0.08), 0.05 - lean * t], [w / 2, 0.08 + t * (h - 0.08), 0.05 - lean * t], 0.01, 6)))
        out.append(("black_metal", bx(-w / 2, w / 2, 0.0, 0.015, 0.05, 0.25)))
        return out


@dataclass
class TeaBarLadder:
    """藍色折梯（收合）：兩支藍色鋁框、四階黑色踏板、頂上黑色握把，斜靠在飲水機後面的凹槽牆上（照片 #396、#4824、#432）。
    剖面量腳在 v 0.47、頂 1.88（當地地板 +0.08 → 實高 1.80）靠到 v 0.70，寬 0.34。正面朝 +z，頂往 −z 靠。"""

    width: float = 0.34
    height: float = 1.80
    lean: float = 0.23

    def parts(self) -> list[Part]:
        w, h, L = self.width, self.height, self.lean
        out: list[Part] = []
        for sx in (-1, 1):
            x = sx * w / 2
            out.append(("teaBar_ladder", cylinder([x, 0.0, 0.0], [x, h, -L], 0.022, 6)))  # 前框
            out.append(("teaBar_ladder", cylinder([x, 0.0, -0.10], [x, h - 0.12, -L - 0.02], 0.018, 6)))  # 後腳（收合貼著前框）
            out.append(("black_metal", bx(x - 0.025, x + 0.025, 0.0, 0.03, -0.03, 0.03)))
        for t in (0.25, 0.40, 0.55, 0.70, 0.85):
            y, z = t * h, -L * t
            out.append(("teaBar_cartBlack", bx(-w / 2 + 0.02, w / 2 - 0.02, y - 0.015, y + 0.015, z - 0.10, z + 0.02)))
        out.append(("teaBar_cartBlack", bx(-w / 2, w / 2, h - 0.08, h + 0.02, -L - 0.03, -L + 0.03)))
        return out


@dataclass
class TeaBarConeLamp:
    """黑色錐形吊燈：細長黑色喇叭罩（上窄下寬），罩口內面金色，黑色吊線到天花板圓座（照片 #1356、#1260、#1440、#3650）。
    五盞沿吧台排，位置用多張照片三角定位，罩口離地約 1.80（扣當地地板 → 1.73）。原點在燈正下方地面。"""

    bottom: float = 1.73
    ceiling: float = 2.33

    def parts(self) -> list[Part]:
        b = self.bottom
        H = 0.44
        shade = revolve([(0.0, b + H), (0.026, b + H), (0.028, b + 0.30), (0.05, b + 0.18), (0.09, b + 0.06), (0.11, b),
                         (0.104, b), (0.046, b + 0.18), (0.0, b + 0.18)], 20)
        inner = revolve([(0.045, b + 0.175), (0.10, b + 0.012), (0.098, b + 0.012), (0.043, b + 0.175)], 20)
        return [("black_metal", shade), ("gold", inner),
                ("black_metal", cylinder([0, b + H, 0], [0, self.ceiling - 0.02, 0], 0.004, 6)),
                ("black_metal", cylinder([0, self.ceiling - 0.025, 0], [0, self.ceiling, 0], 0.05, 16))]


@dataclass
class TeaBarCloudLamp:
    """雲朵吊燈：一團白色棉花雲（好幾顆球疊成，約 0.45×0.4×0.3），白色細線吊到天花板圓座（照片 #960、#612、#456）。原點在雲正下方地面。"""

    bottom: float = 1.80
    ceiling: float = 2.55

    def parts(self) -> list[Part]:
        b = self.bottom
        out: list[Part] = []
        for c, r in (((0, 0.15, 0), 0.14), ((0.13, 0.12, 0.03), 0.11), ((-0.13, 0.12, -0.02), 0.11), ((0.05, 0.22, -0.06), 0.11),
                     ((-0.05, 0.10, 0.10), 0.10), ((0.06, 0.08, -0.10), 0.09), ((-0.08, 0.21, 0.06), 0.09)):
            out.append(("teaBar_cloud", trimesh.creation.icosphere(2, radius=r).apply_translation([c[0], b + c[1], c[2]])))
        out.append(("teaBar_cord", cylinder([0, b + 0.28, 0], [0, self.ceiling - 0.01, 0], 0.003, 6)))
        out.append(("teaBar_cord", cylinder([0, self.ceiling - 0.015, 0], [0, self.ceiling, 0], 0.05, 16)))
        return out


for _c in (TeaBarConeLamp, TeaBarCloudLamp):
    _c.no_fit = True
del _c
