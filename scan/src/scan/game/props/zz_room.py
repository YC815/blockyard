"""自主教室的建築細節（不是家具）：後牆窗的白色捲簾、門框與圓窗門、天花板的筒燈／方形面板燈／排風扇、
長椅上方燈帶、踢腳板、牆上小東西（溫控面板、插座、管線、監視器）。天花板高度本身用清單的 ceiling_zones 做。
原點在物件正下方地面（貼牆的：原點在牆面上），正面朝 +z（朝房間裡），單位公尺。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def disc_z(cx: float, cy: float, z0: float, z1: float, r: float, sections: int = 32) -> trimesh.Trimesh:
    """軸沿 z 的圓柱（貼牆的圓片：圓窗玻璃、門把底座）。"""
    return cylinder([cx, cy, z0], [cx, cy, z1], r, sections)


def ring_z(cx: float, cy: float, z0: float, z1: float, r0: float, r1: float, sections: int = 32) -> trimesh.Trimesh:
    """軸沿 z 的圓環（圓窗的白框）。"""
    m = trimesh.creation.annulus(r_min=r0, r_max=r1, height=z1 - z0, sections=sections)
    m.apply_translation([cx, cy, (z0 + z1) / 2])
    return m


@dataclass
class ZzRoomBlindBay:
    """後牆一跨窗（照片 #456、#1224、#1416、#132、#180、#6086）：白色鋁框——窗台、中間橫料（約 1.9 m）、窗頂、兩側直料；
    下段整片白色捲簾拉到底，下緣一條黑色底桿壓在窗台上，頂上白色捲軸盒，一側垂一條拉繩；
    上段（氣窗）有的地方也拉下捲簾，有的露出深色玻璃。upper：上段有捲簾的範圍 [x0, x1]（本地 x，跨中心為 0）。
    原點在窗下牆面，牆面是 z = 0，+z 朝房間裡。"""

    width: float = 1.9
    sill: float = 0.93
    transom: float = 1.90
    head: float = 2.32
    upper: tuple = (-10.0, 10.0)
    cord: float = 1.0  # 拉繩在哪一側（+1 右、−1 左）

    def parts(self) -> list[Part]:
        w, s, t, hd = self.width, self.sill, self.transom, self.head
        out = [
            ("zzroom_glass", box([0, (s + hd) / 2, 0.005], [w, hd - s, 0.01])),
            ("zzroom_frame", box([0, s - 0.015, 0.05], [w, 0.03, 0.10])),  # 窗台
            ("zzroom_frame", box([0, t, 0.025], [w, 0.04, 0.05])),  # 中間橫料
            ("zzroom_frame", box([0, hd - 0.02, 0.03], [w, 0.04, 0.06])),  # 窗頂
        ]
        for sx in (-1, 1):
            out.append(("zzroom_frame", box([sx * (w / 2 - 0.02), (s + hd) / 2, 0.025], [0.04, hd - s, 0.05])))
        # 下段捲簾：捲軸盒、布、黑色底桿
        bot = s + 0.025
        out += [
            ("zzroom_frame", box([0, t - 0.06, 0.065], [w - 0.06, 0.08, 0.08])),
            ("zzroom_blind", box([0, (bot + t - 0.1) / 2, 0.06], [w - 0.09, t - 0.1 - bot, 0.006])),
            ("zzroom_bar", box([0, bot + 0.018, 0.065], [w - 0.07, 0.036, 0.024])),
            ("zzroom_frame", cylinder([self.cord * (w / 2 - 0.09), t - 0.1, 0.075], [self.cord * (w / 2 - 0.09), 1.2, 0.075], 0.004, 6)),
        ]
        x0, x1 = max(self.upper[0], -w / 2 + 0.04), min(self.upper[1], w / 2 - 0.04)
        if x1 - x0 > 0.05:  # 上段氣窗的捲簾（拉下來蓋住玻璃的那一段）
            out += [
                ("zzroom_frame", box([(x0 + x1) / 2, hd - 0.08, 0.06], [x1 - x0, 0.07, 0.07])),
                ("zzroom_blind", box([(x0 + x1) / 2, (t + 0.02 + hd - 0.11) / 2, 0.05], [x1 - x0, hd - 0.11 - t - 0.02, 0.006])),
            ]
        return out


ZzRoomBlindBay.no_fit = True


@dataclass
class ZzRoomBox:
    """貼牆的薄長方塊：燈帶、踢腳板、米色牆板、白色線槽、插座面板、溫控面板。牆面 z = 0，往 +z 凸出 depth；沿本地 x 寬 width。"""

    width: float = 1.0
    height: float = 0.08
    depth: float = 0.015
    y0: float = 0.0
    mat: str = "zzroom_skirt"

    def parts(self) -> list[Part]:
        return [(self.mat, box([0, self.y0 + self.height / 2, self.depth / 2], [self.width, self.height, self.depth]))]


ZzRoomBox.no_fit = True


@dataclass
class ZzRoomDownlight:
    """降板上的嵌燈（照片 #132、#6086、#3540、#2916、#3744）：白色圓框＋發光圓片。原點在燈正下方地面，ceiling：降板底面離地。"""

    ceiling: float = 2.37
    r: float = 0.045

    def parts(self) -> list[Part]:
        h = self.ceiling
        return [("zzroom_trim", cylinder([0, h - 0.006, 0], [0, h + 0.01, 0], self.r + 0.017, 24)),
                ("lamp_glow", cylinder([0, h - 0.009, 0], [0, h - 0.006, 0], self.r, 24))]


