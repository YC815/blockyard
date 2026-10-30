"""參數化家具：原點在家具正下方地面、正面朝 +z、單位公尺。造型照自主教室的照片；尺寸是預設值，再用掃描點最佳化。
每個函式回傳 [(材質名, 網格)]（家具自己的座標），place() 再搬到世界座標。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


@dataclass
class DiningTable:
    """木紋方桌：木紋桌面、桌面下黑色方框、黑色方柱、黑色方形底板（照片 #5720、#2090）。"""

    width: float = 0.70  # x
    depth: float = 0.85  # z
    height: float = 0.74
    top_t: float = 0.035
    column: float = 0.08
    base: float = 0.45
    base_t: float = 0.02

    def parts(self) -> list[Part]:
        h, t = self.height, self.top_t
        frame = min(self.width, self.depth) * 0.7
        return [
            ("wood", box([0, h - t / 2, 0], [self.width, t, self.depth])),
            ("black_metal", box([0, h - t - 0.02, 0], [frame, 0.04, frame])),
            ("black_metal", box([0, (h - t) / 2, 0], [self.column, h - t, self.column])),
            ("black_metal", box([0, self.base_t / 2, 0], [self.base, self.base_t, self.base])),
        ]


@dataclass
class ShellChair:
    """灰綠色軟墊殼椅：一體的座面＋微彎椅背，四支往外斜的黑色細腳、金色腳套（照片 #12、#5868）。正面（坐的人面向）朝 +z。"""

    seat_h: float = 0.46
    width: float = 0.47
    depth: float = 0.50
    back_h: float = 0.88  # 椅背頂離地
    seat_t: float = 0.07
    leg_r: float = 0.012
    mat: str = "fabric_green"  # 座面＋椅背的材質（走廊開放教室的黑色網椅用 mesh_black）

    def parts(self) -> list[Part]:
        out: list[Part] = []
        sh, w, d = self.seat_h, self.width, self.depth
        out.append((self.mat, box([0, sh - self.seat_t / 2, 0], [w, self.seat_t, d])))
        # 椅背：五片沿弧排列的薄板，略往後仰
        for k in np.linspace(-1, 1, 5):
            ang = k * 0.45
            x, z = np.sin(ang) * w / 2, -d / 2 + (1 - np.cos(ang)) * w / 2 * 0.5
            panel = box([0, 0, 0], [w / 4.2, self.back_h - sh, 0.05], 0.0)
            T = trimesh.transformations.rotation_matrix(-0.12, [1, 0, 0])
            T = trimesh.transformations.rotation_matrix(-ang, [0, 1, 0]) @ T
            T[:3, 3] = [x, (sh + self.back_h) / 2 - 0.02, z]
            panel.apply_transform(T)
            out.append((self.mat, panel))
        for sx in (-1, 1):
            for sz in (-1, 1):
                top = np.array([sx * (w / 2 - 0.06), sh - self.seat_t, sz * (d / 2 - 0.06)])
                foot = np.array([sx * (w / 2 - 0.01), 0.025, sz * (d / 2 - 0.01)])
                out.append(("black_metal", cylinder(top, foot, self.leg_r)))
                out.append(("gold", cylinder(foot, foot - [0, 0.025, 0], self.leg_r * 1.1)))
        return out


@dataclass
class BarTable:
    """高腳木桌：木紋桌面、四支黑色方管腳、腳之間的黑色踏腳橫桿（照片 #2405、#2968）。"""

    width: float = 2.40
    depth: float = 1.10
    height: float = 1.05
    top_t: float = 0.035
    leg: float = 0.04

    def parts(self) -> list[Part]:
        h, w, d, t, g = self.height, self.width, self.depth, self.top_t, self.leg
        out: list[Part] = [("wood", box([0, h - t / 2, 0], [w, t, d]))]
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append(("black_metal", box([sx * (w / 2 - 0.08), (h - t) / 2, sz * (d / 2 - 0.08)], [g, h - t, g])))
        for sz in (-1, 1):
            out.append(("black_metal", box([0, 0.25, sz * (d / 2 - 0.08)], [w - 0.16, 0.025, 0.025])))
        return out


