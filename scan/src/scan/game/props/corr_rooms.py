"""走廊上側的一排玻璃隔間小會議室（艙體）：A 黃框、B 薄荷綠框、C 白框「萌芽室」，和這一帶的東西：
房間裡的木紋圓桌、灰色軟墊椅、壁掛電視、牆角圓頂木櫃；走廊盡頭的灰色八角框展示櫃、學習教室木門（圓窗）、對面的圓窗木門、滅火器。
照片 #27732、#30360、#31116、#17052、#31908、#25004、#28564、#27408、#30720、#31488、#23904、#18876。
原點在物件正下方地面、正面朝 +z、單位公尺；牆面類（艙體、展示櫃、門）的原點在正面那個面的中間。材質名都以 croom_ 開頭。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def bx(x0, x1, y0, y1, z0, z1) -> trimesh.Trimesh:
    """用範圍寫的長方體。"""
    return box([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], [x1 - x0, y1 - y0, z1 - z0])


def rrect(x0, x1, y0, y1, radii, n: int = 8) -> np.ndarray:
    """圓角長方形輪廓（x–y，逆時針），四角半徑 radii＝(右下, 右上, 左上, 左下)；點數固定 4×(n+1)，內外圈可以一點對一點縫起來。"""
    rb, rt, lt, lb = radii
    pts = []
    for cx, cy, r, a0 in ((x1 - rb, y0 + rb, rb, -90), (x1 - rt, y1 - rt, rt, 0), (x0 + lt, y1 - lt, lt, 90), (x0 + lb, y0 + lb, lb, 180)):
        for k in range(n + 1):
            a = np.radians(a0 + 90 * k / n)
            pts.append((cx + r * np.cos(a), cy + r * np.sin(a)))
    return np.array(pts)


def loft_ring(slices) -> trimesh.Trimesh:
    """環形斷面沿 z 疊成的實心殼：slices＝[(z, 外圈 N×2, 內圈 N×2), …]（z 由大到小或由小到大都行），頭尾補環形蓋。"""
    N = len(slices[0][1])
    V, F = [], []
    for z, out, inn in slices:
        V += [(x, y, z) for x, y in out] + [(x, y, z) for x, y in inn]
    for s in range(len(slices) - 1):
        a, b = s * 2 * N, (s + 1) * 2 * N
        for i in range(N):
            j = (i + 1) % N
            F += [(a + i, a + j, b + j), (a + i, b + j, b + i)]  # 外圈
            F += [(a + N + i, b + N + j, a + N + j), (a + N + i, b + N + i, b + N + j)]  # 內圈
    for a, flip in ((0, False), ((len(slices) - 1) * 2 * N, True)):
        for i in range(N):
            j = (i + 1) % N
            t = [(a + i, a + N + i, a + N + j), (a + i, a + N + j, a + j)]
            F += [f[::-1] for f in t] if flip else t
    m = trimesh.Trimesh(np.array(V), np.array(F), process=True)
    trimesh.repair.fix_normals(m)
    return m


def oct_plate(w, h, hole, c, t, z0) -> trimesh.Trimesh:
    """寬 w 高 h 的板（x–y，底邊在 y=0、x 置中），中間挖一個四角切 c 的八角形洞 hole＝(x0, x1, y0, y1)；厚 t，正面在 z0。"""
    from shapely.geometry import Polygon

    x0, x1, y0, y1 = hole
    holep = [(x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c)]
    poly = Polygon([(-w / 2, 0), (w / 2, 0), (w / 2, h), (-w / 2, h)], [holep])
    m = trimesh.creation.extrude_polygon(poly, t)
    m.apply_translation([0, 0, z0 - t])
    return m


def roty(m: trimesh.Trimesh, ang: float, at) -> trimesh.Trimesh:
    T = trimesh.transformations.rotation_matrix(ang, [0, 1, 0])
    T[:3, 3] = at
    m.apply_transform(T)
    return m


@dataclass
class CorrRoomPod:
    """一間玻璃隔間小會議室（艙體）。外殼是正面看四角圓角的「口」字斷面往後擠出（白色），正面那圈框邊上色（A 黃、B 薄荷綠、C 白，照片 #28564、#27408、#25004）；
    框裡面：右邊一塊木紋板（上面白色通風格柵、平板螢幕、藍色門牌，照片 #25004、#30204），緊鄰木紋板的是往房間裡開的玻璃門（長直把手，照片 #30360、#25004），
    再過去是黑框固定玻璃，最左邊一條窄木紋板（也有通風格柵）。房間地板墊高 0.14 m、木地板；天花板 2.15 m（scanbox 斷面）。
    房間裡左側牆（正面看左手邊）掛電視，左後角一座圓頂木櫃（照片 #30720、#31488、#31116）。
    後面是書櫃（走廊書櫃 corr_shelves 的玻璃背），所以預設不做後牆；C 的左後角露在走道，做白色圓弧轉角＋一段後牆（照片 #17052、#18876、#22356）。
    正面（走廊那側）朝 +z，原點在正面框的中間、地面上；房間往 -z 延伸 depth。"""

    width: float = 3.8
    depth: float = 2.05
    height: float = 2.32
    radius: float = 0.30  # 外殼外圈圓角
    wall: float = 0.22  # 側牆厚（scanbox：A 內牆 u 8.03／11.45、B 內牆 11.9／15.1，比框邊寬）
    band_w: float = 0.10  # 正面上色框邊寬，其餘牆面正面是木紋
    top_t: float = 0.17  # 頂板厚（裡面天花板 2.15）
    floor_y: float = 0.14  # 房間地板高
    band: str = "croom_band_yellow"  # 正面框邊顏色
    right_panel: float = 0.55  # 右邊木紋板寬（牆內那段；加上牆正面的木紋，看起來約 0.65–0.7）
    left_panel: float = 0.25
    door_w: float = 0.85
    door_open: float = 70.0  # 門往房間裡開的角度
    glass_z: float = -0.07  # 玻璃面離正面框
    tv: bool = True
    tv_z: float = 0.85  # 電視中心離正面
    tv_w: float = 1.15
    tv_h: float = 0.67
    tv_y: float = 1.55
    cabinet: bool = True  # 左後角圓頂木櫃
    back_round: float = 0.0  # >0：左後角（-x、-z）做這個半徑的直立圓弧轉角
    back_wall: float = 0.0  # >0：從左邊起這麼寬做白色後牆（沒被書櫃擋住的那段）
    back_glass: bool = True  # 後面（書櫃背後）一道黑框玻璃牆（照片 #27724、#27732、#30720：房間裡看後面是黑框玻璃，不是直接看到書櫃）
    back_mullions: tuple = (-0.55, 0.55)  # 後玻璃的黑色直框（離中心）
    back_rail_y: float = 0.95  # 後玻璃的橫框高

    def _outer(self, e: float = 0.0) -> np.ndarray:
        """外圈（e>0 往外長、e<0 往內縮）。"""
        W, H, R = self.width, self.height, self.radius
        rb = R * 0.85
        return rrect(-W / 2 - e, W / 2 + e, -e, H + e, (rb + e, R + e, R + e, rb + e))

    def _inner(self, e: float = 0.0) -> np.ndarray:
        """開口（內圈），e>0 往內縮。"""
        W, H, t = self.width, self.height, self.wall
        ri = max(self.radius - t, 0.04)
        return rrect(-W / 2 + t + e, W / 2 - t - e, self.floor_y + e, H - self.top_t - e, (0.03, ri, ri, 0.03))

    def parts(self) -> list[Part]:
        W, D, H, t = self.width, self.depth, self.height, self.wall
        fy, ceil = self.floor_y, H - self.top_t
        xl, xr = -W / 2 + t, W / 2 - t  # 開口左右
        gz = self.glass_z
        out: list[Part] = []
        shell, wood, frame, glass = "croom_shell", "croom_wood", "croom_frame", "glass"

        # 外殼：環形斷面沿 z 擠出；左後角圓弧時，最後 back_round 那段左半邊逐步往右縮
        o, i = self._outer(), self._inner()
        Rb = self.back_round
        sl = [(0.0, o, i), (-(D - Rb), o, i)]
        if Rb > 0:
            for k in range(1, 9):
                ph = np.pi / 2 * k / 8
                d = Rb * (1 - np.cos(ph))
                oo, ii = o.copy(), i.copy()
                oo[oo[:, 0] < 0, 0] += d
                ii[ii[:, 0] < 0, 0] += d
                sl.append((-(D - Rb) - Rb * np.sin(ph), oo, ii))
        out.append((shell, loft_ring(sl)))
        # 正面框邊（上色，包到側面一點、門框內側一點）
        o2, b2 = self._outer(0.004), self._outer(-self.band_w)
        out.append((self.band, loft_ring([(0.004, o2, b2), (-0.10, o2, b2)])))
        out.append((wood, loft_ring([(0.002, self._outer(-self.band_w + 0.002), self._inner(0.004)), (-0.004, self._outer(-self.band_w + 0.002), self._inner(0.004))])))
        # 開口內側（正面到玻璃那段）也是木紋（照片 #28564）
        out.append((wood, loft_ring([(0.001, self._inner(-0.003), self._inner(0.003)), (self.glass_z, self._inner(-0.003), self._inner(0.003))])))
        # 後牆（露在走道的那段）
        if self.back_wall > 0:
            out.append((shell, bx(-W / 2 + Rb, -W / 2 + self.back_wall, 0.0, H - 0.05, -D, -D + 0.08)))
        # 後玻璃牆（黑框：上下框、直框、一道橫框），跟書櫃的玻璃背板隔一點
        if self.back_glass:
            g0 = -W / 2 + self.back_wall if self.back_wall > 0 else xl
            zb = -D + 0.04
            out.append(("croom_backglass", bx(g0, xr, fy, ceil, zb - 0.005, zb + 0.005)))
            out.append((frame, bx(g0, xr, ceil - 0.06, ceil + 0.01, zb - 0.02, zb + 0.02)))
            out.append((frame, bx(g0, xr, fy - 0.01, fy + 0.05, zb - 0.02, zb + 0.02)))
            out.append((frame, bx(g0, xr, self.back_rail_y - 0.02, self.back_rail_y + 0.02, zb - 0.02, zb + 0.02)))
            for x in (g0 + 0.02, xr - 0.02, *[m for m in self.back_mullions if g0 + 0.1 < m < xr - 0.1]):
                out.append((frame, bx(x - 0.025, x + 0.025, fy, ceil, zb - 0.02, zb + 0.02)))
        # 木地板
        out.append(("croom_floor", bx(xl, xr, fy - 0.01, fy + 0.004, -D + 0.02, gz)))

        # 正面：右木紋板、門、固定玻璃、左木紋板
        xp = xr - self.right_panel  # 右板左緣＝門鉸鏈
        xd = xp - self.door_w  # 門的另一邊
        xg = xl + self.left_panel  # 左板右緣
        pz0, pz1 = gz - 0.03, gz + 0.02
        out.append((wood, bx(xp, xr + 0.02, fy - 0.02, ceil + 0.02, pz0, pz1)))
        out.append((wood, bx(xl - 0.02, xg, fy - 0.02, ceil + 0.02, pz0, pz1)))
        for xc in ((xp + xr) / 2, (xl + xg) / 2):  # 通風格柵
            out.append(("croom_vent", bx(xc - 0.055, xc + 0.055, 1.62, 1.95, pz1, pz1 + 0.006)))
            for y in np.linspace(1.65, 1.92, 7):
                out.append((frame, bx(xc - 0.04, xc + 0.04, y - 0.006, y + 0.006, pz1 + 0.006, pz1 + 0.009)))
        # 平板（白框＋黑螢幕）、藍色門牌
        xc = (xp + W / 2 - self.band_w) / 2
        out.append(("croom_tablet", bx(xc - 0.26, xc + 0.26, 1.30, 1.64, pz1, pz1 + 0.025)))
        out.append(("croom_screen", bx(xc - 0.235, xc + 0.235, 1.34, 1.62, pz1 + 0.025, pz1 + 0.028)))
        out.append(("croom_sign", bx(xc - 0.11, xc + 0.11, 1.12, 1.22, pz1, pz1 + 0.006)))
        # 黑框：上橫楣、下檻、各段直框
        out.append((frame, bx(xg, xp, ceil - 0.10, ceil + 0.01, gz - 0.03, gz + 0.03)))
        out.append((frame, bx(xg, xd, fy - 0.01, fy + 0.05, gz - 0.025, gz + 0.025)))
        for x in (xg, xd, xp):
            out.append((frame, bx(x - 0.03, x + 0.03, fy, ceil - 0.1, gz - 0.025, gz + 0.025)))
        # 固定玻璃（中間一條細直框）
        out.append((glass, bx(xg, xd, fy + 0.05, ceil - 0.1, gz - 0.006, gz + 0.006)))
        # 玻璃門：鉸鏈在右板邊，往房間裡（-z）開
        dh0, dh1 = fy + 0.012, ceil - 0.11
        dw = self.door_w - 0.02
        door = [
            (glass, bx(-dw, -0.03, dh0 + 0.04, dh1 - 0.04, -0.006, 0.006)),
            (frame, bx(-0.035, 0.0, dh0, dh1, -0.012, 0.012)),
            (frame, bx(-dw, 0.0, dh1 - 0.04, dh1, -0.012, 0.012)),
            (frame, bx(-dw, 0.0, dh0, dh0 + 0.04, -0.012, 0.012)),
        ]
        hx = -dw + 0.09
        for s in (-1, 1):  # 兩面各一支長直把手（銀色＋木紋夾片）
            p0, p1 = np.array([hx, 0.55, s * 0.055]), np.array([hx, 1.55, s * 0.055])
            door.append(("croom_handle", cylinder(p0, p1, 0.013, 10)))
            door.append((wood, bx(hx - 0.016, hx + 0.016, 0.8, 1.3, s * 0.055 - 0.016, s * 0.055 + 0.016)))
            for y in (0.62, 1.48):
                door.append(("croom_handle", cylinder([hx, y, 0], [hx, y, s * 0.055], 0.008, 8)))
        for mat, m in door:
            out.append((mat, roty(m, -np.radians(self.door_open), [xp - 0.005, 0, gz])))

        # 左側牆的電視
        if self.tv:
            x0 = -W / 2 + t
            out.append(("croom_tv", bx(x0, x0 + 0.055, self.tv_y - self.tv_h / 2, self.tv_y + self.tv_h / 2,
                                       -self.tv_z - self.tv_w / 2, -self.tv_z + self.tv_w / 2)))
            out.append(("croom_screen", bx(x0 + 0.055, x0 + 0.058, self.tv_y - self.tv_h / 2 + 0.02, self.tv_y + self.tv_h / 2 - 0.02,
                                           -self.tv_z - self.tv_w / 2 + 0.02, -self.tv_z + self.tv_w / 2 - 0.02)))
        # 左後角圓頂木櫃
        if self.cabinet:
            cw, cd = 0.42, 0.34
            x0 = -W / 2 + t + (Rb * 0.6 if Rb > 0 else 0.0)
            z1 = -D + (0.0 if self.back_wall <= 0 else 0.08) + cd
            yb = 2.0 - cw / 2
            out.append((wood, bx(x0, x0 + cw, fy, yb, z1 - cd, z1)))
            out.append((wood, cylinder([x0 + cw / 2, yb, z1 - cd], [x0 + cw / 2, yb, z1], cw / 2, 16)))
        return out


@dataclass
class CorrRoomTable:
    """會議室圓桌：淺木紋圓桌面、黑色圓柱、黑色圓形底盤（照片 #31116、#30360、#27732）。y0：放在墊高的房間地板上。scanbox 量桌面頂 0.88 m（地板 0.14 m）。"""

    radius: float = 0.43
    height: float = 0.74  # 從 y0 起算
    y0: float = 0.14

    def parts(self) -> list[Part]:
        y0, h, r = self.y0, self.height, self.radius
        top = trimesh.creation.cylinder(r, 0.03, sections=40)
        top.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
        top.apply_translation([0, y0 + h - 0.015, 0])
        base = trimesh.creation.cylinder(0.26, 0.025, sections=32)
        base.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
        base.apply_translation([0, y0 + 0.0125, 0])
        return [
            ("croom_tabletop", top),
            ("black_metal", cylinder([0, y0 + 0.02, 0], [0, y0 + h - 0.03, 0], 0.04, 16)),
            ("black_metal", bx(-0.12, 0.12, y0 + h - 0.06, y0 + h - 0.03, -0.12, 0.12)),
            ("black_metal", base),
        ]


