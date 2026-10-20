"""小舞台（架高木地板舞台）上的東西：電子鼓組＋鼓椅、黑色數位鋼琴＋琴椅、後牆電視矮櫃＋大電視、兩座玻璃展示櫃（獎盃櫃）、
白雪聖誕樹、講台（報到桌，含 iPad 架）、舞台下的藍色格紋懶骨頭沙發。
舞台上的物件底部預設抬到 y0＝0.23（舞台高）；懶骨頭在舞台外的地板上，清單裡 y0 給 0。"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]
STAGE = 0.23


def _orient(m: trimesh.Trimesh, center, normal) -> trimesh.Trimesh:
    """把網格的本地 +z 轉到 normal，再搬到 center。"""
    n = np.asarray(normal, float)
    T = trimesh.geometry.align_vectors([0, 0, 1], n / np.linalg.norm(n))
    T[:3, 3] = center
    return m.apply_transform(T)


def _disc(center, normal, r: float, t: float, sections: int = 24) -> trimesh.Trimesh:
    return _orient(trimesh.creation.cylinder(radius=r, height=t, sections=sections), center, normal)


def _frame_box(center, ex, ey, ez, size) -> trimesh.Trimesh:
    """沿任意三軸（ex, ey, ez 正交單位向量）擺的長方體，size 依序是三軸長度。"""
    m = trimesh.creation.box(extents=size)
    T = np.eye(4)
    T[:3, 0], T[:3, 1], T[:3, 2], T[:3, 3] = ex, ey, ez, center
    return m.apply_transform(T)


def _diamond(center, normal, s: float, t: float) -> trimesh.Trimesh:
    """貼紙用的菱形（轉 45° 的正方形），正面朝 normal。"""
    m = trimesh.creation.box(extents=[s, s, t])
    m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 4, [0, 0, 1]))
    return _orient(m, center, normal)


def _sphere(c, r: float, sub: int = 1) -> trimesh.Trimesh:
    return trimesh.creation.icosphere(sub, r).apply_translation(c)


# ---------------------------------------------------------------- 鼓組


def _pad(out: list, center, normal, r: float, depth: float, shell: str, head: str):
    """電子鼓打擊墊：黑色鼓身（含鼓框）＋白色網狀鼓皮（內縮一點，露出黑框）。"""
    n = np.asarray(normal, float) / np.linalg.norm(normal)
    c = np.asarray(center, float)
    out.append((shell, _disc(c - n * depth / 2, n, r, depth)))
    out.append((head, _disc(c + n * 0.002, n, r * 0.88, 0.004)))


def _cymbal(out: list, center, normal, r: float, mat: str):
    """電子鈸：扁平的錐面＋中間的鈸碗。"""
    n = np.asarray(normal, float) / np.linalg.norm(normal)
    c = np.asarray(center, float)
    out.append((mat, _orient(trimesh.creation.cone(radius=r, height=0.03, sections=28), c - n * 0.012, n)))
    out.append((mat, _disc(c + n * 0.012, n, r * 0.22, 0.02, 16)))


@dataclass
class StageBandDrums:
    """Roland 電子鼓組（照片 #24、#60、#156、#12016、#12300、#12380、#12480）：黑色鼓架（兩根立柱＋橫桿＋兩側翼），
    白色網狀鼓皮的小鼓（最大）、三顆筒鼓（兩顆在大鼓上方、一顆落地筒在右），大鼓是直立的小鼓墊＋踏板，
    左邊是腳踏鈸（架子＋踏板），音源模組（黑色、有螢幕）裝在自己的小架子上、在腳踏鈸左後方（鼓手左手邊，#12300、#12250），
    左前一片 crash、右邊落地筒正上方一片 ride（右手配置，#12100、#12460）。
    本地 +z 朝鼓手（鼓手坐在 +z 約 0.8 m 處、面朝 −z），+x 是鼓手的右手邊。
    小舞台實際擺法：鼓手背對後牆櫃子、面朝舞台前方（清單 rot 180）；鼓椅平常放在鼓組外面（−u 側）。"""

    y0: float = STAGE
    snare_h: float = 0.60
    tom_h: float = 0.74
    hihat_h: float = 0.75
    crash_h: float = 1.05
    ride_h: float = 0.95

    def parts(self) -> list[Part]:
        out: list[Part] = []
        y0 = self.y0
        rack, shell, head, chrome, cym = "black_metal", "sband_drumBlack", "sband_mesh", "sband_chrome", "sband_cymbal"
        drummer = np.array([0.0, 0.0, 0.8])

        def toward(x, z, k=0.35):
            d = drummer - [x, 0, z]
            d[1] = 0
            d /= np.linalg.norm(d)
            return np.array([0, 1.0, 0]) + d * k

        # 鼓架：兩根立柱、後橫桿、兩側往鼓手方向的翼、腳
        post_y = y0 + 0.95
        for sx in (-1, 1):
            out.append((rack, cylinder([sx * 0.42, y0, -0.08], [sx * 0.42, post_y, -0.08], 0.019)))
            out.append((rack, cylinder([sx * 0.42, y0 + 0.55, -0.08], [sx * 0.56, y0 + 0.55, 0.30], 0.017)))
            out.append((rack, cylinder([sx * 0.56, y0, 0.30], [sx * 0.56, y0 + 0.55, 0.30], 0.017)))
            out.append((rack, box([sx * 0.42, y0 + 0.015, -0.08], [0.06, 0.03, 0.32])))
            out.append((rack, box([sx * 0.56, y0 + 0.015, 0.30], [0.06, 0.03, 0.18])))
            out.append(("sband_drumBlack", box([sx * 0.42, y0 + 0.55, -0.08], [0.06, 0.06, 0.06])))  # 夾具
            out.append(("sband_drumBlack", box([sx * 0.42, y0 + 0.66, -0.08], [0.06, 0.05, 0.06])))
        out.append((rack, cylinder([-0.44, y0 + 0.66, -0.08], [0.44, y0 + 0.66, -0.08], 0.017)))
        out.append((rack, cylinder([-0.44, y0 + 0.4, -0.08], [0.44, y0 + 0.4, -0.08], 0.015)))

        # 小鼓（鼓手前左，最大的網狀墊）＋三顆筒鼓
        pads = [
            (-0.22, 0.36, self.snare_h, 0.17, 0.09, (-0.42, 0.40)),  # (x, z, 高, 半徑, 深, 接到鼓架哪裡)
            (-0.14, 0.05, self.tom_h, 0.13, 0.075, (-0.42, 0.66)),
            (0.15, 0.05, self.tom_h, 0.13, 0.075, (0.42, 0.66)),
            (0.42, 0.32, self.snare_h - 0.04, 0.145, 0.08, (0.56, 0.45)),
        ]
        for x, z, h, r, d, (ax, ah) in pads:
            n = toward(x, z, 0.45)
            c = np.array([x, y0 + h, z])
            _pad(out, c, n, r, d, shell, head)
            under = c - n / np.linalg.norm(n) * (d + 0.02)
            out.append((rack, cylinder(under, [ax, y0 + ah if ax in (-0.42, 0.42) else y0 + 0.55, -0.08 if ax in (-0.42, 0.42) else 0.30], 0.012)))
            out.append((rack, cylinder(under, under - [0, 0.04, 0], 0.014)))
        # 大鼓：直立的小鼓墊（朝鼓手）＋踏板
        kc = np.array([0.0, y0 + 0.27, -0.02])
        _pad(out, kc, [0, 0.08, 1], 0.115, 0.13, shell, head)
        out.append((rack, box([0, y0 + 0.07, -0.06], [0.22, 0.14, 0.16])))
        out.append((rack, cylinder([0, y0 + 0.27, -0.10], [0, y0 + 0.4, -0.08], 0.015)))
        out.append((chrome, box([0, y0 + 0.035, 0.30], [0.09, 0.012, 0.26], 0.0)))  # 踏板
        out.append((rack, box([0, y0 + 0.02, 0.18], [0.16, 0.04, 0.05])))
        out.append((chrome, cylinder([0, y0 + 0.05, 0.17], [0, y0 + 0.26, 0.10], 0.007)))  # 鼓槌
        out.append(("sband_drumBlack", _sphere([0, y0 + 0.27, 0.09], 0.025)))

        # 腳踏鈸：三腳架、直桿、鈸、踏板
        hx, hz = -0.46, 0.32
        out.append((chrome, cylinder([hx, y0 + 0.12, hz], [hx, y0 + self.hihat_h, hz], 0.011)))
        for a in (0.3, 2.4, 4.5):
            out.append((chrome, cylinder([hx, y0 + 0.25, hz], [hx + 0.2 * np.cos(a), y0, hz + 0.2 * np.sin(a)], 0.008)))
        out.append((chrome, box([hx, y0 + 0.03, hz + 0.16], [0.09, 0.012, 0.24])))
        _cymbal(out, [hx, y0 + self.hihat_h, hz], [0, 1, 0.05], 0.16, cym)
        _cymbal(out, [hx, y0 + self.hihat_h - 0.03, hz], [0, -1, 0], 0.16, cym)
        # 音源模組：腳踏鈸左後方、自己的小架子上，面板朝上、斜向鼓手
        mc = np.array([-0.64, y0 + 0.62, 0.56])
        n = np.array([0.45, 0.85, 0.25])
        ez = n / np.linalg.norm(n)
        ex = np.cross([0, 1.0, 0], ez)
        ex /= np.linalg.norm(ex)
        ey = np.cross(ez, ex)
        out.append(("sband_module", _frame_box(mc, ex, ey, ez, [0.32, 0.20, 0.06])))
        out.append(("sband_lcd", _frame_box(mc + ez * 0.031 + ey * 0.01 - ex * 0.02, ex, ey, ez, [0.11, 0.08, 0.004])))
        for k in range(6):
            out.append(("sband_chrome", _frame_box(mc + ez * 0.032 + ex * (0.07 + 0.012 * (k % 3)) + ey * (0.05 - 0.04 * (k // 3)), ex, ey, ez, [0.008, 0.008, 0.006])))
        out.append((rack, cylinder(mc - ez * 0.03, [mc[0], y0 + 0.2, mc[2]], 0.014)))
        for a in (0.5, 2.6, 4.7):
            out.append((rack, cylinder([mc[0], y0 + 0.22, mc[2]], [mc[0] + 0.18 * np.cos(a), y0, mc[2] + 0.18 * np.sin(a)], 0.009)))
        # crash（左後、最高）、ride（右後、最大）：鈸架從立柱頂伸出
        for x, z, h, r, (px, pz) in ((-0.32, -0.12, self.crash_h, 0.18, (-0.42, -0.08)), (0.44, 0.16, self.ride_h, 0.19, (0.42, -0.08))):
            c = np.array([x, y0 + h, z])
            _cymbal(out, c, toward(x, z, 0.25), r, cym)
            out.append((rack, cylinder([px, post_y - 0.02, pz], c - [0, 0.03, 0], 0.011)))
        return out


@dataclass
class StageBandThrone:
    """鼓椅：黑色圓形坐墊、銀色中柱、三腳架（照片 #24、#60、#12500）。"""

    y0: float = STAGE
    seat_h: float = 0.55
    r: float = 0.16

    def parts(self) -> list[Part]:
        y0, sh = self.y0, self.seat_h
        out: list[Part] = [("sband_drumBlack", cylinder([0, y0 + sh - 0.08, 0], [0, y0 + sh, 0], self.r, 24))]
        out.append(("sband_drumBlack", cylinder([0, y0 + sh - 0.10, 0], [0, y0 + sh - 0.08, 0], self.r * 0.6, 16)))
        out.append(("sband_chrome", cylinder([0, y0 + 0.22, 0], [0, y0 + sh - 0.1, 0], 0.016)))
        for k in range(3):
            a = k * 2 * np.pi / 3
            foot = np.array([0.27 * np.cos(a), y0 + 0.01, 0.27 * np.sin(a)])
            out.append(("sband_chrome", cylinder([0, y0 + 0.24, 0], foot, 0.010)))
            out.append(("sband_drumBlack", _sphere(foot, 0.015)))
            out.append(("sband_chrome", cylinder([0, y0 + 0.14, 0], foot * [0.5, 0, 0.5] + [0, y0 + 0.12, 0], 0.007)))
        return out