@dataclass
class Carrel:
    """高腳隔板自習桌：一長條木紋桌面，座位之間有圓頂木隔板，桌面下黑色方管腳（照片 #3140、#3875、#11352）。座位沿 x 排、人坐在 +z 側。"""

    length: float = 2.40
    depth: float = 0.60
    height: float = 1.05
    seats: int = 3
    divider_h: float = 0.45  # 隔板高出桌面多少
    top_t: float = 0.035
    leg: float = 0.04
    double: bool = False  # 雙面自習島：中間一道背板，兩側都有座位（照片 #11352 中間那座）

    def parts(self) -> list[Part]:
        h, L, d, t = self.height, self.length, self.depth, self.top_t
        dh = self.divider_h
        out: list[Part] = [("wood", box([0, h - t / 2, 0], [L, t, d]))]
        back_z = 0.0 if self.double else -d / 2 + 0.0125
        span = d - 0.04 if self.double else d - 0.04
        for x in np.linspace(-L / 2, L / 2, self.seats + 1):  # 兩端與座位之間各一片
            out.append(("wood", box([x, h + dh / 2, 0.0 if self.double else -0.02], [0.025, dh, span])))
        out.append(("wood", box([0, h + dh / 2, back_z], [L, dh, 0.025])))  # 背板
        for x in (-L / 2 + 0.05, L / 2 - 0.05):
            for z in (-d / 2 + 0.05, d / 2 - 0.05):
                out.append(("black_metal", box([x, (h - t) / 2, z], [self.leg, h - t, self.leg])))
        for z in ((-1, 1) if self.double else (1,)):  # 踏腳橫桿
            out.append(("black_metal", box([0, 0.3, z * (d / 2 - 0.05)], [L - 0.1, 0.025, 0.025])))
        return out


@dataclass
class BarStool:
    """高腳椅：淺棕色皮革座面＋矮靠背，四支黑色細腳、腳間一圈踏腳（照片 #4446、#11352）。正面朝 +z。"""

    seat_h: float = 0.75
    width: float = 0.44
    depth: float = 0.42
    back: float = 0.25  # 靠背高出座面
    leg_r: float = 0.011

    def parts(self) -> list[Part]:
        sh, w, d = self.seat_h, self.width, self.depth
        out: list[Part] = [("leather_tan", box([0, sh - 0.03, 0], [w, 0.06, d]))]
        back = box([0, sh + self.back / 2, -d / 2 + 0.03], [w * 0.9, self.back, 0.05])
        T = trimesh.transformations.rotation_matrix(-0.15, [1, 0, 0], point=[0, sh, -d / 2])
        back.apply_transform(T)
        out.append(("leather_tan", back))
        feet = []
        for sx in (-1, 1):
            for sz in (-1, 1):
                top = np.array([sx * (w / 2 - 0.05), sh - 0.06, sz * (d / 2 - 0.05)])
                foot = np.array([sx * (w / 2 + 0.02), 0.0, sz * (d / 2 + 0.02)])
                out.append(("black_metal", cylinder(top, foot, self.leg_r)))
                feet.append(top + (foot - top) * 0.6)
        for i in range(4):  # 踏腳：四支腳在 60% 高度處連成一圈
            a, b = feet[[0, 1, 3, 2][i]], feet[[1, 3, 2, 0][i]]
            out.append(("black_metal", cylinder(a, b, 0.009)))
        return out


@dataclass
class Banquette:
    """靠牆軟墊長椅：深色木底座（比桌面深，照片 #5720、#132）、淺灰綠座墊、靠牆椅背（照片 #126、#1728）。沿 x 長 length，靠牆側在 −z。"""

    length: float = 2.0
    seat_h: float = 0.45
    depth: float = 0.50
    back_h: float = 0.95
    back_t: float = 0.10

    def parts(self) -> list[Part]:
        L, sh, d = self.length, self.seat_h, self.depth
        return [
            ("bench_wood", box([0, (sh - 0.10) / 2, 0.01], [L, sh - 0.10, d - 0.02])),
            ("fabric_light", box([0, sh - 0.05, 0], [L, 0.10, d])),
            ("fabric_light", box([0, (sh + self.back_h) / 2, -d / 2 + self.back_t / 2], [L, self.back_h - sh, self.back_t])),
        ]


@dataclass
class Pendant:
    """吊燈：白色球燈（照片 #132，用餐區）或黑色錐形燈（照片 #11352，自習區），細線吊到天花板。原點在燈正下方的地面。"""

    style: str = "globe"
    bottom: float = 1.95  # 燈底離地
    ceiling: float = 2.99  # 吊線頂離地

    def parts(self) -> list[Part]:
        b = self.bottom
        if self.style == "globe":
            shade = ("lamp_glow", trimesh.creation.icosphere(2, radius=0.13).apply_translation([0, b + 0.13, 0]))
            top = b + 0.26
        else:
            cone = trimesh.creation.cone(radius=0.11, height=0.28, sections=16)
            cone.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))  # 尖端朝上
            cone.apply_translation([0, b, 0])
            shade = ("black_metal", cone)
            top = b + 0.28
        return [shade, ("black_metal", cylinder([0, top, 0], [0, self.ceiling, 0], 0.003, 6)),
                *([("lamp_glow", trimesh.creation.cylinder(radius=0.08, height=0.01).apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0])).apply_translation([0, b + 0.005, 0]))] if self.style != "globe" else [])]


