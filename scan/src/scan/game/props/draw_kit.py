"""網頁畫佈局（drawing.json）用的通用物件：辦公桌、洗手台、矮櫃、書櫃、冰箱、影印機、盆栽。
原點在物件正下方地面、正面朝 +z、單位公尺。材質名 dk_ 開頭，顏色在 DK_COLORS（drawing.to_spec 寫進清單的 colors）。
KIND_DEFAULTS：畫佈局的 kind → 預設 (寬 x, 深 z, 高 y)；前端要寫死同一份。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]

KIND_DEFAULTS = {
    "table": (1.20, 0.70, 0.74), "desk": (1.40, 0.70, 0.74), "round_table": (1.20, 1.20, 0.74), "chair": (0.47, 0.50, 0.88),
    "sofa": (1.80, 0.85, 0.85), "sink": (1.20, 0.55, 0.90), "cabinet": (0.90, 0.45, 0.85), "bookshelf": (0.90, 0.35, 1.80),
    "fridge": (0.60, 0.65, 1.70), "printer": (0.70, 0.60, 1.00), "glass_wall": (2.00, 0.05, 2.40), "whiteboard": (1.70, 0.03, 1.07),
    "plant": (0.40, 0.40, 1.00),
}
DK_COLORS = {
    "dk_wood": (0.64, 0.48, 0.32), "dk_white": (0.92, 0.92, 0.9), "dk_cabinet": (0.82, 0.78, 0.7), "dk_counter": (0.78, 0.78, 0.76),
    "dk_steel": (0.72, 0.74, 0.76), "dk_dark": (0.08, 0.08, 0.09), "dk_green": (0.2, 0.45, 0.22), "dk_pot": (0.55, 0.36, 0.26),
    "dk_soil": (0.2, 0.14, 0.1), "dk_book1": (0.7, 0.2, 0.2), "dk_book2": (0.2, 0.35, 0.6), "dk_book3": (0.85, 0.75, 0.3),
    "dk_chair": (0.1, 0.11, 0.13), "dk_chair_seat": (0.22, 0.25, 0.3), "dk_win": (0.3, 0.31, 0.33), "dk_wall": (0.9, 0.9, 0.88),
    "dk_gray": (0.55, 0.57, 0.6), "dk_screen": (0.16, 0.3, 0.46), "dk_paper": (0.95, 0.95, 0.92),
    # 現成類別用到的材質（畫佈局的場景沒有掃描可取色）
    "fabric_green": (0.6, 0.65, 0.63), "fabric_light": (0.62, 0.64, 0.68), "bench_wood": (0.45, 0.34, 0.25), "board_white": (0.92, 0.93, 0.93),
}


@dataclass
class DrawDesk:
    """辦公桌：木紋桌面、兩側板、後擋板，右側一組三層抽屜（人坐在 +z 側）。"""

    width: float = 1.40
    depth: float = 0.70
    height: float = 0.74
    top_t: float = 0.03

    def parts(self) -> list[Part]:
        w, d, h, t = self.width, self.depth, self.height, self.top_t
        out: list[Part] = [("dk_wood", box([0, h - t / 2, 0], [w, t, d]))]
        out.append(("dk_gray", box([-w / 2 + 0.02, (h - t) / 2, 0], [0.03, h - t, d - 0.04])))
        out.append(("dk_gray", box([0, (h - t) / 2 + 0.1, -d / 2 + 0.03], [w - 0.06, h - t - 0.2, 0.02])))
        pw = min(0.42, w * 0.35)
        out.append(("dk_gray", box([w / 2 - pw / 2 - 0.01, (h - t) / 2, 0], [pw, h - t, d - 0.04])))
        dh = (h - t - 0.06) / 3
        for k in range(3):
            y = 0.03 + dh * (k + 0.5)
            out.append(("dk_wood", box([w / 2 - pw / 2 - 0.01, y, d / 2 - 0.015], [pw - 0.03, dh - 0.015, 0.02])))
            out.append(("dk_dark", box([w / 2 - pw / 2 - 0.01, y + dh * 0.25, d / 2 + 0.005], [0.12, 0.015, 0.015])))
        return out


@dataclass
class DrawSink:
    """洗手台：櫃身、檯面（中間挖洞）、不鏽鋼水盆、水龍頭、後擋水板。靠牆側在 -z。"""

    width: float = 1.20
    depth: float = 0.55
    height: float = 0.90

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        top_t, bw, bd = 0.04, min(0.5, w * 0.5), min(0.36, d * 0.65)
        out: list[Part] = [("dk_cabinet", box([0, (h - top_t) / 2, 0], [w - 0.02, h - top_t, d - 0.03]))]
        sw, sd = (w - bw) / 2, (d - bd) / 2
        yt = h - top_t / 2
        out += [("dk_counter", box([-(bw + sw) / 2, yt, 0], [sw, top_t, d])), ("dk_counter", box([(bw + sw) / 2, yt, 0], [sw, top_t, d])),
                ("dk_counter", box([0, yt, -(bd + sd) / 2], [bw, top_t, sd])), ("dk_counter", box([0, yt, (bd + sd) / 2], [bw, top_t, sd]))]
        out.append(("dk_steel", box([0, h - top_t - 0.09, 0], [bw, 0.02, bd])))  # 盆底
        for sx in (-1, 1):
            out.append(("dk_steel", box([sx * bw / 2, h - top_t / 2 - 0.045, 0], [0.012, 0.09 + top_t / 2, bd])))
        for sz in (-1, 1):
            out.append(("dk_steel", box([0, h - top_t / 2 - 0.045, sz * bd / 2], [bw, 0.09 + top_t / 2, 0.012])))
        zb = -d / 2 + 0.06
        out.append(("dk_steel", cylinder([0, h, zb], [0, h + 0.2, zb], 0.015)))  # 水龍頭：立管＋往前的出水口
        out.append(("dk_steel", cylinder([0, h + 0.2, zb], [0, h + 0.2, zb + 0.14], 0.012)))
        out.append(("dk_counter", box([0, h + 0.05, -d / 2 + 0.01], [w, 0.1, 0.02])))
        door_w = (w - 0.06) / 2
        for sx in (-1, 1):  # 櫃門
            out.append(("dk_wood", box([sx * door_w / 2 - 0.0, (h - top_t) / 2, d / 2 - 0.005], [door_w - 0.01, h - top_t - 0.1, 0.015])))
            out.append(("dk_dark", box([sx * 0.04, h - top_t - 0.1, d / 2 + 0.01], [0.015, 0.1, 0.015])))
        return out


@dataclass
class DrawCabinet:
    """矮櫃：櫃身、檯面、兩扇對開門、把手、底部踢腳。"""

    width: float = 0.90
    depth: float = 0.45
    height: float = 0.85

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        out: list[Part] = [("dk_cabinet", box([0, (h + 0.06) / 2, 0], [w, h - 0.06, d])), ("dk_dark", box([0, 0.03, -0.02], [w - 0.04, 0.06, d - 0.06])),
                           ("dk_wood", box([0, h - 0.015, 0.005], [w + 0.02, 0.03, d + 0.02]))]
        n = max(1, int(round(w / 0.45)))
        dw = w / n
        for k in range(n):
            x = -w / 2 + dw * (k + 0.5)
            out.append(("dk_white", box([x, (h + 0.06) / 2 - 0.015, d / 2 + 0.008], [dw - 0.015, h - 0.12, 0.016])))
            out.append(("dk_steel", box([x + (dw / 2 - 0.05) * (-1 if k % 2 else 1), h * 0.6, d / 2 + 0.025], [0.012, 0.12, 0.015])))
        return out


@dataclass
class DrawBookshelf:
    """書櫃：兩側板、頂板、背板、每 ~0.35 m 一層隔板，隔板上擺幾排書。靠牆側在 -z。"""

    width: float = 0.90
    depth: float = 0.35
    height: float = 1.80

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        t = 0.025
        out: list[Part] = [("dk_wood", box([sx * (w / 2 - t / 2), h / 2, 0], [t, h, d])) for sx in (-1, 1)]
        out += [("dk_wood", box([0, h - t / 2, 0], [w, t, d])), ("dk_wood", box([0, 0.04, 0.0], [w - 2 * t, 0.08, d - 0.02])), ("dk_gray", box([0, h / 2, -d / 2 + 0.006], [w - 2 * t, h, 0.012]))]
        n = max(2, int(round(h / 0.36)))
        ys = np.linspace(0.08, h - t, n + 1)[:-1]
        mats = ["dk_book1", "dk_book2", "dk_book3", "dk_white"]
        for i, y in enumerate(ys):
            if i > 0:
                out.append(("dk_wood", box([0, y, 0], [w - 2 * t, 0.02, d - 0.02])))
            gap = (ys[i + 1] if i + 1 < len(ys) else h - t) - y - 0.03
            x = -w / 2 + t + 0.02
            k = 0
            while x < w / 2 - t - 0.06 and k < 40:
                bw = 0.025 + 0.01 * ((k * 7 + i * 3) % 4)
                bh = gap * (0.62 + 0.07 * ((k * 5 + i) % 5))
                if (k + i) % 9 != 8:  # 偶爾留一個空位
                    out.append((mats[(k + i) % 4], box([x + bw / 2, y + 0.01 + bh / 2, 0.0], [bw, bh, d * 0.7])))
                x += bw + 0.003
                k += 1
        return out


@dataclass
class DrawFridge:
    """冰箱：白色機身、上下兩扇門（上冷凍較矮）、不鏽鋼直立把手、底部踢腳。"""

    width: float = 0.60
    depth: float = 0.65
    height: float = 1.70

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        split = h * 0.32  # 冷凍庫上緣；這個冰箱冷凍在下
        out: list[Part] = [("dk_dark", box([0, 0.03, -0.01], [w - 0.04, 0.06, d - 0.06])), ("dk_white", box([0, (h + 0.06) / 2, 0], [w, h - 0.06, d - 0.02]))]
        out.append(("dk_white", box([0, 0.06 + (split - 0.06) / 2, d / 2 - 0.005], [w - 0.01, split - 0.065, 0.02])))
        out.append(("dk_white", box([0, split + 0.02 + (h - split - 0.02) / 2, d / 2 - 0.005], [w - 0.01, h - split - 0.03, 0.02])))
        out.append(("dk_dark", box([0, split + 0.01, d / 2], [w, 0.012, 0.02])))  # 兩扇門之間的縫
        hx = w / 2 - 0.06
        out.append(("dk_steel", box([hx, split * 0.55, d / 2 + 0.03], [0.02, 0.25, 0.02])))
        out.append(("dk_steel", box([hx, split + (h - split) * 0.4, d / 2 + 0.03], [0.02, 0.5, 0.02])))
        return out


@dataclass
class DrawPrinter:
    """影印機：下方櫃座（紙匣）、上方機身、掀蓋式掃描蓋、斜面操作面板、出紙盤。"""

    width: float = 0.70
    depth: float = 0.60
    height: float = 1.00

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        base_h = h * 0.45
        out: list[Part] = [("dk_gray", box([0, base_h / 2, 0], [w - 0.06, base_h, d - 0.06])), ("dk_white", box([0, base_h + (h - 0.06 - base_h) / 2, 0], [w, h - 0.06 - base_h, d]))]
        for k in range(2):  # 紙匣面板
            out.append(("dk_white", box([0, base_h * (0.28 + 0.4 * k), d / 2 - 0.02], [w - 0.12, base_h * 0.34, 0.012])))
            out.append(("dk_dark", box([0, base_h * (0.28 + 0.4 * k) + 0.05, d / 2 - 0.012], [0.12, 0.015, 0.012])))
        out.append(("dk_dark", box([0, h - 0.03, 0.0], [w - 0.04, 0.06, d - 0.04])))  # 掃描蓋（玻璃面）
        out.append(("dk_white", box([0, h - 0.015, 0.0], [w - 0.02, 0.03, d - 0.02])))
        panel = box([w / 2 - 0.2, h - 0.07, d / 2 - 0.1], [0.28, 0.02, 0.16])
        panel.apply_transform(trimesh.transformations.rotation_matrix(-0.4, [1, 0, 0], point=[w / 2 - 0.2, h - 0.07, d / 2 - 0.1]))
        out.append(("dk_dark", panel))
        out.append(("dk_gray", box([-w / 2 - 0.1, h * 0.62, 0.0], [0.2, 0.015, d * 0.6])))  # 出紙盤
        return out


@dataclass
class DrawPlant:
    """盆栽：圓錐花盆、土、莖，上面一叢葉球。height 是整株的高。"""

    width: float = 0.40
    depth: float = 0.40
    height: float = 1.00

    def parts(self) -> list[Part]:
        r, h = min(self.width, self.depth) / 2, self.height
        pot_h = min(0.3, h * 0.3)
        out: list[Part] = [("dk_pot", trimesh.creation.cone(radius=r * 0.7, height=pot_h, sections=16).apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0])).apply_translation([0, pot_h, 0])),
                           ("dk_pot", cylinder([0, pot_h - 0.015, 0], [0, pot_h, 0], r * 0.8, 16)), ("dk_soil", cylinder([0, pot_h, 0], [0, pot_h + 0.005, 0], r * 0.74, 16))]
        out.append(("dk_soil", cylinder([0, pot_h, 0], [0, h * 0.62, 0], 0.012, 6)))
        rng = np.random.default_rng(3)
        for k in range(7):
            a = 2 * np.pi * k / 7
            rr = r * (0.45 if k else 0.0)
            c = [np.cos(a) * rr, h * (0.62 + 0.3 * (k % 3) / 2), np.sin(a) * rr]
            s = trimesh.creation.icosphere(1, radius=1.0)
            s.apply_scale([r * 0.65, h * 0.14, r * 0.65] * np.array(1.0 + 0.1 * rng.random(3)))
            s.apply_translation(c)
            out.append(("dk_green", s))
        return out


@dataclass
class DrawComputer:
    """桌上一台電腦：螢幕（朝 +z）、腳座、鍵盤、滑鼠。原點在桌面正中，y0＝桌面高。
    riser＞0：螢幕墊在ㄇ形電腦架上（頂板＋兩側腳，高 riser，鍵盤可以收到架子底下）。"""

    y0: float = 0.74
    riser: float = 0.0

    def parts(self) -> list[Part]:
        y, r = self.y0, self.riser
        out: list[Part] = []
        if r > 0:
            out += [("dk_gray", box([0, y + r - 0.01, -0.14], [0.64, 0.02, 0.26])),
                    ("dk_gray", box([-0.31, y + (r - 0.02) / 2, -0.14], [0.02, r - 0.02, 0.26])), ("dk_gray", box([0.31, y + (r - 0.02) / 2, -0.14], [0.02, r - 0.02, 0.26]))]
        y_m = y + r
        return out + [("dk_dark", box([0, y_m + 0.015, -0.14], [0.2, 0.03, 0.16])), ("dk_dark", box([0, y_m + 0.1, -0.15], [0.05, 0.16, 0.03])),
                      ("dk_dark", box([0, y_m + 0.3, -0.14], [0.54, 0.33, 0.03])), ("dk_screen", box([0, y_m + 0.3, -0.122], [0.5, 0.29, 0.005])),
                      ("dk_gray", box([-0.03, y + 0.012, 0.12], [0.36, 0.024, 0.13])), ("dk_dark", box([0.22, y + 0.015, 0.12], [0.06, 0.03, 0.1]))]


@dataclass
class DrawOfficeChair:
    """有輪子的旋轉辦公椅：五星腳＋腳輪、氣壓桿、厚坐墊、微後仰的網背（含腰靠）、兩側扶手。正面朝 +z；width／depth 是腳架外徑的範圍。"""

    width: float = 0.62
    depth: float = 0.62
    back_h: float = 1.0
    seat_h: float = 0.47

    def parts(self) -> list[Part]:
        w, d, sh, bh = self.width, self.depth, self.seat_h, self.back_h
        rad = min(w, d) / 2 - 0.02
        out: list[Part] = []
        for k in range(5):
            a = 2 * np.pi * k / 5 + 0.3
            tip = np.array([np.sin(a) * rad, 0.06, np.cos(a) * rad])
            out.append(("dk_chair", cylinder([0, 0.1, 0], tip + [0, 0.04, 0], 0.022, 8)))
            out.append(("dk_chair", cylinder(tip, tip - [0, 0.06, 0], 0.03, 10)))  # 腳輪
        out.append(("dk_chair", cylinder([0, 0.1, 0], [0, sh - 0.08, 0], 0.028)))
        out.append(("dk_chair", box([0, sh - 0.075, 0], [0.3, 0.025, 0.26])))
        sw, sd = w * 0.8, d * 0.8
        out.append(("dk_chair_seat", box([0, sh - 0.035, 0.02], [sw, 0.07, sd])))
        tilt = trimesh.transformations.rotation_matrix(-0.14, [1, 0, 0])
        for mat, cx, cy, size in (("dk_chair_seat", 0.0, sh + 0.12 + (bh - sh - 0.12) * 0.28, [sw * 0.92, 0.22, 0.07]),  # 腰靠（厚）
                                  ("dk_chair", 0.0, sh + 0.12 + (bh - sh - 0.12) * 0.62, [sw * 0.9, bh - sh - 0.4, 0.035])):  # 網背
            m = box([0, 0, 0], size)
            T = tilt.copy()
            T[:3, 3] = [cx, cy, -sd / 2 + 0.03 - (cy - sh) * 0.14]
            m.apply_transform(T)
            out.append((mat, m))
        for sx in (-1, 1):  # 扶手：立柱＋護墊
            x = sx * (sw / 2 + 0.01)
            out.append(("dk_chair", box([x, sh + 0.1, -0.06], [0.03, 0.2, 0.04])))
            out.append(("dk_chair_seat", box([x, sh + 0.21, 0.02], [0.06, 0.03, 0.3])))
        out.append(("dk_chair", box([0, sh + 0.08, -sd / 2 + 0.01], [0.05, 0.16, 0.04])))  # 椅背支架
        return out


@dataclass
class DrawWindow:
    """牆上的窗：窗台下的實心牆、窗楣、深灰窗框、中間窗梃、半透明玻璃。原點在窗正下方地面、牆內側面上（local z=0），+z 朝房間裡，牆厚往 -z 吃 thick；width＝窗洞寬。
    牆本身在窗洞那一段由 drawing.to_spec 的 no_walls 拿掉，這個物件把窗台下、窗楣上補回去。"""

    width: float = 1.6
    sill: float = 0.9
    top: float = 2.05
    ceil: float = 3.0
    thick: float = 0.13
    frame: float = 0.05

    def parts(self) -> list[Part]:
        w, f, t = self.width / 2, self.frame, self.thick
        z0, z1 = -t, 0.0
        out: list[Part] = [("dk_wall", box([0, self.sill / 2, -t / 2], [self.width + 0.12, self.sill, t])),
                           ("dk_wall", box([0, (self.top + self.ceil) / 2, -t / 2], [self.width + 0.12, self.ceil - self.top, t])),
                           ("dk_white", box([0, self.sill + 0.015, 0.03], [self.width + 0.08, 0.03, 0.1]))]  # 窗台板
        y0, y1 = self.sill, self.top
        zc = (z0 + z1) / 2
        out += [("dk_win", box([0, y0 + f / 2, zc], [self.width, f, t + 0.01])), ("dk_win", box([0, y1 - f / 2, zc], [self.width, f, t + 0.01])),
                ("dk_win", box([-w + f / 2, (y0 + y1) / 2, zc], [f, y1 - y0, t + 0.01])), ("dk_win", box([w - f / 2, (y0 + y1) / 2, zc], [f, y1 - y0, t + 0.01])),
                ("dk_win", box([0, (y0 + y1) / 2, zc], [0.04, y1 - y0 - 2 * f, t + 0.01])),
                ("dk_glass", box([0, (y0 + y1) / 2, zc], [self.width - 2 * f, y1 - y0 - 2 * f, 0.008]))]
        return out


@dataclass
class DrawDeskThing:
    """桌上小東西：thing＝mug 馬克杯、pens 筆筒、papers 一疊紙、books 一疊書、frame 相框。原點在桌面，y0＝桌面高。"""

    thing: str = "mug"
    y0: float = 0.74

    def parts(self) -> list[Part]:
        y = self.y0
        if self.thing == "mug":
            return [("dk_white", cylinder([0, y, 0], [0, y + 0.1, 0], 0.04, 16)), ("dk_white", box([0.05, y + 0.05, 0], [0.03, 0.06, 0.012]))]
        if self.thing == "pens":
            return [("dk_gray", cylinder([0, y, 0], [0, y + 0.1, 0], 0.04, 12))] + [(m, cylinder([dx, y + 0.08, dz], [dx * 1.6, y + 0.17, dz * 1.6], 0.005, 6)) for m, dx, dz in (("dk_book1", 0.015, 0.0), ("dk_book2", -0.012, 0.012), ("dk_dark", 0.0, -0.015))]
        if self.thing == "papers":
            return [("dk_paper", box([0, y + 0.015, 0], [0.21, 0.03, 0.297], 0.12))]
        if self.thing == "books":
            return [("dk_book1", box([0, y + 0.02, 0], [0.24, 0.04, 0.17])), ("dk_book2", box([0.01, y + 0.06, 0], [0.22, 0.04, 0.16], 0.1)), ("dk_book3", box([0, y + 0.095, 0], [0.2, 0.03, 0.15], -0.08))]
        return [("dk_wood", box([0, y + 0.08, 0], [0.13, 0.16, 0.015], 0.0)), ("dk_paper", box([0, y + 0.08, 0.009], [0.1, 0.13, 0.003]))]