# ---------------------------------------------------------------- 鋼琴


@dataclass
class StageBandPiano:
    """KAWAI 黑色直立式數位鋼琴（照片 #2064、#13300、#13348、#12540）：箱型琴身、兩側側板＋前腳柱、
    琴鍵蓋闔上（斜面上有 KAWAI 金字、左邊放一張白紙）、頂蓋上立著往後仰的寬譜架、下方三支金色踏板；
    背面貼一張紅色菱形春聯（#12540）。正面（彈的人那側）朝 +z。高度照掃描（頂面離舞台約 0.83）。"""

    y0: float = STAGE
    width: float = 1.45
    depth: float = 0.43
    height: float = 0.83
    key_h: float = 0.66  # 鍵床（闔上的琴鍵蓋前緣）離琴底

    def parts(self) -> list[Part]:
        y0, W, D, H, kh = self.y0, self.width, self.depth, self.height, self.key_h
        blk, out = "sband_pianoBlack", []
        zb, zf = -D / 2, D / 2
        low = kh - 0.10  # 下半部（腳）頂
        # 兩側側板：上半全深，下半只剩後段＋前腳柱，腳墊
        for sx in (-1, 1):
            x = sx * (W / 2 - 0.022)
            out.append((blk, box([x, y0 + (low + H) / 2, 0], [0.044, H - low, D])))
            out.append((blk, box([x, y0 + low / 2, zb + 0.13], [0.044, low, 0.26])))
            out.append((blk, box([x, y0 + low / 2, zf - 0.04], [0.05, low, 0.06])))
            out.append((blk, box([x, y0 + 0.015, 0], [0.06, 0.03, D + 0.02])))
        # 背板、下方前面板、踏板盒＋三支金色踏板
        out.append((blk, box([0, y0 + (low + 0.02) / 2, zb + 0.012], [W - 0.08, low - 0.02, 0.024])))
        out.append((blk, box([0, y0 + 0.33, zb + 0.18], [W - 0.08, 0.42, 0.02])))
        out.append((blk, box([0, y0 + 0.05, zb + 0.22], [0.42, 0.08, 0.10])))
        for k in (-1, 0, 1):
            out.append(("gold", box([k * 0.075, y0 + 0.065, zb + 0.31], [0.035, 0.018, 0.10])))
        # 鍵床、上半琴身、頂蓋
        out.append((blk, box([0, y0 + (low + kh) / 2, 0.0], [W - 0.08, kh - low, D])))
        zr = zf - 0.20  # 琴鍵蓋斜面的後緣
        out.append((blk, box([0, y0 + (kh + H) / 2, (zb + zr) / 2], [W - 0.08, H - kh, zr - zb])))
        out.append((blk, box([0, y0 + H - 0.01, (zb + zr + 0.02) / 2], [W, 0.02, zr + 0.02 - zb])))
        # 闔上的琴鍵蓋：從鍵床前緣斜到頂蓋前緣
        p0, p1 = np.array([0, y0 + kh, zf - 0.03]), np.array([0, y0 + H - 0.02, zr])
        d = p1 - p0
        L = np.linalg.norm(d)
        ey = d / L
        ez = np.array([0, -ey[2], ey[1]])  # 斜面法線（朝前上方）
        ex = np.array([1.0, 0, 0])
        out.append((blk, _frame_box((p0 + p1) / 2, ex, ey, ez, [W - 0.08, L, 0.02])))
        out.append(("sband_keySeam", box([0, y0 + kh - 0.005, zf - 0.02], [W - 0.08, 0.01, 0.04])))  # 鍵蓋下緣的縫
        c = p0 + d * 0.55 + ez * 0.011
        out.append(("gold", _frame_box(c, ex, ey, ez, [0.12, 0.012, 0.002])))  # KAWAI 字樣
        out.append(("sband_paper", _frame_box(p0 + d * 0.5 + ez * 0.012 - ex * 0.45, ex, ey, ez, [0.30, 0.20, 0.002])))
        # 譜架：立在頂蓋上、往後仰
        rest = box([0, 0.11, 0], [0.80, 0.22, 0.014])
        rest.apply_transform(trimesh.transformations.rotation_matrix(-0.40, [1, 0, 0]))
        rest.apply_translation([0, y0 + H, zr - 0.06])
        out.append((blk, rest))
        out.append((blk, box([0, y0 + H + 0.012, zr - 0.03], [0.80, 0.025, 0.05])))  # 譜架托
        # 背面春聯（紅色菱形＋金色內框）
        out.append(("sband_red", _diamond([0.22, y0 + 0.62, zb - 0.002], [0, 0, -1], 0.30, 0.003)))
        out.append(("sband_goldPaper", _diamond([0.22, y0 + 0.62, zb - 0.004], [0, 0, -1], 0.17, 0.002)))
        return out


