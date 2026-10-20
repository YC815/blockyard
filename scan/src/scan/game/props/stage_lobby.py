"""小舞台大廳（舞台以外）的物件：黑板角落（綠黑板＋三角旗＋常春藤、橘色楓樹、木箱＋白鴨玩偶、薰衣草盆栽、白籬笆盒）、
包著電視的圓柱、灰色木條長椅、入口小房間（傘架、AED 箱、紅龍柱）。壁畫、海報用照片方塊（片段裡的 PhotoBox）。
原點在物件正下方地面、正面朝 +z、單位公尺；材質前綴 slobby_。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def _plate(poly_xy, z0: float, t: float) -> trimesh.Trimesh:
    """XY 平面的多邊形（正面朝 +z）擠出厚 t 的薄片，背面在 z0。"""
    from shapely.geometry import Polygon

    m = trimesh.creation.extrude_polygon(Polygon(poly_xy), t)
    m.apply_translation([0, 0, z0])
    return m


def _blob(c, r, sx=1.0, sy=1.0, sz=1.0, sub: int = 1) -> trimesh.Trimesh:
    """壓扁／拉長的低面數球。"""
    m = trimesh.creation.icosphere(sub, r)
    m.apply_scale([sx, sy, sz])
    m.apply_translation(c)
    return m


@dataclass
class StageLobbyPanel:
    """萬用薄板：黑板旁的黑色面板、壁畫的木邊條。正面朝 +z，背面貼 z=0。"""

    width: float = 1.0
    height: float = 1.0
    depth: float = 0.02
    y0: float = 0.0
    mat: str = "slobby_wood"

    def parts(self) -> list[Part]:
        return [(self.mat, box([0, self.y0 + self.height / 2, self.depth / 2], [self.width, self.height, self.depth]))]


@dataclass
class StageLobbyChalkboard:
    """「有些小確幸」綠色黑板：淺木框、墨綠板面（字由照片方塊貼）、上緣一串白色三角旗（掛繩下垂）、
    左右上角垂下的常春藤（照片 #10012、#16112、#16120、#5208）。背面貼牆在 z=0，正面朝 +z；back：板子後面補一塊牆色，牆不平時蓋住縫。"""

    width: float = 1.95
    height: float = 2.13
    y0: float = 0.15
    frame: float = 0.08
    depth: float = 0.045  # 綠板面厚（正面離牆）
    frame_d: float = 0.07  # 木框凸出牆
    flags: int = 7
    back: float = 0.12

    def parts(self) -> list[Part]:
        W, H, y0, f = self.width, self.height, self.y0, self.frame
        out: list[Part] = [("slobby_board", box([0, y0 + H / 2, self.depth / 2], [W - 0.02, H - 0.02, self.depth]))]
        fd = self.frame_d
        for sx in (-1, 1):
            out.append(("slobby_wood", box([sx * (W / 2 - f / 2), y0 + H / 2, fd / 2], [f, H, fd])))
        for yy in (y0 + f / 2, y0 + H - f / 2):
            out.append(("slobby_wood", box([0, yy, fd / 2], [W - 2 * f, f, fd])))
        if self.back > 0:
            out.append(("slobby_wall", box([0, y0 + H / 2, -self.back / 2], [W, H, self.back])))
        # 三角旗：掛繩從左上 1/5 處拉到右上角，中間下垂；白色五角形旗子（上平、下尖）
        xa, xb = -W / 2 + 0.28, W / 2 - 0.08
        ytop = y0 + H - 0.24
        sag = 0.10
        zf = fd + 0.01
        n = 40
        xs = np.linspace(xa, xb, n)
        ys = ytop - sag * (1 - ((xs - (xa + xb) / 2) / ((xb - xa) / 2)) ** 2)
        for (x0, y_0), (x1, y_1) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
            out.append(("slobby_string", cylinder([x0, y_0, zf], [x1, y_1, zf], 0.004, 4)))
        fw, fh = 0.17, 0.30
        for k in range(self.flags):
            t = (k + 0.5) / self.flags
            x = xa + t * (xb - xa)
            y = ytop - sag * (1 - (2 * t - 1) ** 2)
            poly = [(x - fw / 2, y), (x + fw / 2, y), (x + fw / 2, y - fh * 0.72), (x, y - fh), (x - fw / 2, y - fh * 0.72)]
            out.append(("slobby_flag", _plate(poly, zf - 0.002, 0.004)))
        # 常春藤：左右上角各一叢，往下垂
        rng = np.random.default_rng(7)
        for cx, drop in ((-W / 2 + 0.12, 0.55), (W / 2 - 0.18, 0.75)):
            for i in range(26):
                yy = y0 + H - 0.02 - rng.uniform(0, 1) ** 1.6 * drop
                xx = cx + rng.normal(0, 0.08) * (1 - (y0 + H - yy) / drop * 0.5)
                mat = "slobby_ivy" if i % 3 else "slobby_ivy2"
                out.append((mat, _blob([xx, yy, fd + 0.03 + rng.uniform(0, 0.04)], rng.uniform(0.035, 0.06), 1.2, 1.0, 0.45, 0)))
        return out