@dataclass
class CorrRoomChair:
    """灰色軟墊餐椅：一體的灰綠色軟墊座面＋高的微彎椅背（往後仰），四支黑色細腳（照片 #27732、#30360、#31116）。正面（坐的人面向）朝 +z。"""

    y0: float = 0.14
    seat_h: float = 0.46
    width: float = 0.46
    depth: float = 0.50
    back_h: float = 0.92  # 椅背頂（從 y0 起）
    mat: str = "croom_chair"  # 軟墊顏色
    leg: str = "black_metal"  # 椅腳

    def parts(self) -> list[Part]:
        y0, sh, w, d = self.y0, self.seat_h, self.width, self.depth
        out: list[Part] = [(self.mat, bx(-w / 2, w / 2, y0 + sh - 0.08, y0 + sh, -d / 2, d / 2 - 0.02))]
        for k in np.linspace(-1, 1, 5):  # 椅背：五片沿弧排列的板，往後仰
            ang = k * 0.42
            x, z = np.sin(ang) * w / 2, -d / 2 + 0.02 + (1 - np.cos(ang)) * w / 2 * 0.6
            panel = box([0, 0, 0], [w / 4.3, self.back_h - sh + 0.04, 0.06])
            T = trimesh.transformations.rotation_matrix(-0.16, [1, 0, 0])
            T = trimesh.transformations.rotation_matrix(-ang, [0, 1, 0]) @ T
            T[:3, 3] = [x, y0 + (sh + self.back_h) / 2 - 0.02, z - 0.03]
            panel.apply_transform(T)
            out.append((self.mat, panel))
        for sx in (-1, 1):
            for sz in (-1, 1):
                top = np.array([sx * (w / 2 - 0.06), y0 + sh - 0.08, sz * (d / 2 - 0.08)])
                foot = np.array([sx * (w / 2 - 0.03), y0 + 0.01, sz * (d / 2 - 0.03)])
                out.append((self.leg, cylinder(top, foot, 0.014 if self.leg != "black_metal" else 0.012, 8)))
        return out