@dataclass
class StageBandPianoBench:
    """鋼琴琴椅：黑色皮面長方坐墊、黑色木框、四支方腳＋兩側調高旋鈕（照片 #2064、#13300）。"""

    y0: float = STAGE
    width: float = 0.70
    depth: float = 0.36
    height: float = 0.48

    def parts(self) -> list[Part]:
        y0, W, D, H = self.y0, self.width, self.depth, self.height
        out: list[Part] = [("sband_leather", box([0, y0 + H - 0.03, 0], [W, 0.06, D]))]
        out.append(("sband_pianoBlack", box([0, y0 + H - 0.09, 0], [W - 0.04, 0.06, D - 0.04])))
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append(("sband_pianoBlack", box([sx * (W / 2 - 0.05), y0 + (H - 0.06) / 2, sz * (D / 2 - 0.04)], [0.04, H - 0.06, 0.04])))
            out.append(("sband_pianoBlack", box([sx * (W / 2 - 0.05), y0 + 0.14, 0], [0.025, 0.03, D - 0.1])))
            out.append(("sband_pianoBlack", cylinder([sx * (W / 2 - 0.02), y0 + H - 0.09, 0], [sx * (W / 2 + 0.02), y0 + H - 0.09, 0], 0.025, 12)))
        return out


