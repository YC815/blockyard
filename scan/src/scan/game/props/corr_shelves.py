"""走廊兩側的弧形木書櫃（照片 #2520、#11856、#7728、#582、#8940、#32608）。
弧形書櫃拆成一段段短的直書櫃（一段一個 item、通常 2 格寬），沿量到的前緣曲線排、各自轉角度；接縫的層板、燈帶用斜切（ml、mr）補成楔形。
另有門旁的黃色圓弧板（CorrShelfArch）、門邊木牆（CorrShelfPanel），和格子裡的雜物（公仔、紙盒、花束、瓶子……，用 y0 放到層板上）。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder, slab

BOOK_MATS = ("cshelf_book_cream", "cshelf_book_white", "cshelf_book_red", "cshelf_book_blue", "cshelf_book_navy",
             "cshelf_book_yellow", "cshelf_book_green", "cshelf_book_orange", "cshelf_book_black")
BOOK_P = (0.26, 0.22, 0.09, 0.08, 0.08, 0.07, 0.06, 0.05, 0.09)  # 照片裡白色、米色書背最多
GAME_P = (0.04, 0.07, 0.2, 0.22, 0.13, 0.12, 0.08, 0.1, 0.04)  # 桌遊盒：顏色鮮豔（照片 #582、#612）
LEVELS = (0.10, 0.49, 0.88, 1.27, 1.66, 2.05)  # 層板中心高；最後一個是頂封板底
BOARD = 0.028


def blob(center, radii, sub: int = 1) -> trimesh.Trimesh:
    """橢球（低面數 icosphere 拉伸）。"""
    m = trimesh.creation.icosphere(subdivisions=sub, radius=1.0)
    m.vertices = m.vertices * np.asarray(radii, float) + np.asarray(center, float)
    return m


@dataclass
class CorrShelf:
    """一段直書櫃：淺木色側板＋層板（每格約 0.58 m 寬、0.39 m 高、5 層），頂上一條木封板到天花板，
    最下層板底下是內縮的踢腳板和一條暖白 LED 燈帶（照片 #8940、#7728）。格子裡隨機擺一排排書、桌遊盒。
    原點在書櫃底面中心，正面（朝走廊）朝 +z。scanbox 量：層板 0.10／0.49／0.88／1.27／1.66／2.05 m，頂 2.30 m。"""

    width: float = 1.17
    depth: float = 0.36
    height: float = 2.30
    seats: int = 0  # 幾格寬；0＝依寬度每格約 0.58 m
    back: str = "open"  # open：沒背板（下側，看得到後面的教室）；glass：玻璃背板（上側）；wood：木背板
    seed: int = 0  # 書本擺法的變化
    style: str = "books"  # books：一排排書；games：桌遊盒為主（上側入口段，照片 #582、#612）
    cells: tuple = ()  # 格子覆寫：[[欄, 層, "empty"|"books"|"games"], …]（欄從本地 -x 數起、層從下數起；放雜物的格子設 empty）
    ml: float = 0.0  # 左端（本地 -x）斜切：往後每 1 m 深，端點往 x 移多少（接縫補楔形用，正負都可以）
    mr: float = 0.0  # 右端（本地 +x）斜切
    board: float = BOARD
    plinth_h: float = 0.085  # 最下層板底離地
    plinth_in: float = 0.05  # 踢腳板內縮

    def _hslab(self, mat, z_front, z_back, y0, y1):
        """水平板（層板、頂板、踢腳板、燈帶）：兩端照斜切延伸或內縮。"""
        hw, d2 = self.width / 2, self.depth / 2
        xl = lambda z: -hw + self.ml * (d2 - z)
        xr = lambda z: hw + self.mr * (d2 - z)
        poly = np.array([[xl(z_front), z_front], [xr(z_front), z_front], [xr(z_back), z_back], [xl(z_back), z_back]])
        return (mat, slab(poly, y0, y1))

    def parts(self):
        w, d, t = self.width, self.depth, self.board
        n = self.seats if self.seats > 0 else max(1, round(w / 0.58))
        zf, zb = d / 2, -d / 2
        top = LEVELS[-1] - t / 2
        out = []
        # 側板：中間的全厚，兩端各半厚（相鄰兩段拼起來剛好一片）
        xs = np.linspace(-w / 2, w / 2, n + 1)
        for i, x in enumerate(xs):
            th = t if 0 < i < n else t / 2
            cx = x + (th / 2 if i == 0 else -th / 2 if i == n else 0)
            out.append(("cshelf_wood", box([cx, (self.plinth_h + top) / 2, 0], [th, top - self.plinth_h, d])))
        for y in LEVELS[:-1]:
            out.append(self._hslab("cshelf_wood", zf, zb, y - t / 2, y + t / 2))
        out.append(self._hslab("cshelf_wood", zf, zb, top, self.height))  # 頂封板
        # 踢腳板＋LED 燈帶（踢腳板正面整條發亮、層板底下一條）
        ph = self.plinth_h - t / 2
        out.append(self._hslab("cshelf_plinth", zf - self.plinth_in, zb, 0.0, ph))
        out.append(self._hslab("lamp_glow", zf - self.plinth_in + 0.012, zf - self.plinth_in, 0.0, 0.05))
        out.append(self._hslab("lamp_glow", zf - 0.01, zf - 0.05, ph - 0.012, ph))
        if self.back != "open":
            out.append(self._hslab("glass" if self.back == "glass" else "cshelf_back", zb + 0.012, zb, self.plinth_h, top))
        out += self._fill(xs, n)
        return out

    def _fill(self, xs, n):
        rng = np.random.default_rng(self.seed * 7919 + n * 31 + int(self.width * 1000))
        over = {(int(c), int(r)): s for c, r, s in self.cells}
        out = []
        for i in range(n):
            for j in range(len(LEVELS) - 1):
                r = rng.random()  # 每格都抽，覆寫不影響其他格的擺法
                style = over.get((i, j), self.style)
                if style == "empty":
                    continue
                x0, x1 = xs[i] + self.board / 2, xs[i + 1] - self.board / 2
                y0 = LEVELS[j] + self.board / 2
                ch = LEVELS[j + 1] - self.board / 2 - y0  # 格子淨高
                if style == "games":
                    out += self._games(rng, x0, x1, y0, ch) if r > 0.08 else []
                elif r < 0.18:
                    continue  # 空格
                elif r < 0.32:
                    out += self._boxes(rng, x0, x1, y0, ch)
                else:
                    out += self._books(rng, x0, x1, y0, ch)
        return out

    def _boxes(self, rng, x0, x1, y0, ch, p=BOOK_P):
        """一兩個大紙盒。"""
        d = self.depth
        k = rng.integers(1, 3)
        cw = (x1 - x0) / k
        out = []
        for q in range(k):
            bw, bh = cw * rng.uniform(0.7, 0.95), ch * rng.uniform(0.45, 0.9)
            bd = d * rng.uniform(0.5, 0.75)
            out.append((rng.choice(BOOK_MATS, p=p), box([x0 + cw * (q + 0.5), y0 + bh / 2, d / 2 - 0.03 - bd / 2], [bw, bh, bd])))
        return out

    def _books(self, rng, x0, x1, y0, ch):
        """一排書：5–7 疊不同顏色、高度的書（每疊代表幾本同色的書），從左或右靠，留一點空。"""
        d = self.depth
        k = int(rng.integers(5, 8))
        fill = rng.uniform(0.6, 0.98) * (x1 - x0)
        ws = rng.dirichlet(np.ones(k) * 3) * fill
        x = x0 if rng.random() < 0.5 else x1 - fill
        out = []
        for bw in ws:
            bh = ch * rng.uniform(0.55, 0.88)
            bd = rng.uniform(0.15, 0.23)
            zf = d / 2 - rng.uniform(0.02, 0.07)
            out.append((rng.choice(BOOK_MATS, p=BOOK_P), box([x + bw / 2, y0 + bh / 2, zf - bd / 2], [bw * 0.98, bh, bd])))
            x += bw
        return out

    def _games(self, rng, x0, x1, y0, ch):
        """桌遊盒（照片 #582、#612）：一疊平放的大盒（2–3 盒），或 1–3 個正面朝前直立的方盒（寬 0.2–0.3 m，前後疊好幾盒，當成一個深盒），顏色鮮豔。"""
        d = self.depth
        out = []
        if rng.random() < 0.3:
            bw, x = (x1 - x0) * rng.uniform(0.6, 0.9), x0 + (x1 - x0) / 2
            y = y0
            for _ in range(int(rng.integers(2, 4))):
                bh = rng.uniform(0.06, 0.1)
                out.append((rng.choice(BOOK_MATS, p=GAME_P), box([x + rng.uniform(-0.02, 0.02), y + bh / 2, d / 2 - 0.03 - 0.13], [bw * rng.uniform(0.85, 1.0), bh, 0.26])))
                y += bh
            return out
        x = x0 + rng.uniform(0.0, 0.03)
        while True:
            bw = rng.uniform(0.13, 0.27)
            if x + bw > x1:
                break
            bh = min(ch - 0.02, rng.uniform(0.18, 0.33))
            out.append((rng.choice(BOOK_MATS, p=GAME_P), box([x + bw / 2, y0 + bh / 2, d / 2 - 0.03 - 0.12], [bw - 0.01, bh, 0.24])))
            if ch - bh > 0.1 and rng.random() < 0.5:  # 上面再橫放一盒
                th = rng.uniform(0.05, min(0.09, ch - bh - 0.02))
                out.append((rng.choice(BOOK_MATS, p=GAME_P), box([x + bw / 2, y0 + bh + th / 2, d / 2 - 0.03 - 0.12], [bw - 0.02, th, 0.22])))
            x += bw
        return out