@dataclass
class CorrRoomHexCase:
    """走廊盡頭的灰色展示櫃（照片 #31908、#31788、#22272、#22008）：灰色厚框，正面挖一個四角大切角的八角形開口，
    裡面 4 欄 × 4 層灰色格子、前後都是玻璃（另一面朝開放教室，也是同樣的八角框），格子裡擺木盒、黑盒子、白色樂高模型；
    海報貼在玻璃上（另外用照片方塊貼）。scanbox 量：正面寬 3.35、高 2.3、深 0.8，層板 0.55／1.1／1.62 m。原點在正面中間、地面上，櫃體往 -z。"""

    width: float = 3.35
    height: float = 2.3
    depth: float = 0.8
    side: float = 0.2  # 框左右寬
    bottom: float = 0.1
    top_f: float = 0.12
    chamfer: float = 0.42
    cols: int = 4
    shelves: tuple = (0.55, 1.1, 1.62)

    def parts(self) -> list[Part]:
        W, H, D = self.width, self.height, self.depth
        x0, x1, y0, y1 = -W / 2 + self.side, W / 2 - self.side, self.bottom, H - self.top_f
        case, glass = "croom_case", "glass"
        out: list[Part] = []
        for z0 in (0.0, -D + 0.04):  # 前後兩片八角框
            out.append((case, oct_plate(W, H, (x0, x1, y0, y1), self.chamfer, 0.04, z0)))
        out.append((case, bx(-W / 2, W / 2, 0, 0.012, -D + 0.04, -0.04)))  # 底
        out.append((case, bx(-W / 2, W / 2, H - 0.03, H, -D + 0.04, -0.04)))  # 頂
        for x in (-W / 2, W / 2 - 0.04):
            out.append((case, bx(x, x + 0.04, 0, H, -D + 0.04, -0.04)))
        # 格子：直隔板、層板（灰色）
        for k in range(1, self.cols):
            x = x0 + (x1 - x0) * k / self.cols
            out.append((case, bx(x - 0.015, x + 0.015, y0, y1, -D + 0.06, -0.06)))
        for y in (y0, *self.shelves, y1):
            out.append((case, bx(x0, x1, y - 0.015, y + 0.015, -D + 0.06, -0.06)))
        for z in (-0.05, -D + 0.05):  # 前後玻璃
            out.append((glass, bx(x0, x1, y0, y1, z - 0.004, z + 0.004)))
        # 展示品（照片 #31908：第一欄第二層四個木盒、底層黑盒、頂層白色模型；第三欄頂層一個木框）
        cw = (x1 - x0) / self.cols
        for k in range(4):
            xc = x0 + 0.08 + k * 0.16
            out.append(("croom_exhibit_wood", bx(xc, xc + 0.13, 1.1 + 0.015, 1.1 + 0.14, -0.45, -0.32)))
        out.append(("croom_exhibit_black", bx(x0 + cw * 0.45, x0 + cw * 0.85, 0.55 + 0.015, 0.55 + 0.3, -0.5, -0.25)))
        out.append(("croom_exhibit_white", bx(x0 + cw * 0.5, x0 + cw * 0.9, 1.62 + 0.015, 1.62 + 0.13, -0.45, -0.3)))
        out.append(("croom_exhibit_wood", bx(x0 + cw * 2.2, x0 + cw * 2.6, 1.62 + 0.015, 1.62 + 0.2, -0.55, -0.5)))
        # 貼在前玻璃上的海報、卡片、第四欄的文宣架（照片 #31908）
        c2, c3, c4 = x0 + cw, x0 + 2 * cw, x0 + 3 * cw
        sheets = [
            ("croom_poster_green", c2 + 0.12, c2 + 0.62, 0.68, 1.3),
            ("croom_poster_orange", c3 - 0.1, c3 + 0.3, 0.72, 1.28),
            ("croom_poster_pink", c3 + 0.3, c3 + 0.7, 0.74, 1.28),
            ("croom_card_green", c2 + 0.08, c2 + 0.38, 1.3, 1.52),
            ("croom_card_purple", c2 + 0.4, c2 + 0.68, 1.3, 1.5),
            ("croom_card_cyan", c3 + 0.12, c3 + 0.38, 1.32, 1.52),
            ("croom_card_cyan", c3 + 0.42, c3 + 0.65, 1.32, 1.52),
            ("croom_brochure", c4 + 0.1, c4 + 0.6, 0.98, 1.6),
        ]
        out += [(m, bx(a, b, y0_, y1_, -0.046, -0.043)) for m, a, b, y0_, y1_ in sheets]
        return out