# ---------------------------------------------------------------- 後牆


@dataclass
class StageBandTVWall:
    """後牆的電視矮櫃＋大電視（照片 #1212、#12652、#60、#888）：淺灰木紋門片的矮櫃（四扇門、灰白檯面），
    上面擺兩顆白色 Nest 無線基地台，後面是 86 吋左右的黑色大電視（貼牆）。
    原點在牆面（電視背面），正面朝 +z；清單用 wall: true 貼到最近的牆。矮櫃凸出牆面 depth。"""

    y0: float = STAGE
    width: float = 1.95
    depth: float = 0.20
    height: float = 0.75
    tv_w: float = 1.90
    tv_h: float = 1.08

    def parts(self) -> list[Part]:
        y0, W, D, H = self.y0, self.width, self.depth, self.height
        out: list[Part] = []
        out.append(("sband_cabDoor", box([0, y0 + (H - 0.02) / 2 + 0.03, D / 2], [W, H - 0.05, D])))
        out.append(("sband_seam", box([0, y0 + 0.015, D / 2 - 0.02], [W - 0.02, 0.03, D - 0.04])))  # 內縮踢腳
        out.append(("sband_cabTop", box([0, y0 + H - 0.01, D / 2 + 0.005], [W + 0.01, 0.02, D + 0.01])))
        for k in (-1, 0, 1):  # 四扇門的縫
            out.append(("sband_seam", box([k * W / 4, y0 + (H + 0.03) / 2, D + 0.001], [0.004, H - 0.06, 0.002])))
        out.append(("sband_seam", box([0, y0 + H - 0.035, D + 0.001], [W - 0.02, 0.003, 0.002])))
        # 電視：黑框＋略凸的螢幕面
        ty = y0 + H + 0.03 + self.tv_h / 2
        out.append(("sband_tvBlack", box([0, ty, 0.025], [self.tv_w, self.tv_h, 0.04])))
        out.append(("sband_tvScreen", box([0, ty + 0.004, 0.046], [self.tv_w - 0.025, self.tv_h - 0.03, 0.004])))
        # 兩顆白色 Nest
        for x in (-0.12, 0.04):
            nest = trimesh.creation.icosphere(2, 0.055)
            nest.vertices[:, 1] = np.clip(nest.vertices[:, 1], -0.0, None) * 0.9
            out.append(("sband_white", nest.apply_translation([x, y0 + H, D - 0.07])))
        return out


