"""小舞台的關著的門（貼牆畫，牆不開洞）：逃生梯防火門（橫推把、兩側深灰邊條、門上綠色出口燈）、
「數位科技創新教室」圓窗門（木紋門板、圓窗、黑色撥桿把手），以及門上的牌子（公告框、防空避難牌、教室門牌的立體字）。
原點在物件底邊中點（牆面或門板面上），正面朝 +z、背面貼 z=0，單位公尺；材質前綴 stdoors_。
立體字：text_mesh() 用 PIL 把字畫成點陣、cv2 描輪廓成多邊形再擠出（不用額外套件）；找不到字型就不出字。"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]

FRAME_D = 0.04  # 門框凸出牆面
LEAF_Z = 0.012  # 門板正面離牆面


FONT_ZH = ("/System/Library/Fonts/STHeiti Medium.ttc", 0)  # 黑體 繁中


@lru_cache(maxsize=256)
def _glyphs(text: str, font: str, index: int, px: int = 128):
    """整串字的輪廓（shapely 多邊形，單位＝字級 em，x 從字串左邊、y 往上、0＝基線）。"""
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    f = ImageFont.truetype(font, px, index=index)
    l, t, r, b = f.getbbox(text, anchor="ls")
    pad = 4
    W, H = r - l + 2 * pad, b - t + 2 * pad
    im = Image.new("L", (W, H), 0)
    ox, oy = pad - l, pad - t  # 基線左端在影像中的位置
    ImageDraw.Draw(im).text((ox, oy), text, font=f, fill=255, anchor="ls")
    a = (np.asarray(im) > 127).astype(np.uint8) * 255
    cs, hier = cv2.findContours(a, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hier is None:
        return ()
    hier = hier[0]
    conv = lambda c: [((x - ox) / px, (oy - y) / px) for x, y in cv2.approxPolyDP(c, 0.9, True)[:, 0]]
    polys = []
    for i, c in enumerate(cs):
        if hier[i][3] != -1 or len(c) < 3:
            continue
        holes, j = [], hier[i][2]
        while j != -1:
            if len(cs[j]) >= 3:
                holes.append(conv(cs[j]))
            j = hier[j][0]
        ext = conv(c)
        if len(ext) >= 3:
            polys.append(Polygon(ext, [h for h in holes if len(h) >= 3]).buffer(0))
    g = unary_union(polys)
    return tuple(getattr(g, "geoms", [g]))


def text_mesh(text: str, size: float, x: float, y: float, z: float, depth: float = 0.0015,
              width: float | None = None, spread: bool = False, font: tuple[str, int] = FONT_ZH) -> trimesh.Trimesh | None:
    """立體字：字級 size（m），字的墨跡框中心放在 (x, y)，背面貼 z、往 +z 擠出 depth。
    width：最寬多少（太寬就整串等比縮小）；spread=True 時改成每個字平均排滿 width（字距照照片拉開）。"""
    from shapely import affinity

    if not Path(font[0]).exists():
        return None
    if spread and width and len(text) > 1:
        cell = width / len(text)
        polys = []
        for k, ch in enumerate(text):
            gs = _glyphs(ch, *font)
            if not gs:
                continue
            gx0 = min(g.bounds[0] for g in gs); gx1 = max(g.bounds[2] for g in gs)
            dx = (k + 0.5) * cell / size - (gx0 + gx1) / 2
            polys += [affinity.translate(g, dx, 0) for g in gs]
        sc = size
    else:
        polys = list(_glyphs(text, *font))
        nat = (max(g.bounds[2] for g in polys) - min(g.bounds[0] for g in polys)) * size if polys else 0
        sc = size * (min(1.0, width / nat) if width and nat else 1.0)
    if not polys:
        return None
    x0 = min(g.bounds[0] for g in polys); x1 = max(g.bounds[2] for g in polys)
    y0 = min(g.bounds[1] for g in polys); y1 = max(g.bounds[3] for g in polys)
    ms = []
    for g in polys:
        g = affinity.translate(g, -(x0 + x1) / 2, -(y0 + y1) / 2)
        g = affinity.scale(g, sc, sc, origin=(0, 0))
        if g.area < 1e-8:
            continue
        m = trimesh.creation.extrude_polygon(g, depth)
        m.apply_translation([x, y, z])
        ms.append(m)
    return trimesh.util.concatenate(ms) if ms else None


def _txt(out: list, mat: str, *a, **k) -> None:
    m = text_mesh(*a, **k)
    if m is not None:
        out.append((mat, m))


def _frame(width: float, height: float, t: float) -> list[Part]:
    """深灰門框：左右立框＋上框，凸出牆面 FRAME_D。"""
    return [
        ("stdoors_frame", box([-(width - t) / 2, height / 2, FRAME_D / 2], [t, height, FRAME_D])),
        ("stdoors_frame", box([(width - t) / 2, height / 2, FRAME_D / 2], [t, height, FRAME_D])),
        ("stdoors_frame", box([0, height - t / 2, FRAME_D / 2], [width, t, FRAME_D])),
    ]


@dataclass
class StageDoorsFire:
    """逃生梯防火門：深灰門框、木紋門板（兩側深灰邊條）、不鏽鋼橫推把、門上綠色出口燈（照片 #3552、#3072、#7396、#7228）。關著，畫在牆上。"""

    width: float = 0.95  # 門框外寬
    height: float = 2.15  # 門框頂
    frame: float = 0.05
    strip_l: float = 0.12  # 門板 −x 側深灰邊條寬
    strip_r: float = 0.2  # 門板 +x 側深灰邊條寬（鉸鏈側，比較寬）
    bar_y: float = 0.98  # 橫推把高
    exit_sign: bool = True
    sign_y: float = 2.24  # 出口燈中心高
    sign_x: float = 0.0  # 出口燈中心的 x
    sign_w: float = 0.36  # 出口燈寬

    def parts(self) -> list[Part]:
        w, h, t = self.width, self.height, self.frame
        lw, lh = w - 2 * t, h - t  # 門板
        z = LEAF_Z / 2
        x0 = -lw / 2
        out = _frame(w, h, t)
        wood = lw - self.strip_l - self.strip_r
        out.append(("stdoors_strip", box([x0 + self.strip_l / 2, lh / 2, z], [self.strip_l, lh, LEAF_Z])))
        out.append(("stdoors_wood", box([x0 + self.strip_l + wood / 2, lh / 2, z], [wood, lh, LEAF_Z])))
        out.append(("stdoors_strip", box([lw / 2 - self.strip_r / 2, lh / 2, z], [self.strip_r, lh, LEAF_Z])))
        # 橫推把：−x 端機盒、橫桿、+x 端座
        by, bz = self.bar_y, LEAF_Z + 0.045
        bl, br = x0 + 0.04, lw / 2 - 0.08
        out.append(("stdoors_steel", box([bl + 0.04, by, LEAF_Z + 0.035], [0.08, 0.075, 0.07])))
        out.append(("stdoors_steel", cylinder([bl + 0.08, by, bz], [br, by, bz], 0.018, 10)))
        out.append(("stdoors_steel", box([br, by, LEAF_Z + 0.03], [0.04, 0.05, 0.06])))
        if self.exit_sign:
            out.append(("stdoors_exit", box([self.sign_x, self.sign_y, 0.04], [self.sign_w, 0.13, 0.06])))
            out.append(("lamp_glow", box([self.sign_x, self.sign_y, 0.0705], [self.sign_w - 0.06, 0.09, 0.002])))
            out.append(("stdoors_exit", box([self.sign_x, self.sign_y, 0.0715], [self.sign_w * 0.6, 0.07, 0.002])))
        return out