@dataclass
class CorrRoomDoor:
    """教室木門：淺木紋門板、正中偏上一個深色圓窗、黑色門框、銀色把手（照片 #31908 學習教室、#17052、#18432）。
    tablet：門邊牆上的小平板＋藍色門牌（handle 那一側再過去 tablet_x）。原點在門框正面中間、地面上，門板朝 +z。
    open：門板往背面（-z）打開的角度（鉸鏈在把手的另一邊）；lintel：>0 時門框上面補一塊牆到這個高度（門洞上方沒有牆的時候）。"""

    width: float = 0.85
    height: float = 2.1
    window_d: float = 0.42
    window_y: float = 1.5
    window_aspect: float = 1.0  # 寬／高（>1 是橫的橢圓窗）
    window_mat: str = "croom_porthole"
    handle: float = 1.0  # +1：把手在右（正面看），-1：在左
    tablet_x: float = 0.0  # ≠0：平板中心離門中心（正面看往右為正）
    plate_y: float = 0.0  # >0：門板上藍色門牌的高度（照片 #9432：圓窗下面）
    open: float = 0.0
    lintel: float = 0.0
    lintel_d: float = 0.12

    def parts(self) -> list[Part]:
        w, h = self.width, self.height
        out: list[Part] = [
            ("croom_frame", bx(-w / 2 - 0.05, -w / 2, 0, h + 0.05, -0.05, 0.012)),
            ("croom_frame", bx(w / 2, w / 2 + 0.05, 0, h + 0.05, -0.05, 0.012)),
            ("croom_frame", bx(-w / 2 - 0.05, w / 2 + 0.05, h, h + 0.05, -0.05, 0.012)),
        ]
        if self.lintel > h + 0.05:
            out.append(("croom_lintel", bx(-w / 2 - 0.05, w / 2 + 0.05, h + 0.05, self.lintel, -self.lintel_d, 0.0)))
        if self.tablet_x:
            xc = self.tablet_x
            out.append(("croom_screen", bx(xc - 0.13, xc + 0.13, 1.32, 1.52, 0.0, 0.02)))
            out.append(("croom_sign", bx(xc - 0.12, xc + 0.12, 1.6, 1.68, 0.0, 0.006)))
        # 門板（鉸鏈在把手的另一邊）：先做關著的樣子，再繞鉸鏈轉 open 度
        lw = w - 0.01
        leaf: list[Part] = [("croom_door", bx(-lw / 2, lw / 2, 0.005, h - 0.005, -0.04, 0.0))]
        sx = np.sqrt(self.window_aspect)
        for zf, sgn in ((0.0, 1), (-0.04, -1)):  # 兩面都有圓窗框、把手
            win = trimesh.creation.cylinder(self.window_d / 2, 0.006, sections=36)
            win.apply_scale([sx, 1 / sx, 1]).apply_translation([0, self.window_y, zf + sgn * 0.002])
            ring = trimesh.creation.annulus(self.window_d / 2, self.window_d / 2 + 0.02, 0.01, sections=36)
            ring.apply_scale([sx, 1 / sx, 1]).apply_translation([0, self.window_y, zf + sgn * 0.004])
            leaf += [(self.window_mat, win), ("croom_frame", ring)]
            hx = self.handle * (w / 2 - 0.08)
            leaf.append(("croom_handle", cylinder([hx, 1.0, zf], [hx, 1.0, zf + sgn * 0.06], 0.01, 8)))
            leaf.append(("croom_handle", cylinder([hx, 1.0, zf + sgn * 0.055], [hx - self.handle * 0.13, 1.0, zf + sgn * 0.055], 0.011, 8)))
        if self.plate_y:
            leaf.append(("croom_sign", bx(-0.1, 0.1, self.plate_y - 0.07, self.plate_y + 0.07, 0.0, 0.006)))
        if self.open:
            xh = -self.handle * w / 2
            for _, m in leaf:
                m.apply_translation([-xh, 0, 0.02])
                roty(m, self.handle * np.radians(self.open), [xh, 0, -0.02])
        return out + leaf