@dataclass
class StageLobbyMapleTree:
    """橘色楓樹（裝飾假樹）：細樹幹＋幾根斜枝，枝頭一團團橘、紅橘色葉片，掛著白色許願卡；
    樹腳一個灰色小盆（照片 #10528、#10012、#5460）。"""

    height: float = 1.85
    crown_r: float = 0.40
    crown_bottom: float = 0.40
    seed: int = 3

    def parts(self) -> list[Part]:
        rng = np.random.default_rng(self.seed)
        H, R, cb = self.height, self.crown_r, self.crown_bottom
        out: list[Part] = [("slobby_pot", cylinder([0, 0, 0], [0, 0.22, 0], 0.13, 14)),
                           ("slobby_trunk", cylinder([0, 0.2, 0], [0.02, H - 0.25, -0.01], 0.03, 8))]
        tips = []
        for i in range(7):
            a = i / 7 * 2 * np.pi + rng.uniform(-0.3, 0.3)
            y0 = rng.uniform(0.6, 1.3)
            tip = np.array([np.cos(a) * R * 0.8, min(H - 0.15, y0 + rng.uniform(0.3, 0.55)), np.sin(a) * R * 0.8])
            out.append(("slobby_trunk", cylinder([0.01, y0, 0], tip, 0.014, 6)))
            tips.append(tip)
        cy = (cb + H) / 2
        hy = (H - cb) / 2
        mats = ["slobby_leaf_a", "slobby_leaf_b", "slobby_leaf_c"]
        for i in range(150):
            while True:
                p = rng.uniform(-1, 1, 3)
                if p @ p < 1:
                    break
            c = np.array([p[0] * R, cy + p[1] * hy, p[2] * R])
            if i < len(tips):
                c = tips[i]
            out.append((mats[i % 3] if i % 7 else "slobby_leaf_b", _blob(c, rng.uniform(0.05, 0.085), 1.3, 0.6, 1.2, 1)))
        for i in range(24):  # 白色許願卡
            p = rng.uniform(-1, 1, 3)
            c = np.array([p[0] * R * 1.05, cy + p[1] * hy * 0.9, p[2] * R * 1.05])
            out.append(("slobby_card", box(c, [0.07, 0.09, 0.004], rng.uniform(0, np.pi))))
        return out