@dataclass
class CorrShelfArch:
    """門旁的黃色圓弧板（u 6.9–7.4，照片 #10584、#10872、#10992、#10464）：後面一面黃色牆，前面一塊左上角圓弧的木板，
    木板上有一片白色通風口；底下跟書櫃一樣有內縮踢腳板＋燈帶。原點在底面中心，正面朝 +z，黃色那一側在 -x。"""

    width: float = 0.54
    depth: float = 0.30
    height: float = 2.30
    panel_h: float = 2.15  # 木板高
    radius: float = 0.32  # 木板左上角圓弧
    yellow_side: float = 0.1  # 左側露出的黃色寬
    board_t: float = 0.09  # 木板厚

    def parts(self):
        w, d = self.width, self.depth
        out = [("cshelf_arch_yellow", box([0, self.height / 2, -d / 2 + (d - self.board_t) / 2], [w, self.height, d - self.board_t]))]
        x0, x1, ph, r = -w / 2 + self.yellow_side, w / 2, self.panel_h, self.radius
        ang = np.linspace(np.pi / 2, np.pi, 7)
        arc = [[x0 + r + r * np.cos(a), 0.085 - 0.085 + ph - r + r * np.sin(a)] for a in ang]
        poly = [[x1, 0.085], [x1, ph]] + arc[:] + [[x0, 0.085]]
        from shapely.geometry import Polygon

        m = trimesh.creation.extrude_polygon(Polygon(poly), self.board_t)
        m.apply_translation([0, 0, d / 2 - self.board_t])
        out.append(("cshelf_wood", m))
        frame = Polygon([[-w / 2, 0.085], [x1, 0.085], [x1, self.height], [-w / 2, self.height]]).difference(Polygon(poly))  # 木板左邊、上面露出的黃色（圓角那裡跟著彎）
        for g in getattr(frame, "geoms", [frame]):
            f = trimesh.creation.extrude_polygon(g, 0.04)
            f.apply_translation([0, 0, d / 2 - 0.05])
            out.append(("cshelf_arch_yellow", f))
        out.append(("cshelf_vent", box([x0 + 0.11, 1.45, d / 2 + 0.004], [0.085, 0.32, 0.008])))
        out.append(("cshelf_plinth", box([0, 0.042, -0.025], [w, 0.085, d - 0.05])))
        out.append(("lamp_glow", box([0, 0.025, d / 2 - 0.05 + 0.006], [w, 0.05, 0.012])))
        return out