@dataclass
class CorrMeetFront:
    """會議室（討論室）臨走道那面隔間（照片 #23208、#27852、#24180、#28152）：木紋板牆到 2.3 m，中間挖一個大圓角長方形落地窗（裝玻璃、黑色直框＋一道橫框），
    兩端各一扇木門（橫橢圓小圓窗、黑色門框、黑色把手），門邊白框平板；上面一截白色封板接天花板。scanbox 正面量的窗、門、框位置。
    原點在隔間正面（走道那面）中間、地面上，正面朝 +z，牆厚往 -z。"""

    width: float = 5.4
    height: float = 2.3
    thick: float = 0.1
    win_x: tuple = (-1.66, 1.24)  # 大窗左右（離中心）
    win_y: tuple = (0.06, 2.22)
    win_r: float = 0.75  # 大窗圓角
    mullions: tuple = (-0.8, 0.22)  # 窗裡的黑色直框
    rail_y: float = 1.01  # 窗裡的橫帶高度（中心）
    rail_h: float = 0.05  # 橫帶高
    rail_mat: str = "croom_frame"  # 橫帶材質（會議室 2 是霧面貼膜帶，照片 #30924、#24120）
    doors: tuple = (-2.3, 1.66)  # 門中心
    door_w: float = 0.8
    door_h: float = 2.1
    handles: tuple = (1.0, -1.0)  # 各門把手在哪一邊（正面看 +1 右）
    window_d: float = 0.34
    window_aspect: float = 1.35
    tablets: tuple = ()  # 平板中心 x
    soffit: float = 3.0  # 白色封板頂

    def parts(self) -> list[Part]:
        from shapely.geometry import Polygon

        W, H, T = self.width, self.height, self.thick
        x0, x1 = self.win_x
        y0, y1 = self.win_y
        hole = rrect(x0, x1, y0, y1, (self.win_r,) * 4, 10)
        panel = Polygon([(-W / 2, 0), (W / 2, 0), (W / 2, H), (-W / 2, H)], [hole[::-1]]).buffer(0)
        for d in self.doors:  # 門的位置挖空，門另外做
            panel = panel.difference(Polygon([(d - self.door_w / 2 - 0.04, -0.1), (d + self.door_w / 2 + 0.04, -0.1),
                                              (d + self.door_w / 2 + 0.04, self.door_h + 0.04), (d - self.door_w / 2 - 0.04, self.door_h + 0.04)]))
        out: list[Part] = []
        for g in getattr(panel, "geoms", [panel]):
            m = trimesh.creation.extrude_polygon(g, T)
            m.apply_translation([0, 0, -T])
            out.append(("croom_meet_wood", m))
        out.append(("croom_lintel", bx(-W / 2, W / 2, H, self.soffit, -T, 0.0)))  # 上面的白色封板
        gz = -T / 2
        out.append(("glass", bx(x0 + 0.02, x1 - 0.02, y0 + 0.02, y1 - 0.02, gz - 0.006, gz + 0.006)))
        # 窗邊一圈黑色細框（沿圓角輪廓）、直框、橫框
        ring = Polygon(rrect(x0, x1, y0, y1, (self.win_r,) * 4, 10)).difference(Polygon(rrect(x0 + 0.03, x1 - 0.03, y0 + 0.03, y1 - 0.03, (self.win_r - 0.03,) * 4, 10)))
        m = trimesh.creation.extrude_polygon(ring, T + 0.01)
        m.apply_translation([0, 0, -T - 0.005])
        out.append(("croom_frame", m))
        for x in self.mullions:
            out.append(("croom_frame", bx(x - 0.03, x + 0.03, y0, y1, gz - 0.035, gz + 0.035)))
        out.append((self.rail_mat, bx(x0, x1, self.rail_y - self.rail_h / 2, self.rail_y + self.rail_h / 2, gz - 0.012, gz + 0.012)))
        # 兩端的門（關著）、門框
        for d, hd in zip(self.doors, self.handles):
            door = CorrRoomDoor(width=self.door_w, height=self.door_h, window_d=self.window_d, window_aspect=self.window_aspect,
                                handle=hd, plate_y=1.88)
            for mat, m in door.parts():
                m.apply_translation([d, 0, 0.0])
                out.append((mat if mat != "croom_door" else "croom_meet_door", m))
        for x in self.tablets:
            out.append(("croom_tablet", bx(x - 0.24, x + 0.24, 1.3, 1.64, 0.0, 0.025)))
            out.append(("croom_screen", bx(x - 0.215, x + 0.215, 1.33, 1.61, 0.025, 0.028)))
        return out