@dataclass
class StageLobbyCrate:
    """開口朝前的淺色木箱（裡面靠著一塊小黑板），上面坐一隻白色鴨子玩偶（橘嘴）、旁邊一小盆白花（照片 #10528、#10432、#5544）。"""

    width: float = 0.34
    depth: float = 0.30
    height: float = 0.42
    t: float = 0.018
    duck: bool = True

    def parts(self) -> list[Part]:
        w, d, h, t = self.width, self.depth, self.height, self.t
        out: list[Part] = [
            ("slobby_wood", box([0, h - t / 2, 0], [w, t, d])),
            ("slobby_wood", box([0, t / 2, 0], [w, t, d])),
            ("slobby_wood", box([-w / 2 + t / 2, h / 2, 0], [t, h, d])),
            ("slobby_wood", box([w / 2 - t / 2, h / 2, 0], [t, h, d])),
            ("slobby_wood_dark", box([0, h / 2, -d / 2 + 0.004], [w - 2 * t, h - 2 * t, 0.008])),
        ]
        # 箱子裡斜靠的小黑板（木框）
        sb = box([0, 0, 0], [w * 0.62, h * 0.55, 0.012])
        T = trimesh.transformations.rotation_matrix(-0.18, [1, 0, 0])
        T[:3, 3] = [0.02, t + h * 0.3, -0.03]
        sb.apply_transform(T)
        out.append(("slobby_wood", sb))
        sc = box([0, 0, 0.007], [w * 0.5, h * 0.44, 0.004])
        sc.apply_transform(T)
        out.append(("slobby_chalk", sc))
        if self.duck:  # 白鴨：圓胖身體、頭、橘色扁嘴、黑眼睛
            by, k = 0.13, 1.3  # 鴨子在自己的座標做好，放大 k 倍後放到箱頂
            duck = [("slobby_plush", _blob([-0.02, by, 0.0], 0.15, 1.05, 0.9, 0.9, 2)),
                    ("slobby_plush", _blob([0.0, by + 0.17, 0.04], 0.1, 1.0, 1.0, 0.95, 2)),
                    ("slobby_beak", _blob([0.0, by + 0.14, 0.14], 0.045, 1.4, 0.45, 1.0, 1))]
            for sx in (-1, 1):
                duck.append(("black_metal", _blob([sx * 0.045, by + 0.2, 0.13], 0.012, 1, 1, 0.6, 1)))
                duck.append(("slobby_plush", _blob([sx * 0.15, by - 0.02, 0.03], 0.05, 0.6, 1.0, 1.0, 1)))  # 翅膀
            for mat, m in duck:
                m.apply_scale(k)
                m.apply_translation([0, h - 0.02, 0])
                out.append((mat, m))
            # 白花小盆
            out.append(("slobby_pot_white", cylinder([w / 2 - 0.06, h, -0.08], [w / 2 - 0.06, h + 0.08, -0.08], 0.045, 10)))
            rng = np.random.default_rng(5)
            for i in range(7):
                out.append(("slobby_flower" if i % 2 else "slobby_stem", _blob([w / 2 - 0.06 + rng.normal(0, 0.04), h + 0.12 + rng.uniform(0, 0.08), -0.08 + rng.normal(0, 0.04)], 0.035, 1, 0.8, 1, 1)))
        return out


@dataclass
class StageLobbyLavender:
    """地上的黑色小盆薰衣草（灰綠細葉、淡紫花穗），pots 盆沿 x 排（照片 #10528、#16120）。"""

    pots: int = 2
    gap: float = 0.17
    height: float = 0.42

    def parts(self) -> list[Part]:
        out: list[Part] = []
        rng = np.random.default_rng(11)
        for k in range(self.pots):
            x0 = (k - (self.pots - 1) / 2) * self.gap
            out.append(("slobby_pot", cylinder([x0, 0, 0], [x0, 0.13, 0], 0.07, 12)))
            out.append(("slobby_soil", cylinder([x0, 0.13, 0], [x0, 0.135, 0], 0.065, 12)))
            for i in range(16):
                a, r = rng.uniform(0, 2 * np.pi), rng.uniform(0, 0.05)
                top = np.array([x0 + np.cos(a) * (r + 0.08), self.height * rng.uniform(0.75, 1.05), np.sin(a) * (r + 0.08)])
                base = np.array([x0 + np.cos(a) * r * 0.5, 0.13, np.sin(a) * r * 0.5])
                out.append(("slobby_stem", cylinder(base, top, 0.004, 4)))
                out.append(("slobby_lavender", cylinder(top - (top - base) * 0.22, top, 0.011, 5)))
        return out