@dataclass
class CorrShelfPanel:
    """書櫃和門之間的一面木牆（u 4.9–5.5，照片 #582、#10356）：淺木色到頂、底下內縮踢腳板。原點底面中心，正面朝 +z。"""

    width: float = 0.58
    depth: float = 0.30
    height: float = 2.30

    def parts(self):
        w, d = self.width, self.depth
        return [("cshelf_wood", box([0, (0.085 + self.height) / 2, 0], [w, self.height - 0.085, d])),
                ("cshelf_plinth", box([0, 0.042, -0.025], [w, 0.085, d - 0.05]))]


# ---- 格子裡的雜物：原點在物件底面中心（放在層板上，y0＝層板頂），正面朝 +z ----


@dataclass
class CorrShelfBox:
    """紙盒、禮盒、桌遊盒、牌子：一個方塊，可選一條不同顏色的頂蓋／腰帶（top）。"""

    width: float = 0.25
    height: float = 0.2
    depth: float = 0.2
    y0: float = 0.0
    mat: str = "cshelf_card"
    top: str = ""  # 頂蓋材質（空字串＝沒有）
    lean: float = 0.0  # 往後靠的角度（度）

    def parts(self):
        out = [(self.mat, box([0, self.height / 2, 0], [self.width, self.height, self.depth]))]
        if self.top:
            out.append((self.top, box([0, self.height * 0.8, 0], [self.width + 0.004, self.height * 0.18, self.depth + 0.004])))
        if self.lean:
            T = trimesh.transformations.rotation_matrix(np.radians(-self.lean), [1, 0, 0], point=[0, 0, -self.depth / 2])
            for _, m in out:
                m.apply_transform(T)
        for _, m in out:
            m.apply_translation([0, self.y0, 0])
        return out