ZzRoomDownlight.no_fit = True


@dataclass
class ZzRoomPanelLight:
    """挑高深色天花板上的方形面板燈（照片 #6086、#9708、#10875、#9625）：約 60 cm 見方、淺灰窄框、整面發光。"""

    ceiling: float = 2.99
    size: float = 0.6

    def parts(self) -> list[Part]:
        h, a = self.ceiling, self.size
        return [("zzroom_trim", box([0, h - 0.02, 0], [a, 0.04, a])),
                ("lamp_glow", box([0, h - 0.042, 0], [a - 0.05, 0.004, a - 0.05]))]


ZzRoomPanelLight.no_fit = True


@dataclass
class ZzRoomFan:
    """挑高天花板上的米色方形排風扇（照片 #10875、#10836、#9625、#5784）：方形外框、四角弧形出風口、中間圓形格柵和軸心。
    scanbox：底約 2.82 m、約 0.5 m 見方。"""

    ceiling: float = 2.99
    size: float = 0.52
    drop: float = 0.17

    def parts(self) -> list[Part]:
        h, a, d = self.ceiling, self.size, self.drop
        y = h - d
        out = [("zzroom_fan", box([0, h - d / 2, 0], [a, d, a])),
               ("zzroom_fan_dark", cylinder([0, y - 0.004, 0], [0, y + 0.002, 0], 0.17, 32)),
               ("zzroom_fan", cylinder([0, y - 0.012, 0], [0, y - 0.003, 0], 0.045, 16))]
        for k in range(5):  # 格柵的同心圓
            r = 0.06 + 0.024 * k
            m = trimesh.creation.annulus(r_min=r, r_max=r + 0.006, height=0.006, sections=32)
            m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
            m.apply_translation([0, y - 0.006, 0])
            out.append(("zzroom_fan", m))
        for sx in (-1, 1):  # 四角弧形出風口（用斜放的深色短條）
            for sz in (-1, 1):
                out.append(("zzroom_fan_dark", box([sx * a * 0.36, y - 0.004, sz * a * 0.36], [0.12, 0.006, 0.035], np.arctan2(sz, -sx))))
        return out


ZzRoomFan.no_fit = True


@dataclass
class ZzRoomDoorFrame:
    """深灰色金屬門框（照片 #5088、#5616、#4400、#2916）：兩側立框＋上框，比牆面凸出一點、往門洞裡包。
    width：門洞淨寬；原點在門洞中間的牆面上，+z 朝房間裡。"""

    width: float = 0.85
    height: float = 2.08
    face: float = 0.05
    depth: float = 0.14

    def parts(self) -> list[Part]:
        w, h, f, d = self.width, self.height, self.face, self.depth
        zc = 0.015 - d / 2
        out = [("zzroom_doorframe", box([sx * (w / 2 + f / 2), h / 2, zc], [f, h, d])) for sx in (-1, 1)]
        out.append(("zzroom_doorframe", box([0, h + f / 2, zc], [w + 2 * f, f, d])))
        return out


ZzRoomDoorFrame.no_fit = True


@dataclass
class ZzRoomPortholeDoor:
    """關著的圓窗木門（照片 #5088、#1740、#5616、#5100）：木紋門板、離地約 1.4 m 一個圓窗（白色圓框、深色玻璃）、
    右側（離鉸鏈遠的那邊）銀色下壓式門把。原點在門洞中間的牆面上，+z 朝房間裡；門板嵌在門框裡。"""

    width: float = 0.84
    height: float = 2.06
    window_h: float = 1.40
    window_r: float = 0.17

    def parts(self) -> list[Part]:
        w, h, r = self.width, self.height, self.window_r
        zc = -0.035
        out = [("door_wood", box([0, h / 2, zc], [w, h, 0.04]))]
        out.append(("zzroom_porthole", disc_z(0, self.window_h, zc - 0.023, zc + 0.023, r - 0.025)))  # 兩面都看得到的圓窗
        out.append(("zzroom_trim", ring_z(0, self.window_h, zc - 0.028, zc + 0.028, r - 0.03, r)))
        hx = w / 2 - 0.08
        out += [("zzroom_steel", disc_z(hx, 1.03, zc + 0.02, zc + 0.035, 0.028, 16)),
                ("zzroom_steel", box([hx - 0.055, 1.03, zc + 0.06], [0.13, 0.02, 0.02])),
                ("zzroom_steel", cylinder([hx, 1.03, zc + 0.03], [hx, 1.03, zc + 0.065], 0.01, 8))]
        return out


