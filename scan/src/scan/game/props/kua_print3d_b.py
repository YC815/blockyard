"""跨域下牆檯面（v 2.95–3.55）上那一排 3D 列印機與周邊：
左邊兩座黑色角鋼層架（架在檯面上）裡四台大型封閉式列印機（灰框、茶色玻璃門）、層架右邊的線材乾燥盒、
兩台淺灰機身＋頂上 AMS 料盒的列印機、白色零件抽屜櫃、黑色禮盒＋兩個塑膠籃。
原點在物件正下方地面、正面朝 +z、單位公尺；底部抬到檯面高 y0（0.9 m）。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def _tilted(center, size, tilt: float) -> trimesh.Trimesh:
    """繞本地 x 軸往後仰 tilt 弧度的方塊（螢幕面板）。"""
    m = trimesh.creation.box(extents=size)
    T = trimesh.transformations.rotation_matrix(-tilt, [1, 0, 0])
    T[:3, 3] = center
    return m.apply_transform(T)


def _xcyl(cx, cy, cz, r, length, sections=20) -> trimesh.Trimesh:
    """軸沿本地 x 的圓柱。"""
    return cylinder([cx - length / 2, cy, cz], [cx + length / 2, cy, cz], r, sections)


@dataclass
class KuaPrintBEnclosed:
    """大型封閉式 3D 列印機（Creality 款）：灰銀色鋁框、四面深色板、茶色玻璃前門（右側銀色門把）、玻璃頂蓋、
    右下角往後仰的觸控螢幕、門左下黃色貼紙、右上白色小標籤；裡面看得到列印平台、噴頭與龍門橫桿
    （照片 #6184、#6178 正面、#6216、#6222 斜看、#2440 遠看整排；照片 #6178、#6184 正面量寬 0.42–0.44、scanbox 頂緣離地 1.40 → 高 0.50）。"""

    width: float = 0.42
    depth: float = 0.45
    height: float = 0.50
    y0: float = 0.9  # 檯面高
    duct: bool = False  # 頂上那支白色排氣管（照片 #6184、#6196：只有右邊第二台有）

    def parts(self) -> list[Part]:
        w, d, H, b = self.width, self.depth, self.height, self.y0
        f = 0.032  # 鋁框粗
        foot = 0.015
        b0 = b + foot  # 機身底
        top = b0 + H - foot
        hb = 0.05  # 門下方的底框高
        out: list[Part] = []
        for sx in (-1, 1):  # 黑色腳墊
            for sz in (-1, 1):
                out.append(("black_metal", cylinder([sx * (w / 2 - 0.05), b, sz * (d / 2 - 0.06)], [sx * (w / 2 - 0.05), b0, sz * (d / 2 - 0.06)], 0.022)))
        # 底框、頂框（一圈）、四支直柱
        out.append(("kuaPrintB_frame", box([0, b0 + hb / 2, 0], [w, hb, d])))
        for z in (-1, 1):
            out.append(("kuaPrintB_frame", box([0, top - f / 2, z * (d / 2 - f / 2)], [w, f, f])))
        for x in (-1, 1):
            out.append(("kuaPrintB_frame", box([x * (w / 2 - f / 2), top - f / 2, 0], [f, f, d])))
            for z in (-1, 1):
                out.append(("kuaPrintB_frame", box([x * (w / 2 - f / 2), (b0 + top) / 2, z * (d / 2 - f / 2)], [f, top - b0, f])))
        # 前上方加寬的橫框（印 CREALITY 字樣那條）
        out.append(("kuaPrintB_frame", box([0, top - 0.025, d / 2 - 0.012], [w - 2 * f, 0.05, 0.024])))
        # 左右、後面的深色板，頂上玻璃蓋
        inner_h = top - f - (b0 + hb)
        cy = b0 + hb + inner_h / 2
        for x in (-1, 1):
            out.append(("kuaPrintB_body", box([x * (w / 2 - 0.006), cy, 0], [0.008, inner_h, d - 2 * f])))
        out.append(("kuaPrintB_body", box([0, cy, -d / 2 + 0.006], [w - 2 * f, inner_h, 0.008])))
        out.append(("glass", box([0, top - 0.006, 0], [w - 2 * f, 0.008, d - 2 * f])))
        out.append(("kuaPrintB_tint", box([0, top - 0.012, 0], [w - 2 * f, 0.003, d - 2 * f])))  # 煙色
        # 前門：茶色玻璃（門框內），右側銀色直把手
        door_h = top - 0.05 - (b0 + hb)
        door_y = b0 + hb + door_h / 2
        out.append(("glass", box([0, door_y, d / 2 - 0.008], [w - 2 * f + 0.004, door_h, 0.006])))
        out.append(("kuaPrintB_tint", box([0, door_y, d / 2 - 0.013], [w - 2 * f, door_h, 0.003])))  # 茶色膜
        out.append(("kuaPrintB_bezel", box([w / 2 - f - 0.025, door_y + 0.02, d / 2 + 0.006], [0.016, 0.06, 0.018])))
        # 貼紙：門左下黃色、右上白色標籤
        out.append(("kuaPrintB_sticker", box([-w / 2 + f + 0.06, b0 + hb + 0.03, d / 2 - 0.003], [0.05, 0.025, 0.004])))
        out.append(("kuaPrintB_label", box([w / 2 - f - 0.04, top - 0.08, d / 2 - 0.003], [0.04, 0.02, 0.004])))
        # 右下角往後仰的觸控螢幕（銀色外框＋深色螢幕）
        sc = [w / 2 - 0.11, b0 + 0.045, d / 2 + 0.035]
        out.append(("kuaPrintB_bezel", _tilted(sc, [0.12, 0.08, 0.014], 0.45)))
        out.append(("kuaPrintB_screen", _tilted([sc[0], sc[1] + 0.003, sc[2] + 0.007], [0.10, 0.06, 0.004], 0.45)))
        out.append(("kuaPrintB_frame", box([sc[0], b0 + 0.012, d / 2 + 0.02], [0.08, 0.024, 0.04])))  # 螢幕底座
        # 機內：列印平台（含底下的支架）、龍門橫桿、噴頭
        pz = 0.0
        out.append(("kuaPrintB_plate", box([0, b0 + hb + 0.13, pz], [w - 0.12, 0.012, d - 0.14])))
        out.append(("kuaPrintB_body", box([0, b0 + hb + 0.115, pz], [w - 0.16, 0.02, d - 0.18])))
        for x in (-1, 1):  # 平台後方兩支 Z 軸導桿
            out.append(("kuaPrintB_bezel", cylinder([x * 0.12, b0 + hb, -d / 2 + 0.05], [x * 0.12, top - f, -d / 2 + 0.05], 0.006, 8)))
        gy = top - f - 0.06
        for x in (-1, 1):  # 兩側 Y 向導軌
            out.append(("kuaPrintB_body", box([x * (w / 2 - f - 0.015), gy, 0], [0.02, 0.025, d - 2 * f])))
        out.append(("kuaPrintB_bezel", _xcyl(0, gy, 0.02, 0.007, w - 2 * f - 0.03, 8)))
        out.append(("kuaPrintB_head", box([0.05, gy - 0.01, 0.02], [0.07, 0.08, 0.07])))
        if self.duct:  # 頂上白色排氣管：Y 形底座、直管、往 +x 的橫管
            dx, dz = -0.04, 0.0
            out.append(("kuaPrintB_white", box([dx, top + 0.01, dz], [0.12, 0.02, 0.10])))
            for s in (-1, 1):
                out.append(("kuaPrintB_white", cylinder([dx + s * 0.05, top + 0.01, dz], [dx, top + 0.07, dz], 0.012, 8)))
            out.append(("kuaPrintB_white", cylinder([dx, top + 0.02, dz], [dx, top + 0.19, dz], 0.03, 14)))
            out.append(("kuaPrintB_white", cylinder([dx - 0.02, top + 0.17, dz], [dx + 0.11, top + 0.17, dz], 0.028, 14)))
            out.append(("kuaPrintB_white", cylinder([dx + 0.11, top + 0.17, dz], [dx + 0.15, top + 0.17, dz], 0.036, 14)))
        return out