@dataclass
class StageBandShowcase:
    """後牆兩座嵌在木牆裡的玻璃展示櫃（照片 #1392、#12892、#13000、#13100、#624、#888、#12016）：
    下面是木紋門片矮櫃，上面是木框玻璃櫃（兩扇玻璃門、兩層玻璃層板、木紋背板）。
    content="trophies"：右邊的獎盃櫃，底層四座金色獎盃＋藍白獎狀海報、上層藍色紙箱與小卡；
    content="plaques"：左邊那座，放 RUB 黑色長盒、獎狀、獎牌。原點在矮櫃底面中心，正面朝 +z，背面貼牆。"""

    y0: float = STAGE
    width: float = 0.95
    depth: float = 0.41  # 矮櫃深
    case_depth: float = 0.36  # 玻璃櫃深
    base_h: float = 0.72
    height: float = 2.05
    content: str = "trophies"

    def parts(self) -> list[Part]:
        y0, W, D, Dc, bh, H = self.y0, self.width, self.depth, self.case_depth, self.base_h, self.height
        wood, out = "sband_wood", []
        zb = -D / 2
        zc = zb + Dc / 2  # 玻璃櫃中心
        # 矮櫃＋兩扇門縫＋小把手
        out.append((wood, box([0, y0 + bh / 2, 0], [W, bh, D])))
        out.append(("sband_seam", box([0, y0 + bh / 2, D / 2 + 0.001], [0.004, bh - 0.06, 0.002])))
        for sx in (-1, 1):
            out.append(("sband_chrome", box([sx * 0.04, y0 + bh - 0.12, D / 2 + 0.006], [0.012, 0.03, 0.012])))
        out.append((wood, box([0, y0 + bh + 0.015, zb + Dc / 2 + 0.01], [W, 0.03, Dc + 0.02])))  # 玻璃櫃底板
        # 玻璃櫃：木框、背板、頂板
        out.append(("sband_caseBack", box([0, y0 + (bh + H) / 2, zb + 0.01], [W - 0.06, H - bh, 0.02])))
        for sx in (-1, 1):
            out.append((wood, box([sx * (W / 2 - 0.02), y0 + (bh + H) / 2, zc], [0.04, H - bh, Dc])))
        out.append((wood, box([0, y0 + H - 0.04, zc], [W, 0.08, Dc])))
        # 玻璃門（兩扇）、玻璃層板
        gy0, gy1 = y0 + bh + 0.03, y0 + H - 0.08
        out.append(("glass", box([0, (gy0 + gy1) / 2, zb + Dc - 0.005], [W - 0.08, gy1 - gy0, 0.008])))
        out.append(("sband_seam", box([0, (gy0 + gy1) / 2, zb + Dc - 0.0], [0.004, gy1 - gy0, 0.004])))
        s1, s2 = y0 + bh + 0.42, y0 + bh + 0.82
        for sy in (s1, s2):
            out.append(("glass", box([0, sy, zc], [W - 0.08, 0.008, Dc - 0.04])))
        bottom = y0 + bh + 0.03
        if self.content == "trophies":
            # 背後的藍白獎狀海報＋獎牌
            out.append(("sband_poster", box([0, bottom + 0.17, zb + 0.025], [W - 0.14, 0.30, 0.006])))
            out.append(("sband_posterBlue", box([0.05, bottom + 0.09, zb + 0.029], [W - 0.3, 0.06, 0.004])))
            out.append(("gold", _disc([-0.30, bottom + 0.20, zb + 0.032], [0, 0, 1], 0.07, 0.008)))
            for i, (x, h) in enumerate(((-0.30, 0.36), (-0.12, 0.42), (0.06, 0.40), (0.24, 0.38))):
                z = zb + 0.17 + (0.04 if i % 2 else 0)
                out.append(("sband_trophyBase", box([x, bottom + 0.05, z], [0.09, 0.10, 0.09])))
                out.append(("gold", cylinder([x, bottom + 0.10, z], [x, bottom + h * 0.45, z], 0.012)))
                cup = trimesh.creation.cone(radius=0.05, height=h * 0.3, sections=14)
                cup.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
                out.append(("gold", cup.apply_translation([x, bottom + h * 0.75, z])))
                out.append(("gold", _sphere([x, bottom + h * 0.47, z], 0.025)))
                out.append(("sband_red", box([x, bottom + h * 0.82, z + 0.03], [0.05, 0.12, 0.006])))  # 紅緞帶
                out.append(("gold", box([x, bottom + h * 0.95, z], [0.02, 0.07, 0.02])))  # 頂上小人
            # 上層：藍色紙箱、木框小卡
            out.append(("sband_posterBlue", box([-0.05, s1 + 0.09, zb + 0.12], [0.55, 0.17, 0.12])))
            out.append(("sband_paper", box([-0.35, s1 + 0.08, zb + 0.18], [0.12, 0.15, 0.02])))
            out.append(("sband_paper", box([0.32, s1 + 0.10, zb + 0.06], [0.14, 0.18, 0.02])))
            out.append(("sband_kraft", box([0.32, s1 + 0.04, zb + 0.12], [0.16, 0.08, 0.02])))
        else:
            # 底層：黑色長獎牌＋白色獎狀；中層：RUB 黑盒、站立的證書；上層：紅色立牌
            out.append(("sband_drumBlack", box([0.10, bottom + 0.11, zb + 0.18], [0.45, 0.22, 0.02])))
            out.append(("sband_paper", box([0.10, bottom + 0.10, zb + 0.192], [0.40, 0.12, 0.004])))
            out.append(("sband_paper", box([-0.25, bottom + 0.12, zb + 0.10], [0.16, 0.24, 0.02])))
            out.append(("sband_drumBlack", box([-0.12, s1 + 0.04, zb + 0.16], [0.32, 0.07, 0.08])))
            out.append(("sband_paper", box([-0.13, s1 + 0.045, zb + 0.201], [0.12, 0.03, 0.002])))
            out.append(("sband_paper", box([0.14, s1 + 0.13, zb + 0.12], [0.15, 0.25, 0.02])))
            out.append(("sband_posterBlue", box([0.30, s1 + 0.11, zb + 0.10], [0.12, 0.21, 0.02])))
            out.append(("sband_red", box([-0.15, s2 + 0.07, zb + 0.10], [0.30, 0.12, 0.02])))
            out.append(("sband_paper", box([0.20, s2 + 0.10, zb + 0.06], [0.22, 0.18, 0.02])))
        return out


# ---------------------------------------------------------------- 聖誕樹