@dataclass
class StageDoorsClassroom:
    """數位科技創新教室門：深灰門框、淺木紋門板、上半圓窗（白框、淺藍玻璃）、+x 側黑色撥桿把手（門牌、教室名字是另一件 StageDoorsClassName）（照片 #3072、#2628）。關著，畫在牆上。"""

    width: float = 0.98
    height: float = 2.12
    frame: float = 0.06
    win_r: float = 0.14
    win_x: float = 0.0
    win_y: float = 1.45
    lever_y: float = 1.0

    def parts(self) -> list[Part]:
        w, h, t = self.width, self.height, self.frame
        lw, lh = w - 2 * t, h - t
        out = _frame(w, h, t)
        out.append(("stdoors_cwood", box([0, lh / 2, LEAF_Z / 2], [lw, lh, LEAF_Z])))
        zr = LEAF_Z
        out.append(("stdoors_rim", cylinder([self.win_x, self.win_y, zr - 0.002], [self.win_x, self.win_y, zr + 0.012], self.win_r + 0.025, 28)))
        out.append(("stdoors_winglass", cylinder([self.win_x, self.win_y, zr + 0.012], [self.win_x, self.win_y, zr + 0.014], self.win_r, 28)))
        # 撥桿把手：圓座＋往 −x 伸的桿
        lx = lw / 2 - 0.07
        out.append(("black_metal", cylinder([lx, self.lever_y, zr], [lx, self.lever_y, zr + 0.05], 0.025, 12)))
        out.append(("black_metal", box([lx - 0.06, self.lever_y, zr + 0.06], [0.14, 0.02, 0.02])))
        return out