@dataclass
class CorrMeetTable:
    """會議室長桌：淺木紋桌面、灰色厚桌邊、兩片灰色板腳＋中間擋板（照片 #27192、#23712、#24180，桌腳樣式看不清楚、推測）。"""

    length: float = 2.4
    width: float = 0.8
    height: float = 0.75

    def parts(self) -> list[Part]:
        L, D, H = self.length, self.width, self.height
        return [
            ("croom_tabletop", bx(-L / 2, L / 2, H - 0.03, H, -D / 2, D / 2)),
            ("croom_meet_grey", bx(-L / 2, L / 2, H - 0.07, H - 0.03, -D / 2 + 0.01, D / 2 - 0.01)),
            ("croom_meet_grey", bx(-L / 2 + 0.08, -L / 2 + 0.12, 0, H - 0.07, -D / 2 + 0.06, D / 2 - 0.06)),
            ("croom_meet_grey", bx(L / 2 - 0.12, L / 2 - 0.08, 0, H - 0.07, -D / 2 + 0.06, D / 2 - 0.06)),
            ("croom_meet_grey", bx(-L / 2 + 0.12, L / 2 - 0.12, 0.3, H - 0.07, -0.015, 0.015)),
        ]


@dataclass
class CorrMeetWindow:
    """會議室後牆的窗：黑框、白色捲簾放下大半（照片 #27852、#27192）。貼牆，原點在牆面、窗下緣正下方地面，正面朝 +z。"""

    width: float = 2.0
    y0: float = 0.95
    height: float = 1.25
    blind: float = 0.7  # 捲簾放下的比例

    def parts(self) -> list[Part]:
        w, y0, h = self.width, self.y0, self.height
        out: list[Part] = [("croom_meet_sky", bx(-w / 2, w / 2, y0, y0 + h, 0.0, 0.01))]
        for a, b, c, d in ((-w / 2 - 0.04, w / 2 + 0.04, y0 - 0.04, y0), (-w / 2 - 0.04, w / 2 + 0.04, y0 + h, y0 + h + 0.04),
                           (-w / 2 - 0.04, -w / 2, y0, y0 + h), (w / 2, w / 2 + 0.04, y0, y0 + h), (-0.02, 0.02, y0, y0 + h)):
            out.append(("croom_frame", bx(a, b, c, d, 0.0, 0.04)))
        out.append(("croom_meet_blind", bx(-w / 2, w / 2, y0 + h * (1 - self.blind), y0 + h, 0.04, 0.05)))
        out.append(("croom_meet_blind", cylinder([-w / 2 - 0.02, y0 + h + 0.06, 0.06], [w / 2 + 0.02, y0 + h + 0.06, 0.06], 0.04, 12)))
        return out