@dataclass
class StageLobbyFenceBox:
    """白色小籬笆圍成的矮盒：一圈尖頭白板條，裡面躺一隻白色玩偶，前面立一塊白色「T-school 臺北市政府教育局」牌子（藍色標誌）
    和一塊黑色小字卡（照片 #10528、#10432、#5544）。"""

    width: float = 0.48
    depth: float = 0.34
    fence_h: float = 0.14

    def parts(self) -> list[Part]:
        w, d, fh = self.width, self.depth, self.fence_h
        out: list[Part] = [("slobby_fence", box([0, 0.01, 0], [w, 0.02, d]))]
        for z in (-d / 2, d / 2):
            out.append(("slobby_fence", box([0, 0.05, z], [w, 0.02, 0.012])))
            out.append(("slobby_fence", box([0, fh - 0.04, z], [w, 0.02, 0.012])))
            for x in np.arange(-w / 2 + 0.015, w / 2, 0.04):
                out.append(("slobby_fence", _plate([(x - 0.012, 0), (x + 0.012, 0), (x + 0.012, fh - 0.012), (x, fh), (x - 0.012, fh - 0.012)], z - 0.004, 0.008)))
        for x in (-w / 2, w / 2):
            out.append(("slobby_fence", box([x, 0.05, 0], [0.012, 0.02, d])))
            out.append(("slobby_fence", box([x, fh - 0.04, 0], [0.012, 0.02, d])))
            for z in np.arange(-d / 2 + 0.03, d / 2, 0.04):
                out.append(("slobby_fence", box([x, (fh - 0.01) / 2, z], [0.008, fh - 0.01, 0.024])))
        # 躺著的白色玩偶
        out.append(("slobby_plush", _blob([0.06, 0.12, -0.02], 0.14, 1.3, 0.6, 0.85, 2)))
        out.append(("slobby_plush", _blob([0.2, 0.15, 0.0], 0.08, 1, 0.9, 1, 1)))
        # 白色牌子（略往後仰）＋黑色字卡
        sg = box([0, 0, 0], [0.34, 0.24, 0.006])
        T = trimesh.transformations.rotation_matrix(-0.25, [1, 0, 0])
        T[:3, 3] = [-0.05, 0.27, d / 2 - 0.06]
        sg.apply_transform(T)
        out.append(("slobby_sign", sg))
        lg = box([-0.06, 0.04, 0.004], [0.07, 0.07, 0.002])
        lg.apply_transform(T)
        out.append(("slobby_sign_blue", lg))
        bk = box([-0.06, 0.15, d / 2 - 0.03], [0.13, 0.17, 0.01])
        out.append(("slobby_chalk", bk))
        return out


@dataclass
class StageLobbyTvColumn:
    """大廳右側的落地圓柱：淺灰紫色細紋外皮、腳下深色踢腳圈，正面掛一台直立的黑色電視（照片 #16112、#4464、#14620）。
    原點在圓柱中心；電視在 +z 側，tv_x 是電視沿 x 的偏移。"""

    radius: float = 0.52
    height: float = 2.55
    tv_w: float = 0.58
    tv_h: float = 0.96
    tv_y0: float = 1.36
    tv_z: float = 0.55  # 電視正面離圓柱中心
    tv_x: float = 0.08
    tv_d: float = 0.06

    def parts(self) -> list[Part]:
        r = self.radius
        out: list[Part] = [("slobby_col", cylinder([0, 0, 0], [0, self.height, 0], r, 40)),
                           ("slobby_col_base", cylinder([0, 0, 0], [0, 0.08, 0], r + 0.008, 40))]
        zf = self.tv_z
        cx, cy = self.tv_x, self.tv_y0 + self.tv_h / 2
        out.append(("slobby_tv_frame", box([cx, cy, zf - self.tv_d / 2], [self.tv_w, self.tv_h, self.tv_d])))
        out.append(("slobby_tv_screen", box([cx, cy, zf + 0.001], [self.tv_w - 0.03, self.tv_h - 0.03, 0.004])))
        out.append(("slobby_tv_frame", box([cx, cy, zf - self.tv_d - 0.05], [0.3, 0.3, 0.1])))  # 壁掛架
        return out