@dataclass
class KuaPrintBGrey:
    """淺灰機身的封閉式列印機（Bambu 款）＋頂上 AMS 四色料盒：前門黑框茶色玻璃、右側門把、左上角翹起的小螢幕、右上黃色貼紙；
    AMS 是黑色前面板（四個進料口）＋後面深灰半透明圓頂蓋（照片 #6216 放大、#6228、#228、#2440；
    scanbox 量兩台合寬 0.80、頂緣離地 1.36 → 機身高 0.46，AMS 頂約 1.62）。"""

    width: float = 0.39
    depth: float = 0.39
    height: float = 0.46
    y0: float = 0.9
    ams: bool = True

    def parts(self) -> list[Part]:
        w, d, H, b = self.width, self.depth, self.height, self.y0
        top = b + H
        out: list[Part] = []
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append(("black_metal", box([sx * (w / 2 - 0.04), b + 0.005, sz * (d / 2 - 0.04)], [0.04, 0.01, 0.04])))
        b1 = b + 0.01
        hh = top - b1
        # 外殼：兩側、背板、頂板、底板（淺灰）
        for x in (-1, 1):
            out.append(("kuaPrintB_grey", box([x * (w / 2 - 0.01), b1 + hh / 2, 0], [0.02, hh, d])))
        out.append(("kuaPrintB_grey", box([0, b1 + hh / 2, -d / 2 + 0.01], [w - 0.04, hh, 0.02])))
        out.append(("kuaPrintB_grey", box([0, top - 0.01, 0], [w - 0.04, 0.02, d - 0.02])))
        out.append(("kuaPrintB_grey", box([0, b1 + 0.015, 0], [w - 0.04, 0.03, d - 0.02])))
        # 前面：上方寬灰框、下方窄灰框
        band = 0.075
        out.append(("kuaPrintB_grey", box([0, top - band / 2, d / 2 - 0.012], [w - 0.04, band, 0.024])))
        out.append(("kuaPrintB_grey", box([0, b1 + 0.02, d / 2 - 0.012], [w - 0.04, 0.04, 0.024])))
        # 前門：黑框＋茶色玻璃，右側銀色門把
        dh = top - band - (b1 + 0.04)
        dy = b1 + 0.04 + dh / 2
        dw = w - 0.06
        fr = 0.02
        for x in (-1, 1):
            out.append(("kuaPrintB_door", box([x * (dw / 2 - fr / 2), dy, d / 2 - 0.004], [fr, dh, 0.012])))
        for y in (-1, 1):
            out.append(("kuaPrintB_door", box([0, dy + y * (dh / 2 - fr / 2), d / 2 - 0.004], [dw, fr, 0.012])))
        out.append(("glass", box([0, dy, d / 2 - 0.006], [dw - 2 * fr, dh - 2 * fr, 0.005])))
        out.append(("kuaPrintB_tint", box([0, dy, d / 2 - 0.011], [dw - 2 * fr, dh - 2 * fr, 0.003])))
        out.append(("kuaPrintB_bezel", cylinder([dw / 2 - 0.035, dy, d / 2 + 0.002], [dw / 2 - 0.035, dy, d / 2 + 0.018], 0.01, 10)))
        # 裡面：深色內壁、列印平台、噴頭
        out.append(("kuaPrintB_body", box([0, dy, -d / 2 + 0.025], [w - 0.05, dh, 0.01])))
        out.append(("kuaPrintB_plate", box([0, b1 + 0.16, -0.01], [w - 0.09, 0.01, d - 0.1])))
        out.append(("kuaPrintB_body", box([0, top - 0.09, 0.0], [w - 0.06, 0.02, 0.02])))
        out.append(("kuaPrintB_head", box([-0.04, top - 0.11, 0.0], [0.06, 0.06, 0.06])))
        # 左上角翹起的小螢幕、右上黃色貼紙
        sc = [-w / 2 + 0.07, top + 0.02, d / 2 - 0.01]
        out.append(("kuaPrintB_grey", _tilted(sc, [0.09, 0.06, 0.012], 1.0)))
        out.append(("kuaPrintB_screen", _tilted([sc[0], sc[1] + 0.005, sc[2] + 0.003], [0.075, 0.045, 0.004], 1.0)))
        out.append(("kuaPrintB_sticker", box([w / 2 - 0.07, top - 0.04, d / 2 + 0.001], [0.03, 0.03, 0.004])))
        if self.ams:
            aw, ad = 0.36, 0.285
            az = d / 2 - 0.02 - ad / 2
            # 黑色前面板（下半）＋四個灰色進料口
            out.append(("kuaPrintB_ams", box([0, top + 0.055, d / 2 - 0.02 - 0.03], [aw, 0.11, 0.06])))
            for i in range(4):
                x = -aw / 2 + aw / 8 * (2 * i + 1)
                out.append(("kuaPrintB_feeder", box([x, top + 0.06, d / 2 - 0.02 + 0.005], [0.055, 0.07, 0.012])))
            # 深灰半透明圓頂蓋：方塊＋沿 x 的圓柱（下半藏在方塊裡）
            lz = az - 0.03
            out.append(("kuaPrintB_ams", box([0, top + 0.05, lz], [aw, 0.10, ad - 0.06])))
            out.append(("kuaPrintB_amsLid", box([0, top + 0.115, lz], [aw - 0.01, 0.03, ad - 0.06])))
            out.append(("kuaPrintB_amsLid", _xcyl(0, top + 0.13, lz, (ad - 0.06) / 2, aw - 0.01, 24)))
            out.append(("kuaPrintB_feeder", box([0, top + 0.13 + (ad - 0.06) / 2 - 0.012, lz], [aw - 0.04, 0.01, 0.012])))  # 蓋頂反光條
        return out