@dataclass
class CorrShelfPlush:
    """布偶：bear＝坐著的熊（身體＋頭＋兩耳，照片 #10584 黃色小熊）；seal＝白色長條趴姿布偶（照片 #10584 上層的白色大布偶）；
    bunny＝白色小兔（照片 #2520 最下層）。"""

    width: float = 0.2  # 整體大小
    y0: float = 0.0
    mat: str = "cshelf_plush_white"
    body: str = "bear"

    def parts(self):
        s = self.width
        if self.body == "seal":
            ps = [blob([0, s * 0.35, 0], [s * 0.5, s * 0.35, s * 0.4]), blob([-s * 0.1, s * 0.85, s * 0.05], [s * 0.3, s * 0.28, s * 0.3]),
                  blob([s * 0.35, s * 0.2, s * 0.25], [s * 0.15, s * 0.1, s * 0.12])]
        elif self.body == "bunny":
            ps = [blob([0, s * 0.35, 0], [s * 0.45, s * 0.35, s * 0.4]), blob([-0.12 * s, s * 0.8, 0], [s * 0.08, s * 0.25, s * 0.06]),
                  blob([0.12 * s, s * 0.8, 0], [s * 0.08, s * 0.25, s * 0.06])]
        else:
            ps = [blob([0, s * 0.3, 0], [s * 0.38, s * 0.32, s * 0.3]), blob([0, s * 0.78, s * 0.03], [s * 0.3, s * 0.27, s * 0.26]),
                  blob([-0.2 * s, s * 1.0, 0], [s * 0.08] * 3, 0), blob([0.2 * s, s * 1.0, 0], [s * 0.08] * 3, 0)]
        out = [(self.mat, m.apply_translation([0, self.y0, 0])) for m in ps]
        return out


@dataclass
class CorrShelfCatPlate:
    """白色貓臉擺飾（照片 #7728、#11856 凹室中層）：一塊直立、略往後靠的白色圓板，上面兩個尖耳、兩個橘色眼睛。"""

    width: float = 0.3
    y0: float = 0.0

    def parts(self):
        s = self.width
        disk = trimesh.creation.cylinder(radius=s / 2, height=0.03, sections=14)  # 軸向 z：正面朝前
        disk.apply_translation([0, s / 2 + 0.01, 0])
        out = [("cshelf_plush_white", disk)]
        for sx in (-1, 1):
            ear = trimesh.creation.cone(radius=s * 0.13, height=s * 0.25, sections=6)
            ear.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
            ear.apply_translation([sx * s * 0.28, s * 0.88, 0])
            out.append(("cshelf_plush_white", ear))
            out.append(("cshelf_book_orange", box([sx * s * 0.16, s * 0.52, 0.018], [s * 0.12, s * 0.16, 0.008])))
        T = trimesh.transformations.rotation_matrix(np.radians(-12), [1, 0, 0])
        T[1, 3] = self.y0
        for _, m in out:
            m.apply_transform(T)
        return out