@dataclass
class WallBoard:
    """牆上的白板：白色薄板，下緣一條黑色板溝（照片 #132、#6086 後牆三片；高度從 wall 20 照片正射截圖量：板溝離地約 1.16 m）。
    背面貼牆（本地 z = 0）、正面朝 +z。清單只要給大概位置，組房間時貼到最近的牆上。"""

    width: float = 1.7
    bottom: float = 1.18
    top: float = 2.25
    thick: float = 0.02
    tray: bool = True
    on_wall = True

    def parts(self) -> list[Part]:
        b, t, w = self.bottom, self.top, self.width
        out: list[Part] = [("board_white", box([0, (b + t) / 2, self.thick / 2], [w, t - b, self.thick]))]
        if self.tray:
            out.append(("black_metal", box([0, b - 0.02, 0.03], [w, 0.04, 0.06])))
        return out


@dataclass
class Workbench:
    """工作桌：方管桌腳、桌面下一圈框、離地 15 cm 一層下層板（照片跨域 #1836、#2532：黑色長桌）。top：桌面與下層板的材質名。"""

    width: float = 2.4
    depth: float = 1.2
    height: float = 0.85
    top_t: float = 0.03
    leg: float = 0.05
    shelf: bool = True
    top: str = "black_top"

    def parts(self) -> list[Part]:
        w, d, h, t, g = self.width, self.depth, self.height, self.top_t, self.leg
        out: list[Part] = [(self.top, box([0, h - t / 2, 0], [w, t, d]))]
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append(("black_metal", box([sx * (w / 2 - g / 2), (h - t) / 2, sz * (d / 2 - g / 2)], [g, h - t, g])))
        out += [("black_metal", box([0, h - t - 0.03, sz * (d / 2 - g / 2)], [w - g, 0.06, g])) for sz in (-1, 1)]
        out += [("black_metal", box([sx * (w / 2 - g / 2), h - t - 0.03, 0], [g, 0.06, d - g])) for sx in (-1, 1)]
        if self.shelf:
            out.append((self.top, box([0, 0.15, 0], [w - 2 * g, 0.02, d - 2 * g])))
        return out


@dataclass
class Counter:
    """靠牆檯面：下櫃（body）＋往前凸 2 cm 的檯面板（top），底部 8 cm 踢腳內縮（照片跨域 #72、#6216：灰色檯面、木紋下櫃）。沿 x 長 length，靠牆側 −z。"""

    length: float = 2.4
    depth: float = 0.6
    height: float = 0.9
    top: str = "counter_top"
    body: str = "cabinet_wood"

    def parts(self) -> list[Part]:
        L, d, h = self.length, self.depth, self.height
        return [(self.top, box([0, h - 0.02, 0.01], [L, 0.04, d + 0.02])),
                (self.body, box([0, (h - 0.04 + 0.08) / 2, -0.02], [L, h - 0.04 - 0.08, d - 0.04])),
                ("black_metal", box([0, 0.04, -0.06], [L, 0.08, d - 0.12]))]