@dataclass
class KuaPrintBDryer:
    """線材乾燥盒：黑色底座（前面青色小螢幕）＋透明外罩，裡面一捲橘色線材，捲軸沿 x
    （照片 #6216 放大、#6228；scanbox 量 0.19×0.23、離地 0.92–1.20）。"""

    width: float = 0.19
    depth: float = 0.25
    height: float = 0.28
    y0: float = 0.9

    def parts(self) -> list[Part]:
        w, d, H, b = self.width, self.depth, self.height, self.y0
        hb = 0.05
        r = min(d, H - hb) / 2 - 0.015
        cy = b + hb + r + 0.01
        out: list[Part] = [
            ("kuaPrintB_dryerBase", box([0, b + hb / 2, 0], [w, hb, d])),
            ("kuaPrintB_teal", box([0, b + hb / 2, d / 2 + 0.002], [0.06, 0.025, 0.004])),
            ("glass", box([0, b + hb + (H - hb) / 2, 0], [w - 0.01, H - hb, d - 0.01])),
            ("kuaPrintB_spool", _xcyl(0, cy, 0, r, 0.07, 24)),
            ("kuaPrintB_dryerBase", _xcyl(0, cy, 0, r + 0.004, 0.006, 24).apply_translation([-0.035, 0, 0])),
            ("kuaPrintB_dryerBase", _xcyl(0, cy, 0, r + 0.004, 0.006, 24).apply_translation([0.035, 0, 0])),
            ("kuaPrintB_dryerBase", box([0, b + H - 0.01, 0], [w, 0.02, d])),
        ]
        return out


