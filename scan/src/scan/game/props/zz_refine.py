"""自主教室家具精修版（取代 furniture.py 的方塊造型，清單用 override_types 換類型）＋房間裡還沒做的東西（垃圾桶、投影機、冷氣、懸吊雲板）。
原點在物件正下方地面、正面朝 +z、單位公尺。曲面（殼椅、高腳椅殼、燈罩）用網格面＋厚度做，不是方塊。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


# ---------- 共用小工具 ----------

def frustum(p0, p1, r0: float, r1: float, sections: int = 12) -> trimesh.Trimesh:
    """p0（半徑 r0）到 p1（半徑 r1）的截錐：椅腳上粗下細。"""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    m = trimesh.creation.cylinder(radius=1.0, height=1.0, sections=sections)
    v = m.vertices.copy()
    top = v[:, 2] > 0
    v[:, :2] *= np.where(top, r1, r0)[:, None]
    m.vertices = v
    d = p1 - p0
    T = trimesh.geometry.align_vectors([0, 0, 1], d / np.linalg.norm(d))
    S = np.diag([1, 1, np.linalg.norm(d), 1])
    m.apply_transform(S)
    m.apply_transform(T)
    m.apply_translation((p0 + p1) / 2)
    return m


def lathe(profile, sections: int = 24) -> trimesh.Trimesh:
    """[(半徑, 高度)] 繞 Y 軸轉一圈（燈罩、球燈吊頸）。"""
    m = trimesh.creation.revolve(np.asarray(profile, float), sections=sections)
    m.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))  # revolve 繞 Z → 改成繞 Y
    return m


def panel_yz(z0: float, z1: float, y0: float, y1: float, thick: float, x: float = 0.0, r_front: float = 0.0, r_back: float = 0.0) -> trimesh.Trimesh:
    """隔板：在 y–z 平面的長方形（z0 < z1，z1 是前緣），上緣前角（＋後角）是圓弧，厚度沿 x。凸多邊形，用凸包擠出。"""
    pts = [(z0, y0), (z1, y0)]
    for zc, r, a0, a1 in ((z1 - r_front, r_front, 0.0, np.pi / 2), (z0 + r_back, r_back, np.pi / 2, np.pi)):
        if r > 0:
            for a in np.linspace(a0, a1, 10):
                pts.append((zc + r * np.cos(a), y1 - r + r * np.sin(a)))
        else:
            pts.append((zc, y1))
    P = np.array([[x + s * thick / 2, y, z] for z, y in pts for s in (-1, 1)])
    return trimesh.convex.convex_hull(P)


def rounded_box(w: float, d: float, y0: float, y1: float, r: float, shrink: float = 0.0, n: int = 6) -> trimesh.Trimesh:
    """圓角長方柱（垃圾桶）：俯視 w×d、四角半徑 r，底部往內縮 shrink。"""
    pts = []
    for y, s in ((y0, shrink), (y1, 0.0)):
        for cx, cz, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
            for a in np.radians(np.linspace(a0, a0 + 90, n)):
                pts.append([cx * (w / 2 - r - s) + r * np.cos(a), y, cz * (d / 2 - r - s) + r * np.sin(a)])
    return trimesh.convex.convex_hull(np.array(pts))


def sheet(P: np.ndarray, thick: np.ndarray, N: np.ndarray) -> trimesh.Trimesh:
    """網格曲面 P（n×m×3）往 −N（外側）加厚 thick（每列一個值）成封閉實體。N：每個點的內側方向（n×m×3 或每列一個 n×3）。
    用輪廓的法向量加厚，不用網格自己的法向量：椅背頂收窄成一點時網格法向量會亂掉。"""
    n, m, _ = P.shape
    N = np.broadcast_to(N[:, None, :] if N.ndim == 2 else N, P.shape)
    Q = P - N * np.asarray(thick, float)[:, None, None]
    V = np.vstack([P.reshape(-1, 3), Q.reshape(-1, 3)])
    k = lambda i, j: i * m + j  # noqa: E731
    F = []
    for i in range(n - 1):
        for j in range(m - 1):
            a, b, c, d = k(i, j), k(i + 1, j), k(i + 1, j + 1), k(i, j + 1)
            F += [[a, b, c], [a, c, d], [a + n * m, c + n * m, b + n * m], [a + n * m, d + n * m, c + n * m]]
    ring = [k(0, j) for j in range(m)] + [k(i, m - 1) for i in range(1, n)] + [k(n - 1, j) for j in range(m - 2, -1, -1)] + [k(i, 0) for i in range(n - 2, 0, -1)]
    for a, b in zip(ring, ring[1:] + ring[:1]):
        F += [[a, b, b + n * m], [a, b + n * m, a + n * m]]
    mesh = trimesh.Trimesh(V, np.array(F), process=True)
    if mesh.volume < 0:  # 面的順序整體反了：翻過來讓法向量朝外
        mesh.invert()
    return mesh


def shell_profile(pts, n: int = 36):
    """折線（z, y）依弧長重取 n 點；回傳 (點, 累積弧長, 內側法向量)。"""
    pts = np.asarray(pts, float)
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.r_[0, np.cumsum(seg)]
    t = np.linspace(0, s[-1], n)
    C = np.c_[np.interp(t, s, pts[:, 0]), np.interp(t, s, pts[:, 1])]
    T = np.gradient(C, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    return C, t, np.c_[T[:, 1], -T[:, 0]]  # 沿輪廓往後、往上走，內側＝切線轉 −90°


def bezier(p0, p1, p2, p3, n: int = 8):
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2, p3 = (np.asarray(p, float) for p in (p0, p1, p2, p3))
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3


def seat_shell(sh, w, d, back_h, recline, hw_top, cup_seat, cup_back, t_seat, t_back, r_top, r_front, z_seat_back, curve=0.12):
    """一體成形的殼：座面（前緣微下彎）→ 圓弧 → 往後仰的椅背，兩側往內包（座面邊翹起、椅背兩側往前包）。"""
    zb = -d / 2 + 0.03
    top = np.array([zb - np.tan(recline) * (back_h - sh - curve), back_h])
    start = np.array([zb, sh + curve])
    dirb = (top - start) / np.linalg.norm(top - start)
    pts = [(d / 2, sh - 0.025), (d / 2 - 0.02, sh - 0.006), (d / 2 - 0.05, sh)]
    pts += [(z, sh) for z in np.linspace(d / 2 - 0.08, z_seat_back, 4)]
    pts += list(bezier([z_seat_back, sh], [zb - 0.01, sh], start - dirb * 0.06, start)[1:])
    pts += [tuple(start + (top - start) * f) for f in np.linspace(0.1, 1, 6)]
    C, s, Nin = shell_profile(pts, 40)
    L = s[-1]
    s_back = np.interp(sh + curve * 0.5, C[:, 1], s)  # 大約從這裡開始算椅背
    f = np.clip((s - s_back + 0.08) / 0.16, 0, 1)  # 0：座面、1：椅背（平滑過渡）
    f = f * f * (3 - 2 * f)
    hw = (1 - f) * w / 2 + f * (hw_top + (w / 2 - hw_top) * np.clip((L - s) / (L - s_back), 0, 1))
    tail = np.clip(s - (L - r_top), 0, None)  # 椅背上緣圓角
    hw = hw - r_top + np.sqrt(np.clip(r_top ** 2 - tail ** 2, 0, None)) * (s > L - r_top) + r_top * (s <= L - r_top)
    head = np.clip(r_front - s, 0, None)  # 座面前角圓角
    hw = hw - r_front + np.sqrt(np.clip(r_front ** 2 - head ** 2, 0, None))
    hw = np.maximum(hw, 0.02)
    cup = ((1 - f) * cup_seat + f * cup_back) * np.clip((L - s) / (0.6 * (L - s_back)), 0, 1)  # 椅背下半包住座面、往上漸平（不然上緣兩角會翹成耳朵）
    thick = (1 - f) * t_seat + f * t_back
    tt = np.linspace(-1, 1, 15)
    P = np.zeros((len(C), len(tt), 3))
    P[..., 0] = hw[:, None] * tt[None]
    P[..., 1] = C[:, 1, None] + Nin[:, 1, None] * cup[:, None] * tt[None] ** 2
    P[..., 2] = C[:, 0, None] + Nin[:, 0, None] * cup[:, None] * tt[None] ** 2
    return sheet(P, thick, np.c_[np.zeros(len(C)), Nin[:, 1], Nin[:, 0]])


# ---------- 椅子 ----------

@dataclass
class ZzShellChair:
    """灰綠殼椅（照片 #12、#5868、#2090、#5720）：一體成形的弧形殼——厚座墊、往後彎上去的高椅背（上緣圓頂、比座面窄），兩側往內包；
    座墊底下一圈黑色底板，四支往外斜、上粗下細的黑腳，腳尖金色腳套。尺寸對 scanbox：座面高 0.47、椅背頂 0.89、寬 0.48、深 0.52。"""

    seat_h: float = 0.47
    width: float = 0.48
    depth: float = 0.52
    back_h: float = 0.89
    mat: str = "fabric_green"

    def parts(self) -> list[Part]:
        sh, w, d = self.seat_h, self.width, self.depth
        shell = seat_shell(sh, w, d, self.back_h, np.radians(12), hw_top=0.17, cup_seat=0.02, cup_back=0.06,
                           t_seat=0.065, t_back=0.035, r_top=0.15, r_front=0.06, z_seat_back=-d / 2 + 0.16)
        out: list[Part] = [(self.mat, shell)]
        out.append(("black_metal", box([0, sh - 0.075, 0.01], [w - 0.08, 0.018, d - 0.16])))  # 座墊底板
        for sx in (-1, 1):
            for sz in (-1, 1):
                top = np.array([sx * (w / 2 - 0.08), sh - 0.08, 0.01 + sz * (d / 2 - 0.12)])
                foot = np.array([sx * (w / 2 - 0.02), 0.0, sz * (d / 2 - 0.03) + (-0.03 if sz < 0 else 0.0)])
                k = 0.05 / np.linalg.norm(top - foot)
                ferrule = foot + (top - foot) * k
                out.append(("black_metal", frustum(top, ferrule, 0.016, 0.0105)))
                out.append(("gold", frustum(ferrule, foot, 0.0108, 0.0095)))
        return out


@dataclass
class ZzBarStool:
    """棕色皮革高腳椅（照片 #4446、#3875、#11352）：一片薄皮革殼，座面微凹往後彎成矮靠背（上緣圓角、兩側往前包）；
    座下黑色小底板，四支往外斜的黑色細腳，離地 0.28 一圈踏腳。scanbox：座面約 0.70–0.72、靠背頂約 0.98。"""

    seat_h: float = 0.72
    width: float = 0.44
    depth: float = 0.42
    back: float = 0.27  # 靠背頂高出座面
    leg_r: float = 0.011

    def parts(self) -> list[Part]:
        sh, w, d = self.seat_h, self.width, self.depth
        shell = seat_shell(sh, w, d, sh + self.back, np.radians(16), hw_top=0.2, cup_seat=0.03, cup_back=0.06,
                           t_seat=0.03, t_back=0.022, r_top=0.07, r_front=0.08, z_seat_back=-d / 2 + 0.13, curve=0.09)
        out: list[Part] = [("leather_tan", shell)]
        out.append(("black_metal", box([0, sh - 0.045, 0.0], [w * 0.55, 0.015, d * 0.55])))
        ring = []
        for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            top = np.array([sx * w * 0.27, sh - 0.05, sz * d * 0.27])
            foot = np.array([sx * (w / 2 + 0.01), 0.0, sz * (d / 2 + 0.02)])
            out.append(("black_metal", cylinder(top, foot, self.leg_r, 8)))
            ring.append(top + (foot - top) * ((sh - 0.05 - 0.28) / (sh - 0.05)))
        for i in range(4):
            out.append(("black_metal", cylinder(ring[i], ring[(i + 1) % 4], 0.008, 6)))
        return out


# ---------- 長椅 ----------

@dataclass
class ZzBanquette:
    """靠牆軟墊長椅（照片 #126、#1728、#5720、#12）：木紋底座（底下一條內縮的深色踢腳）、前緣圓弧的座墊、
    椅背每約 1.45 m 一段（段與段之間留縫）、椅背頂一條木封邊。scanbox 剖面（bench_1）：座面前緣高 0.47、深 0.5、椅背頂 0.97、厚約 0.1。沿 x 長 length，靠牆側 −z。"""

    length: float = 2.0
    seat_h: float = 0.47
    depth: float = 0.50
    back_h: float = 0.97
    back_t: float = 0.10
    seg: float = 1.45  # 椅背、座墊一段多長

    def parts(self) -> list[Part]:
        L, sh, d, bt = self.length, self.seat_h, self.depth, self.back_t
        zf, zb = d / 2, -d / 2
        out: list[Part] = [
            ("zz_kick", box([0, 0.035, 0.0], [L, 0.07, d - 0.08])),  # 踢腳：往內縮 4 cm
            ("bench_wood", box([0, (0.07 + sh - 0.09) / 2, (zb + bt + zf) / 2 + 0.0], [L, sh - 0.09 - 0.07, zf - zb - bt])),
        ]
        n = max(1, int(round(L / self.seg)))
        gap = 0.008
        edges = np.linspace(-L / 2, L / 2, n + 1)
        cd = zf - (zb + bt)  # 座墊深
        r = 0.04
        for a, b in zip(edges[:-1], edges[1:]):
            a2, b2 = a + (gap / 2 if a > -L / 2 else 0), b - (gap / 2 if b < L / 2 else 0)
            cx, lw = (a2 + b2) / 2, b2 - a2
            # 座墊：方塊＋前緣圓柱（圓角）
            out.append(("fabric_light", box([cx, sh - 0.045, zb + bt + (cd - r) / 2], [lw, 0.09, cd - r])))
            out.append(("fabric_light", cylinder([a2, sh - r, zf - r], [b2, sh - r, zf - r], r, 12)))
            out.append(("fabric_light", box([cx, sh - 0.09 + (0.09 - r) / 2, zf - r / 2], [lw, 0.09 - r, r])))
            # 椅背：一段一塊，上緣前角圓
            out.append(("fabric_light", box([cx, (sh + self.back_h - 0.02 - 0.03) / 2, zb + bt / 2], [lw, self.back_h - 0.02 - 0.03 - sh, bt])))
            out.append(("fabric_light", cylinder([a2, self.back_h - 0.02 - 0.03, zb + bt - 0.03], [b2, self.back_h - 0.02 - 0.03, zb + bt - 0.03], 0.03, 12)))
            out.append(("fabric_light", box([cx, self.back_h - 0.02 - 0.015, zb + (bt - 0.03) / 2], [lw, 0.03, bt - 0.03])))
        out.append(("wood", box([0, self.back_h - 0.01, zb + bt / 2 - 0.005], [L, 0.02, bt + 0.01])))  # 椅背頂木封邊
        return out


# ---------- 隔板桌 ----------

@dataclass
class ZzCarrel:
    """高腳隔板自習桌（照片 #3140、#3875、#11352、#3540、#3648、#6468）。座位沿 x 排、人坐在 +z 側。
    - 隔板：上緣前角是大圓弧的木板，四周一圈米白封邊；桌面前緣也有米白封邊。
    - 中島（double）：桌面在黑色方管腳上（腳間離地 0.22 一圈踏腳橫桿、桌面下一圈框），中間一道背板，兩側都坐，隔板兩端都是圓角。
    - 靠牆（to_floor）：隔板從地面一路到頂當桌腳（照片 #3875、#3540），沒有背板；每格牆上一個白色插座面板（sockets）。
    dividers：隔板在本地 x 的位置（沒給就平均分）；靠牆那座 scanbox 量到隔板在 v ≈ −0.02、0.85、1.62、2.50（3 格，不是 4 格）。"""

    length: float = 2.40
    depth: float = 0.60
    height: float = 1.05
    seats: int = 3
    divider_h: float = 0.42
    top_t: float = 0.035
    leg: float = 0.05
    double: bool = False
    to_floor: bool = False
    sockets: bool = False
    dividers: tuple = ()
    radius: float = 0.2  # 隔板上緣圓角

    def parts(self) -> list[Part]:
        h, L, d, t = self.height, self.length, self.depth, self.top_t
        top_y = h + self.divider_h
        out: list[Part] = [("wood", box([0, h - t / 2, 0], [L, t, d]))]
        for sz in ((-1, 1) if self.double else (1,)):  # 桌面前緣封邊
            out.append(("zz_edge", box([0, h - t / 2, sz * (d / 2 + 0.002)], [L, t, 0.004])))
        xs = list(self.dividers) if self.dividers else list(np.linspace(-L / 2 + 0.0125, L / 2 - 0.0125, self.seats + 1))
        y0 = 0.0 if self.to_floor else h
        z0, z1 = (-d / 2, d / 2) if self.double else (-d / 2 + 0.005, d / 2 + 0.01)
        rb = self.radius if self.double else 0.0
        for x in xs:
            # 封邊色的板子＋兩面各貼一片略小的木紋（看起來像四周一圈米白封邊）
            out.append(("zz_edge", panel_yz(z0, z1, y0, top_y, 0.022, x, self.radius, rb)))
            for s in (-1, 1):
                out.append(("wood", panel_yz(z0 + 0.008, z1 - 0.008, y0 + 0.008 if y0 > 0 else 0.0, top_y - 0.008, 0.002, x + s * 0.0115,
                                             self.radius - 0.008, max(rb - 0.008, 0.0))))
        if self.double:
            out.append(("wood", box([0, (h + top_y) / 2, 0], [L, top_y - h, 0.022])))  # 中間背板
            out.append(("zz_edge", box([0, top_y + 0.002, 0], [L, 0.004, 0.022])))
        if not self.to_floor:
            g = self.leg
            lx, lz = L / 2 - 0.13, d / 2 - 0.08
            for sx in (-1, 1):
                for sz in (-1, 1):
                    out.append(("black_metal", box([sx * lx, (h - t) / 2, sz * lz], [g, h - t, g])))
            for sz in (-1, 1):
                out.append(("black_metal", box([0, 0.22, sz * lz], [2 * lx, 0.03, 0.03])))  # 踏腳橫桿
                out.append(("black_metal", box([0, h - t - 0.03, sz * lz], [2 * lx, 0.05, 0.03])))  # 桌面下框
            for sx in (-1, 1):
                out.append(("black_metal", box([sx * lx, 0.22, 0], [0.03, 0.03, 2 * lz])))
                out.append(("black_metal", box([sx * lx, h - t - 0.03, 0], [0.03, 0.05, 2 * lz])))
        if self.sockets and not self.double:
            xs_sorted = sorted(xs)
            for a, b in zip(xs_sorted[:-1], xs_sorted[1:]):
                out.append(("zz_socket", box([(a + b) / 2, h + 0.17, -d / 2 + 0.004], [0.12, 0.07, 0.008])))
        return out


# ---------- 吊燈 ----------

@dataclass
class ZzPendant:
    """吊燈。原點在燈正下方地面。
    - globe（照片 #126、#6086、#12）：乳白發光球（直徑 0.28），上面一段白色漸細的吊頸，細白線吊到天花板上的白色小圓蓋。
    - cone（照片 #3420、#3624、#2328、#11352）：黑色喇叭形長燈罩（上面細管、往下張開），燈罩內側金色，裡面一顆發光燈泡，黑線、黑色小吊蓋。
    ceiling：吊線頂離地（用餐區挑高 2.99；自習中島吊在雲板下 2.55；靠牆自習桌吊在降板 2.37）。"""

    style: str = "globe"
    bottom: float = 1.95
    ceiling: float = 2.99

    def parts(self) -> list[Part]:
        b, c = self.bottom, self.ceiling
        if self.style == "globe":
            r = 0.14
            ball = trimesh.creation.icosphere(3, radius=r).apply_translation([0, b + r, 0])
            neck = lathe([(0.0, b + 2 * r - 0.03), (0.035, b + 2 * r - 0.03), (0.03, b + 2 * r + 0.02), (0.012, b + 2 * r + 0.10), (0.006, b + 2 * r + 0.14), (0.0, b + 2 * r + 0.14)], 16)
            top = b + 2 * r + 0.14
            cap = lathe([(0.0, c - 0.025), (0.05, c - 0.025), (0.05, c), (0.0, c)], 20)
            return [("lamp_glow", ball), ("zz_white", neck), ("zz_white", cylinder([0, top, 0], [0, c, 0], 0.003, 6)), ("zz_white", cap)]
        # 喇叭形燈罩：外側黑（封閉的薄殼），內側一層金色（法向量朝裡）
        H = 0.40
        prof = [(0.105, 0.0), (0.09, 0.045), (0.072, 0.10), (0.055, 0.165), (0.042, 0.23), (0.033, 0.30), (0.029, 0.36), (0.029, H)]
        outer = [(r_, b + y) for r_, y in prof] + [(0.0, b + H)]
        inner = [(r_ - 0.003, b + y) for r_, y in prof if y <= 0.17]  # 燈罩內壁（由下往上）
        shade = lathe([(0.0, b + 0.17)] + inner[::-1] + outer, 24)
        if shade.volume < 0:
            shade.invert()
        gold_in = lathe([(0.0, b + 0.169)] + [(r_ - 0.001, y) for r_, y in inner[::-1]], 24)
        radial = gold_in.triangles_center * [1, 0, 1]
        if np.mean(np.sum(gold_in.face_normals * radial, axis=1)) > 0:  # 金色那層的正面要朝燈罩裡面
            gold_in.invert()
        bulb = trimesh.creation.icosphere(2, radius=0.035).apply_translation([0, b + 0.11, 0])
        cap = lathe([(0.0, c - 0.05), (0.012, c - 0.05), (0.04, c - 0.01), (0.04, c), (0.0, c)], 16)
        return [("black_metal", shade), ("gold", gold_in), ("lamp_glow", bulb),
                ("black_metal", cylinder([0, b + H, 0], [0, c, 0], 0.003, 6)), ("black_metal", cap)]


# ---------- 新物件 ----------

@dataclass
class ZzTrashCan:
    """不鏽鋼垃圾桶（照片 #276、#6086、#6564、#6396）：香檳金拉絲金屬的圓角方桶，底部微收、底下一圈深色底座，
    桶頂深灰色上蓋（中間一圈格柵）。scanbox：約 0.30×0.27，高 0.75。"""

    width: float = 0.30
    depth: float = 0.27
    height: float = 0.75

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        out: list[Part] = [
            ("zz_can_lid", rounded_box(w - 0.02, d - 0.02, 0.0, 0.02, 0.05)),
            ("zz_can", rounded_box(w, d, 0.02, h - 0.03, 0.06, shrink=0.012)),
            ("zz_can_lid", rounded_box(w - 0.004, d - 0.004, h - 0.03, h, 0.058)),
        ]
        for k in np.linspace(-1, 1, 7):  # 上蓋格柵（淺色細條）
            out.append(("zz_can", box([k * (w / 2 - 0.07), h + 0.002, 0], [0.008, 0.004, d - 0.1])))
        return out


@dataclass
class ZzProjector:
    """吊掛投影機（照片 #6086、#6060、#6348、#11124）：白色長方機身、前面黑框圓鏡頭，用一支白色吊桿掛在挑高天花板下（鏡頭朝 +z，對著後牆白板）。
    scanbox：機身約 0.30×0.12×0.45，底 2.68 m。"""

    width: float = 0.30
    depth: float = 0.45
    height: float = 0.12
    bottom: float = 2.68
    ceiling: float = 2.99

    def parts(self) -> list[Part]:
        w, d, h, b = self.width, self.depth, self.height, self.bottom
        lens_c = np.array([-w * 0.25, b + h / 2, d / 2])
        return [
            ("zz_white", box([0, b + h / 2, 0], [w, h, d])),
            ("black_metal", cylinder(lens_c, lens_c + [0, 0, 0.05], 0.045, 20)),
            ("glass", cylinder(lens_c + [0, 0, 0.05], lens_c + [0, 0, 0.055], 0.035, 20)),
            ("black_metal", box([w * 0.2, b + h / 2, d / 2 + 0.002], [0.1, 0.05, 0.004])),  # 散熱孔
            ("zz_white", box([0, b + h + 0.01, 0], [0.12, 0.02, 0.12])),
            ("zz_white", cylinder([0, b + h + 0.02, 0], [0, self.ceiling, 0], 0.02, 10)),
        ]


@dataclass
class ZzWallAC:
    """壁掛分離式冷氣（照片 #3624、#3420、#11280）：白色長機身、正面下方一條深色出風口與導風板，右上一小塊顯示燈；
    旁邊一顆白色壁掛喇叭。掛在靠牆自習桌上方的牆上（降板邊緣），背面貼牆（本地 z = 0）、正面朝 +z。"""

    width: float = 0.90
    height: float = 0.28
    depth: float = 0.22
    bottom: float = 2.30
    speaker: bool = True

    def parts(self) -> list[Part]:
        w, h, d, b = self.width, self.height, self.depth, self.bottom
        out: list[Part] = [
            ("zz_white", box([0, b + h / 2 + 0.02, d / 2], [w, h - 0.04, d])),
            ("zz_white", cylinder([-w / 2, b + 0.05, d - 0.05], [w / 2, b + 0.05, d - 0.05], 0.05, 16)),  # 下緣圓弧
            ("zz_vent", box([0, b + 0.012, d * 0.55], [w - 0.06, 0.02, d * 0.6])),  # 出風口
            ("zz_white", box([0, b + 0.03, d - 0.01], [w - 0.08, 0.012, 0.05])),  # 導風板
            ("lamp_glow", box([0, b + h - 0.06, d + 0.001], [0.03, 0.012, 0.002])),
        ]
        if self.speaker:
            out.append(("zz_white", box([w / 2 + 0.15, b - 0.05, 0.075], [0.14, 0.2, 0.15])))
            out.append(("black_metal", box([w / 2 + 0.15, b - 0.05, 0.151], [0.004, 0.03, 0.002])))
        return out


@dataclass
class ZzCloud:
    """自習中島上方的懸吊雲板（照片 #2172、#2328、#4488、#10692）：米色木板（厚 8 cm）、底面兩排嵌燈，四支細吊桿吊到挑高天花板。
    scanbox（h 2.3–3.0 俯視）：u −1.25～1.25、v 0.75～2.05，底約 2.55 m。"""

    width: float = 2.5
    depth: float = 1.3
    bottom: float = 2.55
    thick: float = 0.08
    ceiling: float = 2.99

    def parts(self) -> list[Part]:
        w, d, b, t = self.width, self.depth, self.bottom, self.thick
        out: list[Part] = [("zz_cloud", box([0, b + t / 2, 0], [w, t, d]))]
        for x in np.linspace(-w / 2 + 0.3, w / 2 - 0.3, 4):
            for z in (-d / 2 + 0.22, d / 2 - 0.22):
                out.append(("lamp_glow", cylinder([x, b - 0.002, z], [x, b + 0.001, z], 0.04, 12)))
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append(("black_metal", cylinder([sx * (w / 2 - 0.2), b + t, sz * (d / 2 - 0.2)], [sx * (w / 2 - 0.2), self.ceiling, sz * (d / 2 - 0.2)], 0.004, 6)))
        return out


# 吊在天花板上：掃描量不到，不讓擬合移動或刪掉
ZzPendant.no_fit = True