@dataclass
class CorrShelfBottle:
    """瓶子：green＝綠色玻璃酒瓶（照片 #7728 貓臉旁）、spray＝藍色噴霧瓶（照片 #9048）。"""

    height: float = 0.3
    y0: float = 0.0
    mat: str = "cshelf_bottle_green"
    body: str = "green"

    def parts(self):
        h, y = self.height, self.y0
        r = 0.04 if self.body == "green" else 0.045
        out = [(self.mat, cylinder([0, y, 0], [0, y + h * 0.65, 0], r, 10)),
               (self.mat, cylinder([0, y + h * 0.65, 0], [0, y + h, 0], r * 0.35, 8))]
        if self.body == "spray":
            out.append(("cshelf_plush_white", box([0.015, y + h * 0.95, 0], [0.05, 0.04, 0.03])))
        return out


@dataclass
class CorrShelfBouquet:
    """包裝紙花束（照片 #2520 上側格子裡的粉紅、綠色花束）：倒圓錐包裝紙＋上面一團花。"""

    width: float = 0.25
    height: float = 0.32
    y0: float = 0.0
    mat: str = "cshelf_flower_pink"  # 花的顏色
    top: str = "cshelf_wrap"  # 包裝紙

    def parts(self):
        w, h = self.width, self.height
        cone = trimesh.creation.cone(radius=w / 2, height=h * 0.75, sections=8)
        cone.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))  # 尖端朝下
        cone.apply_translation([0, self.y0 + h * 0.75, 0])
        out = [(self.top, cone)]
        for dx, dz in ((-0.25, 0), (0.25, 0.05), (0, -0.1), (0.05, 0.15)):
            out.append((self.mat, blob([dx * w, self.y0 + h * 0.78, dz * w], [w * 0.28] * 3, 0)))
        return out


@dataclass
class CorrShelfFigurine:
    """小公仔（照片 #9048 下側入口段：白色小貓、粉色小豬）：圓滾滾的身體＋兩個小耳朵。"""

    width: float = 0.1
    y0: float = 0.0
    mat: str = "cshelf_plush_white"

    def parts(self):
        s = self.width
        out = [(self.mat, blob([0, s * 0.45, 0], [s * 0.5, s * 0.45, s * 0.45]))]
        for sx in (-1, 1):
            out.append((self.mat, blob([sx * s * 0.25, s * 0.88, 0], [s * 0.1] * 3, 0)))
        for _, m in out:
            m.apply_translation([0, self.y0, 0])
        return out


@dataclass
class CorrShelfHelmet:
    """寶貝球造型的大球（照片 #6468 下側右段上層）：上半咖啡色、下半白色、中間一圈黑帶、正面一顆白鈕。"""

    width: float = 0.3
    y0: float = 0.0

    def parts(self):
        r, y = self.width / 2, self.y0 + self.width / 2
        top = trimesh.creation.icosphere(subdivisions=2, radius=r)
        top = top.slice_plane([0, 0, 0], [0, 1, 0], cap=True)
        bot = top.copy()
        bot.apply_transform(trimesh.transformations.rotation_matrix(np.pi, [1, 0, 0]))
        top.apply_translation([0, y, 0])
        bot.apply_translation([0, y, 0])
        return [("cshelf_helmet_brown", top), ("cshelf_plush_white", bot),
                ("cshelf_book_black", cylinder([0, y - 0.02, 0], [0, y + 0.02, 0], r * 1.01, 14)),
                ("cshelf_plush_white", cylinder([0, y, r * 0.95], [0, y, r * 1.06], r * 0.22, 10))]


@dataclass
class CorrShelfLaserCut:
    """雷切木作品（照片 #6468 下側右段第三層）：兩台小投石車、一座木塔、一把黑色彎刀。"""

    y0: float = 0.0

    def parts(self):
        y = self.y0
        out = []
        for x, z in ((-0.17, 0.05), (-0.05, -0.08)):  # 投石車：底座＋兩片側板＋橫桿
            out.append(("cshelf_ply", box([x, y + 0.02, z], [0.16, 0.04, 0.07])))
            out.append(("cshelf_ply", box([x, y + 0.06, z], [0.03, 0.05, 0.08])))
        out.append(("cshelf_ply", box([0.17, y + 0.1, -0.02], [0.07, 0.2, 0.07])))  # 木塔
        out.append(("cshelf_ply", box([0.17, y + 0.21, -0.02], [0.09, 0.02, 0.09])))
        out.append(("cshelf_book_black", box([0.04, y + 0.012, 0.06], [0.28, 0.024, 0.035], np.radians(25))))  # 彎刀
        return out