@dataclass
class KuaPrintBRack:
    """架在檯面上的黑色角鋼層架：四支打孔角鋼柱、頂上一層（深灰前後橫樑＋淺木色板，板下中間一支橫撐），
    大型列印機就塞在柱子之間（照片 #6170、#6178、#6184、#6196；scanbox 量前柱 u −3.62／−2.64／−1.60、
    頂到離地 1.80、層板頂 1.77、前後 v 3.08–3.62）。stuff：頂上擺的紙箱、白色捲筒、咖啡色線材捲（照片 #6170）。"""

    width: float = 1.0
    depth: float = 0.52
    height: float = 0.9  # 柱子高出檯面多少
    y0: float = 0.9
    stuff: bool = False

    def parts(self) -> list[Part]:
        w, d, H, b = self.width, self.depth, self.height, self.y0
        a, t = 0.04, 0.006  # 角鋼邊寬、厚
        out: list[Part] = []
        for sx in (-1, 1):
            for sz in (-1, 1):
                x, z = sx * (w / 2 - a / 2), sz * (d / 2 - a / 2)
                # L 形：一片朝前後、一片朝左右
                out.append(("kuaPrintB_rack", box([x, b + H / 2, sz * (d / 2 - t / 2)], [a, H, t])))
                out.append(("kuaPrintB_rack", box([sx * (w / 2 - t / 2), b + H / 2, z], [t, H, a])))
                for k in range(9):  # 柱上的打孔（深色小方塊）
                    out.append(("black_metal", box([x, b + 0.06 + k * 0.095, sz * (d / 2 + 0.0005)], [0.014, 0.03, 0.002])))
        top = b + H - 0.03  # 層板頂
        bh = 0.05
        for sz in (-1, 1):  # 前後橫樑
            out.append(("kuaPrintB_rack", box([0, top - bh / 2 + 0.005, sz * (d / 2 - 0.012)], [w, bh, 0.024])))
        for sx in (-1, 1):  # 左右橫樑
            out.append(("kuaPrintB_rack", box([sx * (w / 2 - 0.012), top - bh / 2 + 0.005, 0], [0.024, bh, d])))
        out.append(("kuaPrintB_rack", box([0, top - 0.035, 0], [0.03, 0.025, d - 0.04])))  # 板下橫撐
        out.append(("kuaPrintB_board", box([0, top - 0.008, 0], [w - 0.03, 0.016, d - 0.03])))
        if self.stuff:
            out.append(("kuaPrintB_cardboard", box([-0.05, top + 0.06, 0.0], [0.34, 0.12, 0.30], 0.1)))
            out.append(("kuaPrintB_white", cylinder([0.22, top, 0.05], [0.22, top + 0.24, 0.05], 0.06, 16)))
            out.append(("kuaPrintB_spoolBrown", cylinder([0.34, top + 0.1, 0.08], [0.34, top + 0.1, 0.0], 0.1, 24)))
            out.append(("kuaPrintB_spoolBrown", cylinder([0.34, top + 0.1, 0.0], [0.34, top + 0.1, -0.02], 0.1, 24)))
        return out