@dataclass
class StageLobbyBench:
    """灰色木條長椅：四條木紋塑木板條（中間留縫）、兩端各一組深灰方管腳（前後兩支略外斜、上下橫桿），
    中間一根縱向橫樑（照片 #6892、#8836、#3852）。長邊沿 x。"""

    length: float = 1.70
    depth: float = 0.37
    seat_h: float = 0.50
    slats: int = 4
    slat_t: float = 0.035
    leg: float = 0.045
    leg_in: float = 0.17  # 腳離端點

    def parts(self) -> list[Part]:
        L, D, sh, n, t = self.length, self.depth, self.seat_h, self.slats, self.slat_t
        gap = 0.012
        sw = (D - gap * (n - 1)) / n
        out: list[Part] = []
        for i in range(n):
            z = -D / 2 + sw / 2 + i * (sw + gap)
            out.append(("slobby_bench", box([0, sh - t / 2, z], [L, t, sw])))
        g = self.leg
        ytop = sh - t
        splay = 0.07  # 腳往兩端外斜（照片 #6892）
        for sx in (-1, 1):
            x = sx * (L / 2 - self.leg_in)
            for sz in (-1, 1):
                zz = sz * (D / 2 - 0.05)
                top = np.array([x, ytop, zz])
                foot = np.array([x + sx * splay, 0.0, zz])
                m = box([0, 0, 0], [g, np.linalg.norm(top - foot), g])
                ang = np.arctan2(foot[0] - top[0], top[1] - foot[1])
                T = trimesh.transformations.rotation_matrix(ang, [0, 0, 1])
                T[:3, 3] = (top + foot) / 2
                m.apply_transform(T)
                out.append(("slobby_bench_leg", m))
            out.append(("slobby_bench_leg", box([x, ytop - g / 2, 0], [g, g, D - 0.06])))
            out.append(("slobby_bench_leg", box([x + sx * splay, g / 2, 0], [g, g, D - 0.06])))
        out.append(("slobby_bench_leg", box([0, ytop - 0.03, 0], [L - 2 * self.leg_in, 0.05, 0.04])))
        return out


@dataclass
class StageLobbyUmbrellaStand:
    """黑色鐵線傘架：四角立柱、上中兩圈框、分格、底盤＋小輪；插著各色長傘（勾柄）與摺傘（照片 #7552、#7700、#7300）。正面朝 +z，長邊沿 x。"""

    width: float = 0.48
    depth: float = 0.28
    height: float = 0.52
    seed: int = 2

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        r = 0.006
        out: list[Part] = []
        cs = [(sx * w / 2, sz * d / 2) for sx in (-1, 1) for sz in (-1, 1)]
        for x, z in cs:
            out.append(("black_metal", cylinder([x, 0.04, z], [x, h, z], r * 1.4, 6)))
            out.append(("black_metal", cylinder([x, 0.0, z], [x, 0.04, z], 0.015, 8)))
        for y in (h, h * 0.55, 0.06):
            for (x0, z0), (x1, z1) in ((cs[0], cs[1]), (cs[2], cs[3]), (cs[0], cs[2]), (cs[1], cs[3])):
                out.append(("black_metal", cylinder([x0, y, z0], [x1, y, z1], r, 5)))
        for x in np.linspace(-w / 2, w / 2, 4)[1:-1]:
            out.append(("black_metal", cylinder([x, h, -d / 2], [x, h, d / 2], r, 5)))
        out.append(("black_metal", box([0, 0.06, 0], [w, 0.01, d])))
        rng = np.random.default_rng(self.seed)
        mats = ["slobby_umb_black", "slobby_umb_yellow", "slobby_umb_navy", "slobby_umb_pink", "slobby_umb_white", "slobby_umb_black", "slobby_umb_navy"]
        for i in range(18):
            bx, bz = rng.uniform(-w / 2 + 0.04, w / 2 - 0.04), rng.uniform(-d / 2 + 0.04, d / 2 - 0.04)
            long = i % 3 != 2
            top_y = rng.uniform(0.8, 0.98) if long else rng.uniform(0.35, 0.5)
            tip = np.array([bx + rng.normal(0, 0.05), top_y, bz + rng.normal(0, 0.04)])
            base = np.array([bx, 0.07, bz])
            mat = mats[i % len(mats)]
            out.append((mat, cylinder(base, tip, 0.028 if long else 0.035, 8)))
            if long:  # 勾柄
                out.append(("slobby_umb_black", cylinder(tip, tip + [0, 0.08, 0], 0.008, 5)))
                out.append(("slobby_umb_black", cylinder(tip + [0, 0.08, 0], tip + [0.05, 0.1, 0], 0.008, 5)))
        return out