@dataclass
class StageDoorsPlate:
    """門上的素面牌子：一塊薄板（白色標籤、藍色小牌），mat 換顏色。背面貼門板。"""

    width: float = 0.2
    height: float = 0.1
    depth: float = 0.003
    y0: float = 1.0
    mat: str = "stdoors_white"

    def parts(self) -> list[Part]:
        return [(self.mat, box([0, self.y0 + self.height / 2, self.depth / 2], [self.width, self.height, self.depth]))]


@dataclass
class StageDoorsIconPlate:
    """藍色小說明牌：深藍底、三排白色小圖示和字（示意，照片 #3552、#3708）。"""

    width: float = 0.145
    height: float = 0.125
    y0: float = 1.145

    def parts(self) -> list[Part]:
        w, h, y0 = self.width, self.height, self.y0
        out: list[Part] = [("stdoors_navy", box([0, y0 + h / 2, 0.0015], [w, h, 0.003]))]
        for r in range(3):
            yy = y0 + h * (0.78 - r * 0.28)
            out.append(("stdoors_white", box([-w * 0.36, yy, 0.0035], [0.018, 0.022, 0.001])))
            out.append(("stdoors_white", box([-w * 0.2, yy, 0.0035], [0.012, 0.022, 0.001])))
            out.append(("stdoors_white", box([w * 0.18, yy, 0.0035], [w * 0.42, 0.006, 0.001])))
        return out


@dataclass
class StageDoorsFramedPlate:
    """框框牌：底板（mat）＋一圈內縮的白框線，用來模擬公告框（照片 #7396：門上的藍框公告）。"""

    width: float = 0.27
    height: float = 0.21
    y0: float = 1.57
    border: float = 0.02  # 白框離邊
    line: float = 0.008  # 白框線寬
    mat: str = "stdoors_navy"

    def parts(self) -> list[Part]:
        w, h, y0, e, t = self.width, self.height, self.y0, self.border, self.line
        cy, z = y0 + h / 2, 0.0035
        iw, ih = w - 2 * e, h - 2 * e
        return [(self.mat, box([0, cy, 0.0015], [w, h, 0.003])),
                ("stdoors_white", box([0, cy + ih / 2 - t / 2, z], [iw, t, 0.001])),
                ("stdoors_white", box([0, cy - ih / 2 + t / 2, z], [iw, t, 0.001])),
                ("stdoors_white", box([-iw / 2 + t / 2, cy, z], [t, ih, 0.001])),
                ("stdoors_white", box([iw / 2 - t / 2, cy, z], [t, ih, 0.001]))]


@dataclass
class StageDoorsNotice:
    """門上公告框：深藍外框＋白紙，紙上印平面圖（左邊幾條灰線、右邊灰色方框、底下綠色小格），示意用（照片 #3552、#3708）。"""

    width: float = 0.31
    height: float = 0.235
    y0: float = 1.37
    frame: float = 0.015

    def parts(self) -> list[Part]:
        w, h, y0, f = self.width, self.height, self.y0, self.frame
        cy = y0 + h / 2
        pw, ph = w - 2 * f, h - 2 * f
        out: list[Part] = [("stdoors_navy", box([0, cy, 0.0015], [w, h, 0.003])),
                           ("stdoors_white", box([0, cy, 0.0035], [pw, ph, 0.001]))]
        z = 0.0045
        for k in range(5):  # 左邊樓層表
            out.append(("stdoors_ink", box([-pw * 0.33, cy + ph * (0.3 - k * 0.13), z], [pw * 0.22, 0.004, 0.001])))
        out.append(("stdoors_ink", box([pw * 0.08, cy + ph * 0.05, z], [pw * 0.32, ph * 0.5, 0.0008])))  # 平面圖
        out.append(("stdoors_paper2", box([pw * 0.08, cy + ph * 0.05, z + 0.0004], [pw * 0.28, ph * 0.44, 0.0008])))
        for k in range(6):  # 右邊說明欄
            out.append(("stdoors_ink", box([pw * 0.38, cy + ph * (0.28 - k * 0.09), z], [pw * 0.13, 0.003, 0.001])))
        out.append(("stdoors_green", box([-pw * 0.42, cy - ph * 0.4, z], [pw * 0.08, ph * 0.1, 0.001])))
        out.append(("stdoors_ink", box([pw * 0.05, cy - ph * 0.4, z], [pw * 0.75, 0.003, 0.001])))
        return out