@dataclass
class KuaPrintBOrganizer:
    """白色零件抽屜櫃：兩層疊起來，上層 5×2 小抽屜、下層 4×2 大抽屜（透明抽屜面看得到裡面的零件），頂上一條白色延長線
    （照片 #720、#228；scanbox 量 u −0.38～−0.02、靠牆深 0.18、頂約離地 1.25）。"""

    width: float = 0.36
    depth: float = 0.18
    height: float = 0.33
    y0: float = 0.9

    def parts(self) -> list[Part]:
        w, d, H, b = self.width, self.depth, self.height, self.y0
        t = 0.008
        out: list[Part] = [("kuaPrintB_white", box([0, b + H / 2, -d / 2 + t / 2], [w, H, t]))]
        for x in (-1, 1):
            out.append(("kuaPrintB_white", box([x * (w / 2 - t / 2), b + H / 2, 0], [t, H, d])))
        for y in (0.0, H * 0.48, H * 0.52, H):
            out.append(("kuaPrintB_white", box([0, b + y + (t / 2 if y == 0 else -t / 2), 0], [w, t, d])))
        for (y0, y1, nx) in ((0.0, H * 0.48, 4), (H * 0.52, H, 5)):
            for row in range(2):
                hy0 = y0 + (y1 - y0) * row / 2
                hy1 = y0 + (y1 - y0) * (row + 1) / 2
                for i in range(nx):
                    x = -w / 2 + t + (w - 2 * t) / nx * (i + 0.5)
                    cw, ch = (w - 2 * t) / nx - 0.008, hy1 - hy0 - 0.01
                    cy = b + (hy0 + hy1) / 2
                    out.append(("kuaPrintB_white", box([x, b + hy1 - 0.003, 0.01], [(w - 2 * t) / nx, 0.004, d - 0.01])))
                    out.append(("glass", box([x, cy, d / 2 - 0.005], [cw, ch, 0.004])))
                    out.append(("kuaPrintB_contents", box([x, b + hy0 + ch * 0.3, 0.0], [cw * 0.7, ch * 0.5, d * 0.6])))
        out.append(("kuaPrintB_white", box([0.02, b + H + 0.02, 0.0], [0.28, 0.04, 0.06])))  # 延長線
        out.append(("black_metal", box([0.12, b + H + 0.055, 0.0], [0.06, 0.04, 0.05])))  # 變壓器
        return out


@dataclass
class KuaPrintBGiftBox:
    """立著放的黑色禮盒（金色花紋）＋旁邊疊起來的青色、粉紅色塑膠籃（照片 #720、#228）。籃子在 −x 側。"""

    width: float = 0.10
    depth: float = 0.24
    height: float = 0.27
    y0: float = 0.9

    def parts(self) -> list[Part]:
        w, d, H, b = self.width, self.depth, self.height, self.y0
        out: list[Part] = [("kuaPrintB_giftbox", box([0, b + H / 2, 0], [w, H, d]))]
        for y in (0.06, 0.2):
            out.append(("gold", box([0, b + y, d / 2 + 0.001], [w * 0.6, 0.006, 0.002])))
        out.append(("gold", box([0, b + 0.13, d / 2 + 0.001], [0.006, 0.07, 0.002])))
        bx = -(w / 2 + 0.06)
        for i, mat in enumerate(("kuaPrintB_basketPink", "kuaPrintB_basketTeal")):
            y = b + 0.06 + i * 0.12
            out.append((mat, box([bx, y - 0.055, 0], [0.10, 0.01, 0.20])))
            for s in (-1, 1):
                out.append((mat, box([bx + s * 0.047, y, 0], [0.006, 0.11, 0.20])))
                out.append((mat, box([bx, y, s * 0.097], [0.10, 0.11, 0.006])))
        return out