ZzRoomPortholeDoor.no_fit = True


@dataclass
class ZzRoomDome:
    """降板上的半球監視器（照片 #4400、#4500）：白色底座＋深色半球。原點在正下方地面。"""

    ceiling: float = 2.37

    def parts(self) -> list[Part]:
        h = self.ceiling
        s = trimesh.creation.icosphere(subdivisions=2, radius=0.045)
        s.vertices[:, 1] = np.minimum(s.vertices[:, 1], 0.0)
        s.apply_translation([0, h - 0.02, 0])
        return [("zzroom_trim", cylinder([0, h - 0.025, 0], [0, h + 0.005, 0], 0.06, 24)), ("zzroom_dome", s)]


ZzRoomDome.no_fit = True


@dataclass
class ZzRoomSlab:
    """天花板的實心板（白色降板、深色大樑）：本地 XZ 多邊形 poly（可帶洞 holes）在 y0–y1 之間擠出。
    放在房間原點、rot 0，本地 x、z 就是房間的 u、v。降板內緣的圓角就是照片裡的弧形邊。
    （不用清單的 ceiling_zones：這間自動量的降板多邊形自相交，ceiling_pieces 做 difference 會丟 TopologyException。）"""

    poly: tuple = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0))
    holes: tuple = ()
    y0: float = 2.365
    y1: float = 2.99
    mat: str = "zzroom_ceil_soffit"

    def parts(self) -> list[Part]:
        from shapely.geometry import Polygon

        from scan.game.mesh import slab_geom

        g = Polygon(self.poly, [h for h in self.holes]).buffer(0)
        return [(self.mat, m) for m in slab_geom(g, self.y0, self.y1)]


ZzRoomSlab.no_fit = True


def _heart(cx: float, cy: float, s: float):
    """愛心（shapely）：兩個圓＋轉 45° 的方塊，寬約 s。"""
    from shapely import affinity
    from shapely.geometry import Point, box as sbox
    from shapely.ops import unary_union

    r = s * 0.27
    sq = affinity.rotate(sbox(-r, -r, r, r), 45, origin=(0, 0))
    g = unary_union([sq, Point(-r * 0.7, r * 0.7).buffer(r, 16), Point(r * 0.7, r * 0.7).buffer(r, 16)])
    return affinity.translate(g, cx, cy - r * 0.35)


def _bull(cx: float, cy: float, w: float):
    """奔跑的牛（剪影，shapely，寬約 w、頭朝 +x）：身體橢圓、頭、牛角、四條斜腿、尾巴。照片 #5088、#5040 的紅色標誌（造型是示意）。"""
    from shapely import affinity
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union

    k = w / 1.0
    body = affinity.scale(Point(0, 0).buffer(1.0, 32), 0.36 * k, 0.17 * k)
    head = affinity.rotate(affinity.scale(Point(0, 0).buffer(1.0, 24), 0.11 * k, 0.08 * k), -25, origin=(0, 0))
    head = affinity.translate(head, 0.40 * k, 0.04 * k)
    lw = 0.035 * k
    pieces = [body, head,
              LineString([(0.42 * k, 0.10 * k), (0.47 * k, 0.21 * k), (0.42 * k, 0.26 * k)]).buffer(lw * 0.5),  # 牛角
              LineString([(-0.34 * k, 0.05 * k), (-0.50 * k, 0.12 * k)]).buffer(lw * 0.45)]  # 尾巴
    for x0, dx in ((-0.24, -0.12), (-0.12, 0.06), (0.14, 0.14), (0.25, -0.06)):  # 四條腿：前後腳往外跨
        pieces.append(LineString([(x0 * k, -0.08 * k), ((x0 + dx) * k, -0.30 * k)]).buffer(lw * 0.5))
    g = unary_union(pieces)
    return affinity.translate(g, cx, cy + 0.04 * k)


def _flat(g, z0: float, depth: float) -> list[trimesh.Trimesh]:
    """把 XY 平面上的 shapely 圖形往 +z 擠出（背面在 z0）。"""
    out = []
    for p in getattr(g, "geoms", [g]):
        if p.area < 1e-8:
            continue
        m = trimesh.creation.extrude_polygon(p, depth)
        m.apply_translation([0, 0, z0])
        out.append(m)
    return out