@dataclass
class CorrMeetCabinet:
    """會議室後牆的展示櫃（照片 #23196、#24504、#30924 隔著玻璃看）：下半白色矮櫃、檯面下緣一條藍色燈帶，上半玻璃門展示櫃（白框、層板亮著）。
    貼牆，原點在背面中間、地面上，正面朝 +z。"""

    width: float = 2.0
    depth: float = 0.45
    height: float = 2.2
    low_h: float = 0.95
    shelves: tuple = (1.45, 1.85)

    def parts(self) -> list[Part]:
        w, d, H, lh = self.width, self.depth, self.height, self.low_h
        out: list[Part] = [
            ("croom_meet_cab", bx(-w / 2, w / 2, 0.0, lh - 0.03, 0.0, d)),
            ("croom_tabletop", bx(-w / 2, w / 2, lh - 0.03, lh, 0.0, d + 0.02)),
            ("croom_led_blue", bx(-w / 2, w / 2, lh - 0.05, lh - 0.03, d - 0.01, d + 0.015)),
            ("croom_meet_cab", bx(-w / 2, w / 2, H - 0.05, H, 0.0, d * 0.7)),
            ("croom_meet_cab", bx(-w / 2, -w / 2 + 0.04, lh, H, 0.0, d * 0.7)),
            ("croom_meet_cab", bx(w / 2 - 0.04, w / 2, lh, H, 0.0, d * 0.7)),
            ("croom_meet_back", bx(-w / 2, w / 2, lh, H, 0.0, 0.02)),
            ("glass", bx(-w / 2 + 0.04, w / 2 - 0.04, lh + 0.02, H - 0.05, d * 0.7 - 0.01, d * 0.7)),
        ]
        n = max(1, int(round(w / 0.9)))
        for k in range(1, n):
            x = -w / 2 + w * k / n
            out.append(("croom_meet_cab", bx(x - 0.015, x + 0.015, lh, H, 0.0, d * 0.7)))
        for y in self.shelves:
            out.append(("lamp_glow", bx(-w / 2 + 0.04, w / 2 - 0.04, y - 0.012, y, 0.02, d * 0.7 - 0.02)))
        return out


