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

    def parts(self) -> list[Part]:
        out: list[Part] = []
        sh, w, d = self.seat_h, self.width, self.depth
        out.append(("fabric_green", box([0, sh - self.seat_t / 2, 0], [w, self.seat_t, d])))
        # 椅背：五片沿弧排列的薄板，略往後仰
        for k in np.linspace(-1, 1, 5):
            ang = k * 0.45
            x, z = np.sin(ang) * w / 2, -d / 2 + (1 - np.cos(ang)) * w / 2 * 0.5
            panel = box([0, 0, 0], [w / 4.2, self.back_h - sh, 0.05], 0.0)
            T = trimesh.transformations.rotation_matrix(-0.12, [1, 0, 0])
            T = trimesh.transformations.rotation_matrix(-ang, [0, 1, 0]) @ T
            T[:3, 3] = [x, (sh + self.back_h) / 2 - 0.02, z]
            panel.apply_transform(T)
            out.append(("fabric_green", panel))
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