@dataclass
class StageBandXmasTree:
    """白雪聖誕樹（照片 #1752、#2064、#1212、#12652）：一層層堆起來的白色植絨枝葉（裡面透一點綠）、
    掛玫瑰金／金色裝飾球，底下是黑色三腳架。"""

    y0: float = STAGE
    height: float = 1.50
    radius: float = 0.31
    tiers: int = 6
    balls: int = 18

    def parts(self) -> list[Part]:
        y0, H, R = self.y0, self.height, self.radius
        out: list[Part] = []
        stand_h = 0.12
        out.append(("black_metal", cylinder([0, y0, 0], [0, y0 + stand_h + 0.15, 0], 0.02)))
        for k in range(3):
            a = k * 2 * np.pi / 3 + 0.4
            out.append(("black_metal", cylinder([0, y0 + 0.1, 0], [0.28 * np.cos(a), y0 + 0.01, 0.28 * np.sin(a)], 0.009)))
        rng = np.random.default_rng(7)
        base = y0 + stand_h + 0.05
        span = H - stand_h - 0.05
        th = span / self.tiers * 1.7
        for k in range(self.tiers):
            f = k / self.tiers
            r = R * (1 - f * 0.9)
            yb = base + span * f * 0.92
            out.append(("sband_pine", _orient(trimesh.creation.cone(radius=r * 0.8, height=th * 0.9, sections=14), [0, yb + 0.03, 0], [0, 1, 0])))
            out.append(("sband_snow", _orient(trimesh.creation.cone(radius=r * 0.95, height=th * 0.6, sections=12), [0, yb, 0], [0, 1, 0])))
            # 兩圈蓬鬆的雪團（植絨枝葉的末梢），中間露一點灰綠
            for ring, (fr, dy) in enumerate(((0.92, 0.0), (0.6, th * 0.3))):
                m = max(5, int(16 * r * fr / R) + 3)
                for j in range(m):
                    a = j * 2 * np.pi / m + rng.uniform(-0.25, 0.25) + k + ring * 0.5
                    rr = r * fr * rng.uniform(0.85, 1.05)
                    out.append(("sband_snow", _sphere([rr * np.cos(a), yb + dy + rng.uniform(-0.02, 0.05), rr * np.sin(a)], r * rng.uniform(0.15, 0.24) + 0.02)))
        out.append(("sband_snow", _sphere([0, y0 + H - 0.04, 0], 0.05)))
        # 裝飾球：掛在錐面上
        for j in range(self.balls):
            f = rng.uniform(0.05, 0.85)
            yb = base + span * f
            r = R * (1 - f) * 0.92 + 0.02
            a = rng.uniform(0, 2 * np.pi)
            mat = "sband_copper" if j % 3 else "sband_goldBall"
            out.append((mat, _sphere([r * np.cos(a), yb, r * np.sin(a)], rng.uniform(0.03, 0.045))))
        return out


# ---------------------------------------------------------------- 講台


@dataclass
class StageBandPodium:
    """淺灰木紋講台／報到桌（照片 #156、#320、#12060、#12016）：兩側板與背板高出桌面、側板前上角圓弧，
    正面上半兩個抽屜，下半是開放格（一格塞著四片黃色坐墊、一格放紙盒）；側面（+x）貼紅色菱形「春」字貼紙。
    桌上：右邊 iPad 立架、左後藍色「報到」立牌、中間小木畫架、兩支鼓棒。正面（抽屜）朝 +z。"""

    y0: float = STAGE
    width: float = 0.95
    depth: float = 0.45
    height: float = 0.95
    lip: float = 0.12  # 側板、背板高出桌面

    def parts(self) -> list[Part]:
        y0, W, D, H, lip = self.y0, self.width, self.depth, self.height, self.lip
        wd, out = "sband_podium", []
        t = 0.025
        for sx in (-1, 1):
            x = sx * (W / 2 - t / 2)
            out.append((wd, box([x, y0 + H / 2, 0], [t, H, D])))
            out.append((wd, box([x, y0 + H + lip / 2, -0.06], [t, lip, D - 0.12])))
            out.append((wd, cylinder([x - t / 2, y0 + H, D / 2 - lip], [x + t / 2, y0 + H, D / 2 - lip], lip, 16)))
        out.append((wd, box([0, y0 + (H + lip) / 2, -D / 2 + t / 2], [W - 2 * t, H + lip, t])))  # 背板
        out.append((wd, box([0, y0 + H - 0.01, 0], [W - 2 * t, 0.02, D - 2 * t])))  # 桌面
        # 抽屜（上：薄、下：厚），面板略凸、下緣一道暗縫
        for yc, hh in ((H - 0.10, 0.15), (H - 0.32, 0.26)):
            out.append((wd, box([0, y0 + yc, D / 2 - 0.01], [W - 2 * t - 0.006, hh, 0.03])))
            out.append(("sband_seam", box([0, y0 + yc - hh / 2 - 0.004, D / 2 - 0.006], [W - 2 * t, 0.008, 0.02])))
        out.append((wd, box([0, y0 + H - 0.47, 0], [W - 2 * t, 0.02, D - 2 * t])))  # 開放格頂板
        out.append((wd, box([0, y0 + 0.04, 0], [W - 2 * t, 0.02, D - 2 * t])))  # 底板
        out.append(("sband_seam", box([0, y0 + 0.015, D / 2 - 0.04], [W - 2 * t, 0.03, 0.02])))
        out.append((wd, box([0, y0 + (H - 0.47) / 2 + 0.02, 0], [0.02, H - 0.51, D - 2 * t])))  # 中隔板
        # 左格：四片黃色坐墊（凸出一點），右格：紙盒
        for k in range(4):
            out.append(("sband_cushion", box([-W / 4, y0 + 0.07 + k * 0.035, 0.04], [0.36, 0.03, 0.38])))
        out.append(("sband_kraft", box([W / 4, y0 + 0.13, 0.0], [0.28, 0.18, 0.28])))
        # 「春」貼紙：側面（+x）
        out.append(("sband_red", _diamond([W / 2 + 0.002, y0 + 0.70, 0.02], [1, 0, 0], 0.20, 0.003)))
        out.append(("sband_goldPaper", _diamond([W / 2 + 0.004, y0 + 0.70, 0.02], [1, 0, 0], 0.11, 0.002)))
        top = y0 + H
        # iPad 立架：底座、斜桿、平板（螢幕朝 +z、往後仰）
        ix, iz = 0.20, -0.02
        out.append(("sband_drumBlack", box([ix, top + 0.006, iz], [0.12, 0.012, 0.12])))
        out.append(("sband_drumBlack", cylinder([ix, top + 0.01, iz - 0.03], [ix, top + 0.16, iz - 0.05], 0.01)))
        ez = np.array([0, np.sin(0.35), np.cos(0.35)])
        ey = np.array([0, np.cos(0.35), -np.sin(0.35)])
        ex = np.array([1.0, 0, 0])
        pc = np.array([ix, top + 0.25, iz - 0.03])
        out.append(("sband_drumBlack", _frame_box(pc, ex, ey, ez, [0.25, 0.18, 0.01])))
        out.append(("sband_lcd", _frame_box(pc + ez * 0.0055, ex, ey, ez, [0.23, 0.16, 0.002])))
        # 「報到」藍色立牌（A 字型）
        for s in (-1, 1):
            m = box([0, 0.08, 0], [0.24, 0.16, 0.006])
            m.apply_transform(trimesh.transformations.rotation_matrix(s * 0.25, [1, 0, 0]))
            out.append(("sband_signBlue", m.apply_translation([-0.27, top, -0.08 + s * 0.02])))
        out.append(("sband_paper", box([-0.27, top + 0.09, -0.04], [0.16, 0.05, 0.004], 0.0).apply_transform(
            trimesh.transformations.rotation_matrix(0.25, [1, 0, 0], point=[-0.27, top + 0.09, -0.04]))))
        # 小木畫架
        for s in (-1, 1):
            out.append(("sband_easel", cylinder([-0.03 + s * 0.05, top, 0.0], [-0.03, top + 0.24, -0.04], 0.006)))
        out.append(("sband_easel", cylinder([-0.03, top, -0.10], [-0.03, top + 0.22, -0.045], 0.005)))
        out.append(("sband_easel", box([-0.03, top + 0.06, -0.005], [0.12, 0.012, 0.03])))
        # 兩支鼓棒（斜靠在背板上）
        for k in (0, 1):
            out.append(("sband_easel", cylinder([0.02 + k * 0.05, top + 0.005, 0.02], [0.08 + k * 0.03, top + 0.33, -D / 2 + 0.04], 0.007)))
        return out