@dataclass
class CorrRoomPanel:
    """掛牆薄板（電視、平板、木紋隔屏之類）：寬 width、高 height、厚 depth，底部離地 y0，材質 mat。原點在背面中間、地面上，往 +z 長厚度。"""

    width: float = 1.0
    height: float = 0.6
    depth: float = 0.05
    y0: float = 0.0
    mat: str = "croom_tv"
    screen: bool = False  # 正面再貼一片黑螢幕

    def parts(self) -> list[Part]:
        w, h, d, y0 = self.width, self.height, self.depth, self.y0
        out: list[Part] = [(self.mat, bx(-w / 2, w / 2, y0, y0 + h, 0.0, d))]
        if self.screen:
            out.append(("croom_screen", bx(-w / 2 + 0.03, w / 2 - 0.03, y0 + 0.03, y0 + h - 0.03, d, d + 0.003)))
        return out


@dataclass
class CorrFilmGlass:
    """學習教室南牆的落地玻璃（照片 #21036、#21456、#20844）：黑框，玻璃左邊貼一圈階梯狀的黑色剪影膜、右邊一條底片狀黑條（上面一格格白方塊）；
    上方補牆到天花板。原點在玻璃正面（教室那面）中間、地面上，正面朝 +z。"""

    width: float = 1.25
    height: float = 2.24
    lintel: float = 3.0

    def parts(self) -> list[Part]:
        w, h = self.width, self.height
        f = 0.05
        out: list[Part] = [
            ("glass", bx(-w / 2 + f, w / 2 - f, f, h - f, -0.035, -0.025)),
            ("croom_frame", bx(-w / 2, w / 2, 0, f, -0.06, 0.0)),
            ("croom_frame", bx(-w / 2, w / 2, h - f, h, -0.06, 0.0)),
            ("croom_frame", bx(-w / 2, -w / 2 + f, 0, h, -0.06, 0.0)),
            ("croom_frame", bx(w / 2 - f, w / 2, 0, h, -0.06, 0.0)),
            ("croom_lintel", bx(-w / 2, w / 2, h, self.lintel, -0.12, 0.0)),
        ]
        # 左邊：階梯狀剪影（寬度一段段變）
        xl = -w / 2 + f
        steps = [(0.05, 0.35, 0.10), (0.35, 0.62, 0.22), (0.62, 0.95, 0.08), (0.95, 1.30, 0.18), (1.30, 1.62, 0.05), (1.62, 1.90, 0.20), (1.90, h - f, 0.12)]
        for a, b, d in steps:
            out.append(("croom_frame", bx(xl, xl + d, a, b, -0.024, -0.02)))
        # 上緣也一段剪影
        out.append(("croom_frame", bx(xl, w / 2 - f, h - f - 0.12, h - f, -0.024, -0.02)))
        out.append(("croom_frame", bx(xl + 0.35, xl + 0.7, h - f - 0.25, h - f - 0.12, -0.024, -0.02)))
        # 右邊：底片條
        xr = w / 2 - f
        out.append(("croom_frame", bx(xr - 0.14, xr, f, h - f, -0.024, -0.02)))
        for y in np.arange(0.25, h - 0.3, 0.2):
            out.append(("croom_film_hole", bx(xr - 0.10, xr - 0.04, y, y + 0.09, -0.02, -0.018)))
        return out


@dataclass
class CorrRoomExtinguisher:
    """滅火器：紅色鋼瓶放在紅色箱型底座裡，黑色握把、黑色噴管（照片 #29964、#30204、#26604）。"""

    def parts(self) -> list[Part]:
        out: list[Part] = [
            ("croom_red", bx(-0.13, 0.13, 0.0, 0.2, -0.09, 0.09)),
            ("croom_red", cylinder([0, 0.02, 0], [0, 0.52, 0], 0.075, 16)),
            ("croom_red", trimesh.creation.icosphere(1, 0.075).apply_scale([1, 0.5, 1]).apply_translation([0, 0.52, 0])),
            ("black_metal", cylinder([0, 0.55, 0], [0, 0.62, 0], 0.02, 8)),
            ("black_metal", bx(-0.06, 0.06, 0.6, 0.625, -0.015, 0.015)),
            ("black_metal", cylinder([0.02, 0.6, 0], [0.09, 0.35, 0.05], 0.01, 6)),
        ]
        return out