@dataclass
class ZzRoomSignDoor:
    """自主學習室門牌門面（正門朝房間那面，取代原本的照片貼圖，回報 #13）：
    灰褐木紋貼皮（幾道淺深橫紋）、上方藍色小牌（白色愛心標誌＋白字「晶格坊」）、深灰立體字「自主學習室」、
    英文小字「Self-learning Room」、中間淡黃綠圓牌（白邊、紅色奔牛標誌）、銀色下壓式門把。
    照片 #4104（最正對）、#5088、#5040、#4400；尺寸以 #4104 門寬 0.72 m 換算（約 400 px/m），高度從門板頂往下量。
    原點在門板朝房間那面的中間地面，+z 朝房間；門板本身（0.04 厚、鉸鏈在 +x 側）由清單 doors 長出。"""

    width: float = 0.72  # 門板寬（room.py：門寬 0.78 − 0.06）
    bottom: float = 0.005
    top: float = 2.045  # 門板頂（room.py：DOOR_H 2.05 − 0.005）
    cx: float = 0.02  # 門牌、圓牌中心往鉸鏈側偏一點（#4104）
    plaque_w: float = 0.185
    plaque_h: float = 0.08
    plaque_y: float = 1.955
    plaque_text: str = "晶格坊"
    zh_text: str = "自主學習室"
    zh_size: float = 0.064
    zh_w: float = 0.36
    zh_y: float = 1.86
    en_text: str = "Self-learning Room"
    en_size: float = 0.03
    en_w: float = 0.33
    en_y: float = 1.79
    disc_r: float = 0.19
    disc_y: float = 1.485
    handle_x: float = -0.27  # 門把在離鉸鏈遠的那側（room.py 的黑色門把棒同一處）
    handle_y: float = 1.0

    def parts(self) -> list[Part]:
        from scan.game.props.stage_doors import text_mesh

        w, cx = self.width, self.cx
        out: list[Part] = []
        v = 0.003  # 貼皮厚
        out.append(("zzSign_wood", box([0, (self.bottom + self.top) / 2, v / 2], [w, self.top - self.bottom, v])))
        # 木紋：幾道細橫紋（固定的高度與明暗，不用亂數）
        for y, h, dark in ((0.12, 0.012, 1), (0.31, 0.02, 0), (0.47, 0.008, 1), (0.66, 0.016, 1), (0.83, 0.01, 0),
                                          (1.12, 0.014, 1), (1.27, 0.009, 0), (1.70, 0.012, 1), (2.00, 0.01, 0)):
            out.append(("zzSign_grain_dark" if dark else "zzSign_grain_light", box([0, y, v + 0.0003], [w - 0.01, h, 0.0006])))
        z = v + 0.0006
        # 藍色小牌：白色愛心標誌＋白字
        pw, ph, py = self.plaque_w, self.plaque_h, self.plaque_y
        out.append(("zzSign_navy", box([cx, py, z + 0.002], [pw, ph, 0.004])))
        lx = cx - pw * 0.30
        out += [("zzSign_white", m) for m in _flat(_heart(lx, py, ph * 0.42), z + 0.004, 0.0008)]
        m = text_mesh(self.plaque_text, ph * 0.36, cx + pw * 0.12, py, z + 0.004, depth=0.0008, width=pw * 0.5)
        if m is not None:
            out.append(("zzSign_white", m))
        # 立體字
        for txt, size, width, y, spread in ((self.zh_text, self.zh_size, self.zh_w, self.zh_y, True),
                                            (self.en_text, self.en_size, self.en_w, self.en_y, False)):
            m = text_mesh(txt, size, cx, y, z, depth=0.002, width=width, spread=spread)
            if m is not None:
                out.append(("zzSign_text", m))
        # 圓牌：白邊＋淡黃綠底＋紅牛
        r, dy = self.disc_r, self.disc_y
        out.append(("zzSign_rim", disc_z(cx, dy, z, z + 0.002, r, 48)))
        out.append(("zzSign_disc", disc_z(cx, dy, z + 0.002, z + 0.003, r - 0.008, 48)))
        out += [("zzSign_red", m2) for m2 in _flat(_bull(cx, dy + 0.01, 0.14), z + 0.003, 0.0008)]
        # 銀色下壓門把：圓座＋短頸＋往門中間伸的把手
        hx, hy = self.handle_x, self.handle_y
        out.append(("zzroom_steel", disc_z(hx, hy, z, z + 0.012, 0.03, 20)))
        out.append(("zzroom_steel", cylinder([hx, hy, z + 0.01], [hx, hy, z + 0.06], 0.011, 10)))
        out.append(("zzroom_steel", box([hx + 0.06, hy, z + 0.06], [0.13, 0.018, 0.018])))
        return out


ZzRoomSignDoor.no_fit = True