@dataclass
class StageDoorsShelterSign:
    """防空避難牌：白底；上方黃圓＋深藍針尖的定位圖示（裡面紅色小箭頭），中間黑字「防空避難」、灰色英文，底下紅色往 −x 的箭頭（照片 #3552、#3708）。"""

    width: float = 0.27
    height: float = 0.31
    y0: float = 1.04

    def parts(self) -> list[Part]:
        w, h, y0 = self.width, self.height, self.y0
        out: list[Part] = [("stdoors_white", box([0, y0 + h / 2, 0.0015], [w, h, 0.003]))]
        z = 0.003
        # 定位針：黃圓＋下方深藍三角形針尖，圓的下半圈也是深藍
        cy, r = y0 + h * 0.76, h * 0.17
        tip = trimesh.creation.extrude_polygon(__import__("shapely.geometry").geometry.Polygon(
            [(-r * 0.85, cy - r * 0.5), (r * 0.85, cy - r * 0.5), (0, cy - r * 1.55)]), 0.001)
        tip.apply_translation([0, 0, z])
        out.append(("stdoors_navy", tip))
        out.append(("stdoors_navy", cylinder([0, cy, z], [0, cy, z + 0.001], r, 32)))
        out.append(("stdoors_yellow", cylinder([0, cy + r * 0.12, z + 0.001], [0, cy + r * 0.12, z + 0.002], r * 0.86, 32)))
        for k in range(3):  # 深藍樓梯
            out.append(("stdoors_navy", box([r * (0.05 + k * 0.22), cy - r * (0.45 - k * 0.2), z + 0.0025], [r * 0.22, r * 0.12, 0.001])))
        out.append(("stdoors_navy", cylinder([r * 0.25, cy + r * 0.55, z + 0.002], [r * 0.25, cy + r * 0.55, z + 0.003], r * 0.11, 12)))  # 小人頭
        out.append(("stdoors_navy", box([r * 0.2, cy + r * 0.2, z + 0.0025], [r * 0.12, r * 0.45, 0.001], yaw=0)))  # 小人身體
        out.append(("stdoors_red", box([-r * 0.35, cy - r * 0.05, z + 0.0028], [r * 0.55, r * 0.12, 0.001])))  # 紅箭頭（斜向往左下）
        out.append(("stdoors_red", box([-r * 0.58, cy + r * 0.05, z + 0.0028], [r * 0.12, r * 0.3, 0.001])))
        _txt(out, "stdoors_ink", "防空避難", h * 0.115, 0, y0 + h * 0.42, z, width=w * 0.8)
        _txt(out, "stdoors_grey", "Air Defense Shelter", h * 0.04, 0, y0 + h * 0.31, z, width=w * 0.6)
        # 紅箭頭（尖端朝 −x）
        ay, L = y0 + h * 0.15, w * 0.62
        out.append(("stdoors_red", box([h * 0.03, ay, z + 0.0005], [L - h * 0.06, h * 0.035, 0.001])))
        head = trimesh.creation.extrude_polygon(__import__("shapely.geometry").geometry.Polygon(
            [(-L / 2, ay), (-L / 2 + h * 0.07, ay + h * 0.05), (-L / 2 + h * 0.07, ay - h * 0.05)]), 0.001)
        head.apply_translation([0, 0, z])
        out.append(("stdoors_red", head))
        return out


@dataclass
class StageDoorsClassName:
    """教室門牌：上方深藍小牌白字「創造力坊」（左邊白色小標誌），下面深灰大字「數位科技創新教室」、英文小字一行（照片 #3072、#3060）。字是擠出 1.5 mm 的立體字，背面貼門板。"""

    plaque_w: float = 0.23
    plaque_h: float = 0.08
    plaque_y: float = 1.96  # 小牌中心高
    zh_y: float = 1.875  # 中文字中心高
    zh_size: float = 0.068
    zh_w: float = 0.64  # 中文整行寬（字距拉開排滿）
    en_y: float = 1.80
    en_size: float = 0.026
    en_w: float = 0.62
    x: float = 0.0

    def parts(self) -> list[Part]:
        x, pw, ph = self.x, self.plaque_w, self.plaque_h
        out: list[Part] = [("stdoors_navy", box([x, self.plaque_y, 0.002], [pw, ph, 0.004]))]
        out.append(("stdoors_white", box([x - pw * 0.36, self.plaque_y, 0.0045], [0.022, 0.028, 0.001])))
        _txt(out, "stdoors_white", "創造力坊", ph * 0.5, x + pw * 0.08, self.plaque_y, 0.004, width=pw * 0.62, spread=True)
        _txt(out, "stdoors_text", "數位科技創新教室", self.zh_size, x, self.zh_y, 0.0, width=self.zh_w, spread=True)
        _txt(out, "stdoors_text", "Innovative Digital Technology Classroom", self.en_size, x, self.en_y, 0.0, width=self.en_w)
        return out