# ---------------------------------------------------------------- 懶骨頭沙發


def _clip(p, d, w, h):
    """線段 p→p+d 裁到 [0,w]×[0,h]（Liang–Barsky）；回傳 (q0, q1) 或 None。"""
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-d[0], p[0]), (d[0], w - p[0]), (-d[1], p[1]), (d[1], h - p[1])):
        if abs(pk) < 1e-12:
            if qk < 0:
                return None
            continue
        r = qk / pk
        if pk < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
    if t1 - t0 < 1e-3:
        return None
    return p + d * t0, p + d * t1


def _weave(w: float, h: float, s: float, phase: float = 0.0) -> list:
    """格紋：45° 的平行長線（間距 s）＋相鄰長線之間交錯的短橫線，像斜放的磚牆（照片 #2832）。回傳 2D 線段。"""
    segs = []
    u = np.array([1.0, 1.0]) / np.sqrt(2)
    nrm = np.array([-1.0, 1.0]) / np.sqrt(2)
    L = w + h
    for i in range(-int(L / s) - 2, int(L / s) + 3):
        o = nrm * (i * s + phase)
        c = _clip(o - u * L * 2, u * L * 4, w, h)
        if c:
            segs.append(c)
        # 這條線到下一條線之間的短橫線，每 1.4 s 一條，奇偶列錯開半格
        for j in range(-int(2 * L / s) - 2, int(2 * L / s) + 3):
            a = o + u * (j * 1.4 * s + (0.7 * s if i % 2 else 0))
            c = _clip(a, nrm * s, w, h)
            if c:
                segs.append(c)
    return segs


@dataclass
class StageBandLazySofa:
    """藍色格紋懶骨頭沙發（照片 #2832、#13348、#13480、#13300）：灰藍色布面、白灰色斜磚格紋，
    一長條軟軟的座墊＋靠背（靠牆），邊角圓鼓。在舞台外、左牆邊的地板上（y0＝0）。正面朝 +z。"""

    y0: float = 0.0
    width: float = 1.40  # x，沿牆
    depth: float = 0.85
    seat_h: float = 0.42
    back_h: float = 0.75
    back_t: float = 0.30

    def parts(self) -> list[Part]:
        y0, W, D, sh, bh, bt = self.y0, self.width, self.depth, self.seat_h, self.back_h, self.back_t
        cloth, line = "sband_bean", "sband_beanLine"
        zb, zf = -D / 2, D / 2
        out: list[Part] = []
        rs = 0.10  # 座墊前上緣圓角
        out.append((cloth, box([0, y0 + (sh - rs) / 2, (zb + bt + zf) / 2], [W, sh - rs, zf - zb - bt])))
        out.append((cloth, box([0, y0 + sh - rs / 2, (zb + bt + zf - rs) / 2], [W, rs, zf - zb - bt - rs])))
        out.append((cloth, cylinder([-W / 2, y0 + sh - rs, zf - rs], [W / 2, y0 + sh - rs, zf - rs], rs, 16)))
        rb = bt / 2  # 靠背上緣圓角
        out.append((cloth, box([0, y0 + (bh - rb) / 2, zb + bt / 2], [W, bh - rb, bt])))
        out.append((cloth, cylinder([-W / 2, y0 + bh - rb, zb + rb], [W / 2, y0 + bh - rb, zb + rb], rb, 16)))
        # 格紋：貼在正面、座墊頂、靠背正面、兩端面
        faces = [
            (np.array([-W / 2, y0 + 0.01, zf]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0]), W, sh - rs - 0.01),
            (np.array([-W / 2, y0 + sh, zf - rs]), np.array([1.0, 0, 0]), np.array([0, 0, -1.0]), np.array([0, 1.0, 0]), W, zf - rs - zb - bt),
            (np.array([-W / 2, y0 + sh, zb + bt]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0]), W, bh - rb - sh),
        ]
        for sx in (-1, 1):  # 兩端面：座墊那段（整個深度、到座高）＋靠背那段（座高以上）
            A, B, N = np.array([0, 0, 1.0]), np.array([0, 1.0, 0]), np.array([sx * 1.0, 0, 0])
            faces.append((np.array([sx * W / 2, y0 + 0.01, zb]), A, B, N, D - rs, sh - 0.02))
            faces.append((np.array([sx * W / 2, y0 + sh - 0.01, zb]), A, B, N, bt - 0.01, bh - rb - sh))
        for k, (O, A, B, N, w, h) in enumerate(faces):
            for q0, q1 in _weave(w, h, 0.17, 0.05 * k):
                d = q1 - q0
                L = np.linalg.norm(d)
                if L < 0.02:
                    continue
                dir3 = A * d[0] / L + B * d[1] / L
                c = O + A * (q0[0] + q1[0]) / 2 + B * (q0[1] + q1[1]) / 2 + N * 0.003
                out.append((line, _frame_box(c, dir3, np.cross(N, dir3), N, [L, 0.016, 0.004])))
        return out


