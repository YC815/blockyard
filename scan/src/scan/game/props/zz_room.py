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