@dataclass
class MetalStool:
    """金屬方凳（Tolix 款）：方座面、四支往外斜的腳、腳間一圈橫桿（照片跨域 #2532：黑色、黃色）。mat：顏色材質名。"""

    seat_h: float = 0.46
    width: float = 0.33
    mat: str = "stool_black"

    def parts(self) -> list[Part]:
        h, w = self.seat_h, self.width
        out: list[Part] = [(self.mat, box([0, h - 0.015, 0], [w, 0.03, w]))]
        for sx in (-1, 1):
            for sz in (-1, 1):
                top = np.array([sx * (w / 2 - 0.03), h - 0.03, sz * (w / 2 - 0.03)])
                foot = np.array([sx * (w / 2 + 0.03), 0.0, sz * (w / 2 + 0.03)])
                out.append((self.mat, cylinder(top, foot, 0.014, 8)))
        ring = [np.array([sx * (w / 2 + 0.01), 0.22, sz * (w / 2 + 0.01)]) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        out += [(self.mat, cylinder(ring[i], ring[(i + 1) % 4], 0.008, 6)) for i in range(4)]
        return out


@dataclass
class RoundTable:
    """圓桌：圓桌面（中間可挖洞，走廊開放教室的大圓桌是好幾塊拼的、中間有洞，照片 #17664）＋一圈細桌腳。"""

    radius: float = 0.9
    height: float = 0.75
    hole: float = 0.0
    top: str = "table_white"
    legs: int = 6

    def parts(self) -> list[Part]:
        r, h = self.radius, self.height
        disk = trimesh.creation.annulus(self.hole, r, 0.03, sections=48) if self.hole > 0 else trimesh.creation.cylinder(r, 0.03, sections=48)
        disk.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
        disk.apply_translation([0, h - 0.015, 0])
        out: list[Part] = [(self.top, disk)]
        for k in range(self.legs):
            a = 2 * np.pi * k / self.legs
            p = np.array([np.cos(a) * r * 0.8, 0, np.sin(a) * r * 0.8])
            out.append(("black_metal", cylinder(p, p + [0, h - 0.03, 0], 0.015, 8)))
        return out


@dataclass
class Block:
    """實心方塊（舞台平台、矮櫃之類）：mat 材質名。"""

    width: float = 1.0
    depth: float = 1.0
    height: float = 0.25
    mat: str = "block"

    def parts(self) -> list[Part]:
        return [(self.mat, box([0, self.height / 2, 0], [self.width, self.height, self.depth]))]


@dataclass
class GlassWall:
    """玻璃隔間：黑色金屬框（柱子約每 1.2 m 一支、上下橫桿）＋半透明玻璃（照片跨域 #2304、#5472）。沿 x 長 length，厚度在 z 置中。
    玻璃深度相機量不到，位置從框的柱子量。"""

    length: float = 2.0
    height: float = 2.4
    frame: float = 0.05

    def parts(self) -> list[Part]:
        L, h, f = self.length, self.height, self.frame
        n = max(1, int(round(L / 1.2)))
        out: list[Part] = [("black_metal", box([x, h / 2, 0], [f, h, f])) for x in np.linspace(-L / 2 + f / 2, L / 2 - f / 2, n + 1)]
        out += [("black_metal", box([0, y, 0], [L, f, f])) for y in (f / 2, h - f / 2)]
        out.append(("glass", box([0, h / 2, 0], [L - f, h - 2 * f, 0.01])))
        return out


@dataclass
class PhotoBox:
    """照片方塊：外形是一個方塊，正面（+z）整張貼錄影裡最正對的照片，側面用照片的中位色。
    機器、櫃子、書櫃、黑板這類款式太多、不值得寫參數化模型的東西用它。y0：底部離地（掛牆的板子）。"""

    width: float = 1.0
    depth: float = 0.6
    height: float = 1.0
    y0: float = 0.0
    key: str = "photo"  # 材質名：正面 key、其他面 key_side（組房間時用清單的 id）
    pick: int | None = None  # 指定錄影幀號（取附近幾幀裡最清楚的）；None＝自動挑最正對的
    tol: float | None = None  # 遮擋檢查的深度容許（公尺）；背板（封住沒掃到的空間，照片內容在牆後面）給大數字＝不檢查
    min_front: float = 0.3  # 接受多斜的照片（視線與正面夾角的 cos）：只有斜拍時給 0.1，plane_patch 會校正成正射

    def parts(self) -> list[Part]:
        w, d, h, y0 = self.width, self.depth, self.height, self.y0
        return [(f"{self.key}_side", box([0, y0 + h / 2, 0], [w, h, d])), (self.key, box([0, y0 + h / 2, d / 2 + 0.002], [w, h, 0.004]))]

    def front(self):
        """正面在家具座標的 (中心, 往右, 往下)：plane_patch 用（從正前方看，右手邊是 +x）。"""
        return np.array([0, self.y0 + self.height / 2, self.depth / 2 + 0.004]), np.array([1.0, 0, 0]), np.array([0, -1.0, 0])


def place(parts: list[Part], x: float, z: float, yaw: float, floor_y: float) -> list[Part]:
    """家具座標 → 世界：繞 Y 轉 yaw（弧度），原點放到 (x, floor_y, z)。"""
    T = trimesh.transformations.rotation_matrix(yaw, [0, 1, 0])
    T[:3, 3] = [x, floor_y, z]
    out = []
    for mat, m in parts:
        m = m.copy()
        m.apply_transform(T)
        out.append((mat, m))
    return out