@dataclass
class StageLobbyAed:
    """落地 AED 箱：白色箱體＋底座，上半是透明窗、裡面一台黃色 AED，窗上緣紅色標頭（「自動體外心臟電擊去顫器」），
    下半貼紅白操作說明；頂上放一個白色收納盒（粉紅色用品）。右側（+x）立一個黃色「小心地滑」牌、後面一支紅色滅火器（照片 #7552、#7540、#6748）。"""

    width: float = 0.40
    depth: float = 0.24
    height: float = 1.22
    extras: bool = True

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        zf = d / 2
        out: list[Part] = [
            ("slobby_aed_white", box([0, 0.03, 0], [w + 0.06, 0.06, d + 0.06])),
            ("slobby_aed_white", box([0, (0.06 + h) / 2, 0], [w, h - 0.06, d])),
            ("slobby_aed_red", box([0, h - 0.07, zf + 0.004], [w - 0.04, 0.1, 0.008])),
            ("slobby_aed_inner", box([0, 0.84, zf - 0.12], [w - 0.06, 0.42, 0.01])),
            ("slobby_aed_yellow", box([0, 0.82, zf - 0.065], [w * 0.6, 0.32, 0.09])),
            ("glass", box([0, 0.84, zf + 0.002], [w - 0.06, 0.42, 0.004])),
            ("slobby_aed_sticker", box([0, 0.36, zf + 0.003], [w - 0.06, 0.48, 0.006])),
            ("slobby_aed_red", box([0, 0.57, zf + 0.007], [w - 0.1, 0.05, 0.004])),
            ("slobby_aed_white", box([0, h + 0.07, 0], [w - 0.04, 0.14, d - 0.04])),
            ("slobby_pink", box([0.05, h + 0.17, 0.01], [0.16, 0.08, 0.12])),
        ]
        if self.extras:
            x = w / 2 + 0.14
            out.append(("slobby_ext_red", cylinder([x, 0, -0.03], [x, 0.42, -0.03], 0.065, 12)))
            out.append(("black_metal", cylinder([x, 0.42, -0.03], [x, 0.5, -0.03], 0.02, 6)))
            for s in (-1, 1):  # 黃色 A 字牌：兩片往外斜
                pl = box([0, 0, 0], [0.28, 0.6, 0.015])
                T = trimesh.transformations.rotation_matrix(s * 0.17, [1, 0, 0])
                T[:3, 3] = [x, 0.3, 0.06 + s * 0.05]
                pl.apply_transform(T)
                out.append(("slobby_wetsign", pl))
        return out


@dataclass
class StageLobbyStanchions:
    """紅龍柱：兩支黑色立柱（圓底盤、柱頂收帶盒），中間拉一條藍色伸縮帶（照片 #7700、#7396、#3960）。兩柱沿 x 相距 length。"""

    length: float = 0.75
    height: float = 0.95
    belt_y: float = 0.86

    def parts(self) -> list[Part]:
        out: list[Part] = []
        for sx in (-1, 1):
            x = sx * self.length / 2
            out.append(("black_metal", cylinder([x, 0, 0], [x, 0.02, 0], 0.17, 20)))
            out.append(("black_metal", cylinder([x, 0.02, 0], [x, self.height - 0.1, 0], 0.03, 12)))
            out.append(("black_metal", cylinder([x, self.height - 0.1, 0], [x, self.height, 0], 0.038, 12)))
        out.append(("slobby_belt", box([0, self.belt_y, 0], [self.length - 0.07, 0.05, 0.004])))
        return out