@dataclass
class StageBandAwardBoard:
    """比賽獎金看板（照片 #60、#24、#156）：粉紅到淺藍漸層邊框、中間白底、上緣一條藍字，靠著電視櫃斜放。
    正面朝 +z，底部離舞台 y0 以上；tilt 是往後靠的角度（弧度）。"""

    y0: float = STAGE
    width: float = 0.62
    height: float = 0.50
    tilt: float = 0.18

    def parts(self) -> list[Part]:
        W, H = self.width, self.height
        out: list[Part] = [
            ("sband_boardPink", box([-W / 4, H / 2, 0], [W / 2, H, 0.012])),
            ("sband_boardBlue", box([W / 4, H / 2, 0], [W / 2, H, 0.012])),
            ("sband_paper", box([0, H * 0.45, 0.007], [W * 0.8, H * 0.6, 0.003])),
            ("sband_posterBlue", box([0, H * 0.86, 0.007], [W * 0.75, H * 0.06, 0.003])),
            ("sband_red", box([0, H * 0.45, 0.009], [W * 0.35, H * 0.12, 0.002])),
        ]
        T = trimesh.transformations.rotation_matrix(-self.tilt, [1, 0, 0])
        T[:3, 3] = [0, self.y0, 0]
        return [(m, g.apply_transform(T)) for m, g in out]


# ---------------------------------------------------------------- 收納櫃牆


@dataclass
class StageBandCabinetWall:
    """木紋收納櫃牆（照片 #2832、#2916、#2280、#1644、#12028、#360）：舞台左右兩面牆是整排嵌牆的淺木紋櫃門，
    門寬約 0.34 m（直縫），離地約 1.07 m 一條橫向的鋁色拉手條把上下門分開，每兩扇門中間的縫旁邊上下各一顆銀色鎖頭。
    牆面本身用純色（wall_zones 的 srgb），這裡只做凸出牆面幾公釐的縫、拉手條、鎖頭和左牆的壁掛螢幕。
    原點在牆面中點、正面朝 +z（清單 wall: true 貼牆）；位置都從本地 −x 端量起（公尺）。
    seams：全高直縫；low_seams：只在拉手條下面的直縫；knobs：鎖頭所在的縫；hseams：[x0, x1, 高] 另外的橫縫；
    monitor：[x 中心, 高中心, 寬, 高] 壁掛螢幕（沒有就空）。"""

    length: float = 4.87
    height: float = 2.33
    seam_h: float = 1.07
    seams: list = field(default_factory=list)
    low_seams: list = field(default_factory=list)
    knobs: list = field(default_factory=list)
    hseams: list = field(default_factory=list)
    monitor: list = field(default_factory=list)

    def parts(self) -> list[Part]:
        L, H, sh = self.length, self.height, self.seam_h
        x = lambda s: s - L / 2
        out: list[Part] = []
        for s in self.seams:  # 門縫：5 mm 寬的深色細條，凸出牆面 4 mm
            out.append(("sband_doorSeam", box([x(s), H / 2, 0.002], [0.005, H, 0.004])))
        for s in self.low_seams:
            out.append(("sband_doorSeam", box([x(s), (sh - 0.01) / 2, 0.002], [0.005, sh - 0.01, 0.004])))
        out.append(("sband_pullBar", box([0, sh, 0.003], [L, 0.016, 0.006])))  # 上下門之間的鋁色拉手條
        for x0, x1, h in self.hseams:
            out.append(("sband_doorSeam", box([x((x0 + x1) / 2), h, 0.002], [x1 - x0, 0.005, 0.004])))
        for s in self.knobs:  # 鎖頭：縫旁 2.5 cm，上門在拉手條上面、下門在下面
            for dy in (0.05, -0.06):
                out.append(("sband_chrome", cylinder([x(s) + 0.025, sh + dy, 0.0], [x(s) + 0.025, sh + dy, 0.014], 0.011, 16)))
        if self.monitor:  # 壁掛螢幕：銀框、黑色螢幕、下緣一條較寬的銀色底框
            c, hc, w, h = self.monitor
            out.append(("sband_chrome", box([x(c), hc, 0.018], [w, h, 0.036])))
            out.append(("sband_tvScreen", box([x(c), hc + 0.02, 0.037], [w - 0.03, h - 0.07, 0.003])))
        return out
