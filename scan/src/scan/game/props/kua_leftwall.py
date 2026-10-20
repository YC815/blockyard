"""跨域教室：左牆檯面上的設備（熱轉印機、杯子轉印機、壓扣機、抽屜收納盒、印表機、螢幕）、檯面下的行李箱與紙箱、
檯面尾端的活動抽屜櫃與防潮箱、安全器材櫃、AVer 充電車、下牆檯面的 A3 UV 印表機、玻璃房裡的白色推車、紙箱、黑色工具箱、板材、電風扇。
原點在物件正下方地面、正面朝 +z、x 是寬、y 往上，單位公尺；放在檯面上的用 y0（底部離地）抬高。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def B(x, y, z, sx, sy, sz, yaw=0.0) -> trimesh.Trimesh:
    """中心 (x, y, z)、尺寸 (sx, sy, sz) 的方塊。"""
    return box([x, y, z], [sx, sy, sz], yaw)


def tilt(m: trimesh.Trimesh, ang: float, axis, point) -> trimesh.Trimesh:
    return m.apply_transform(trimesh.transformations.rotation_matrix(ang, axis, point=point))


def disk(x, y, z, r, t, sections=20) -> trimesh.Trimesh:
    """水平圓盤：中心 (x, y, z)、半徑 r、厚 t。"""
    return cylinder([x, y - t / 2, z], [x, y + t / 2, z], r, sections)


# ───────────────────────── 下牆檯面：A3 UV 印表機 ─────────────────────────


@dataclass
class KuaLeftUVPrinter:
    """A3 UV 平板印表機（照片 #216、#228、#864）：白色外殼（右側厚、頂後緣圓弧），正面上半是黑色亮面上蓋＋一條綠色飾條，
    中間開口露出黑色列印平台（往前伸出約 26 cm），左邊窄灰柱三顆按鈕，右邊黑色控制柱（黃色貼紙、液晶＋按鍵面板），頂上擺了公仔。
    scanbox：機身 0.72×0.53、頂離地 1.47（檯面 0.90）；平台前緣比機身前緣多 0.26。"""

    width: float = 0.72
    depth: float = 0.53
    height: float = 0.57
    y0: float = 0.90
    tray_out: float = 0.26

    def parts(self) -> list[Part]:
        w, d, h, y0 = self.width, self.depth, self.height, self.y0
        out: list[Part] = []
        W, K, G = "kuaLeft_uvWhite", "kuaLeft_uvBlack", "kuaLeft_uvGrey"
        side_r, side_l = 0.14, 0.035
        r = 0.07  # 右側頂後緣圓弧（照片 #864；再大會凸進前面的黑色上蓋）
        # 右側厚白殼（頂上圓弧）
        out.append((W, B(w / 2 - side_r / 2, y0 + (h - r) / 2, 0, side_r, h - r, d)))
        out.append((W, B(w / 2 - side_r / 2 - r / 2, y0 + h - r / 2, 0, side_r - r, r, d)))
        out.append((W, cylinder([w / 2 - r, y0 + h - r, -d / 2], [w / 2 - r, y0 + h - r, d / 2], r, 16)))
        # 左側薄白殼、背板、底座
        out.append((W, B(-w / 2 + side_l / 2, y0 + h / 2, 0, side_l, h, d)))
        out.append((W, B(0, y0 + h / 2, -d / 2 + 0.02, w - 0.02, h, 0.04)))
        out.append((G, B(0, y0 + 0.02, 0, w - 0.01, 0.04, d - 0.02)))
        # 頂板（白）＋前段黑色亮面上蓋（上半部）
        inner = w - side_r - side_l
        cx = -w / 2 + side_l + inner / 2
        lid_y0 = y0 + h * 0.58
        out.append((W, B(cx, y0 + h - 0.015, -0.06, inner, 0.03, d - 0.12)))
        out.append((K, B(cx, (lid_y0 + y0 + h) / 2, d / 2 - 0.13, inner, y0 + h - lid_y0, 0.26)))
        out.append(("kuaLeft_uvGreen", B(cx, lid_y0 + 0.012, d / 2 + 0.002, inner, 0.012, 0.01)))
        # 內腔（黑）：開口往裡 8 cm
        out.append((K, B(cx, (y0 + 0.04 + lid_y0) / 2, -0.05, inner, lid_y0 - y0 - 0.04, d - 0.16)))
        # 左邊灰柱＋三顆白鈕
        lx = -w / 2 + side_l + 0.045
        out.append((G, B(lx, (y0 + lid_y0) / 2, d / 2 - 0.03, 0.09, lid_y0 - y0, 0.06)))
        for k in range(3):
            out.append((W, B(lx - 0.012, lid_y0 - 0.05 - k * 0.035, d / 2 + 0.002, 0.03, 0.012, 0.006)))
        # 右邊黑色控制柱：黃色貼紙、液晶、按鍵
        rx = w / 2 - side_r - 0.055
        out.append((K, B(rx, (y0 + lid_y0) / 2, d / 2 - 0.03, 0.11, lid_y0 - y0, 0.06)))
        out.append(("kuaLeft_uvYellow", B(rx, lid_y0 - 0.03, d / 2 + 0.002, 0.04, 0.025, 0.006)))
        out.append(("kuaLeft_uvLcd", B(rx, lid_y0 - 0.085, d / 2 + 0.002, 0.07, 0.03, 0.006)))
        for i in range(3):
            for j in range(2):
                out.append((G, B(rx - 0.025 + i * 0.025, y0 + 0.08 + j * 0.035, d / 2 + 0.002, 0.016, 0.016, 0.006)))
        # 黑色列印平台：從內腔伸出
        tw = inner - 0.24
        tz0, tz1 = -d / 2 + 0.12, d / 2 + self.tray_out
        out.append((K, B(cx - 0.02, y0 + 0.07, (tz0 + tz1) / 2, tw, 0.03, tz1 - tz0)))
        out.append((G, B(cx - 0.02, y0 + 0.088, (tz0 + tz1) / 2 + 0.02, tw - 0.08, 0.008, tz1 - tz0 - 0.1)))
        out.append((K, B(cx - 0.02, y0 + 0.045, d / 2 + 0.06, tw * 0.8, 0.05, 0.12)))
        # 頂上的公仔、小盒
        out.append((K, B(cx + 0.05, y0 + h + 0.08, -0.05, 0.05, 0.16, 0.05)))
        out.append(("kuaLeft_toyA", B(cx + 0.18, y0 + h + 0.05, -0.08, 0.06, 0.1, 0.05)))
        out.append(("kuaLeft_toyB", B(cx - 0.12, y0 + h + 0.035, -0.1, 0.1, 0.07, 0.07)))
        return out


# ───────────────────────── 左牆檯面上的設備 ─────────────────────────


@dataclass
class KuaLeftMonitor:
    """黑色螢幕＋腳架、前面白色鍵盤（照片 #5868、#5904）：螢幕約 0.55 寬，底緣離檯面 0.10，頂離地約 1.33。"""

    width: float = 0.55
    y0: float = 0.87
    screen_h: float = 0.34

    def parts(self) -> list[Part]:
        w, y0, sh = self.width, self.y0, self.screen_h
        K = "kuaLeft_black"
        return [
            (K, B(0, y0 + 0.1 + sh / 2, -0.05, w, sh, 0.025)),
            ("kuaLeft_screen", B(0, y0 + 0.1 + sh / 2 + 0.005, -0.037, w - 0.02, sh - 0.03, 0.002)),
            (K, B(0, y0 + 0.06, -0.07, 0.04, 0.12, 0.02)),
            (K, B(0, y0 + 0.006, -0.05, 0.22, 0.012, 0.16)),
            ("kuaLeft_white", B(0, y0 + 0.012, 0.13, 0.42, 0.022, 0.14)),
        ]


@dataclass
class KuaLeftButtonPress:
    """徽章壓扣機（照片 #5904、#5868）：黑色長方底座、黑色機身前面一個白色圓模，右後方拉桿往上、頂端紅球。"""

    y0: float = 0.87

    def parts(self) -> list[Part]:
        y0 = self.y0
        K = "kuaLeft_black"
        out: list[Part] = [
            (K, B(0, y0 + 0.012, 0, 0.17, 0.024, 0.24)),
            (K, B(0, y0 + 0.08, 0.0, 0.14, 0.11, 0.15)),
            ("kuaLeft_white", cylinder([0, y0 + 0.085, 0.075], [0, y0 + 0.085, 0.079], 0.04, 20)),
            (K, B(0.075, y0 + 0.17, -0.03, 0.02, 0.07, 0.04)),
        ]
        top = np.array([0.08, y0 + 0.40, -0.02])
        out.append(("kuaLeft_metal", cylinder([0.08, y0 + 0.2, -0.03], top, 0.007, 8)))
        out.append(("kuaLeft_red", trimesh.creation.icosphere(1, radius=0.022).apply_translation(top)))
        return out


@dataclass
class KuaLeftInkjet:
    """黑色連續供墨印表機（Epson，照片 #5904、#5748）：扁長黑色機身、上蓋、前面出紙槽、白色紙張標籤，右側外掛墨水槽。"""

    width: float = 0.48
    depth: float = 0.30
    height: float = 0.17
    y0: float = 0.87

    def parts(self) -> list[Part]:
        w, d, h, y0 = self.width, self.depth, self.height, self.y0
        K = "kuaLeft_black"
        return [
            (K, B(0, y0 + h / 2, 0, w, h, d)),
            ("kuaLeft_darkgrey", B(0, y0 + h + 0.006, -0.02, w - 0.04, 0.012, d - 0.08)),
            ("kuaLeft_slot", B(0, y0 + 0.05, d / 2 + 0.001, w * 0.6, 0.025, 0.004)),
            ("kuaLeft_white", B(-0.02, y0 + h - 0.035, d / 2 + 0.002, w * 0.45, 0.03, 0.004)),
            (K, B(w / 2 + 0.035, y0 + 0.06, 0.02, 0.07, 0.12, 0.12)),
            ("kuaLeft_ink", B(w / 2 + 0.035, y0 + 0.06, 0.081, 0.06, 0.08, 0.004)),
        ]


@dataclass
class KuaLeftDrawerBox:
    """黑框多格抽屜收納盒（照片 #5748、#5868）：黑色外框，前面一格格半透明抽屜（裡面零件看起來偏紅棕），每格一張白色小標籤。"""

    width: float = 0.45
    depth: float = 0.25
    height: float = 0.50
    y0: float = 0.87
    rows: int = 7
    cols: int = 3

    def parts(self) -> list[Part]:
        w, d, h, y0 = self.width, self.depth, self.height, self.y0
        out: list[Part] = [("kuaLeft_black", B(0, y0 + h / 2, -0.01, w, h, d - 0.02))]
        cw, rh = (w - 0.02) / self.cols, (h - 0.02) / self.rows
        for i in range(self.cols):
            for j in range(self.rows):
                x = -w / 2 + 0.01 + cw * (i + 0.5)
                y = y0 + 0.01 + rh * (j + 0.5)
                out.append(("kuaLeft_drawer", B(x, y, d / 2 - 0.01, cw - 0.012, rh - 0.012, 0.02)))
                out.append(("kuaLeft_white", B(x, y + rh * 0.18, d / 2 + 0.001, cw * 0.4, rh * 0.18, 0.003)))
        return out


@dataclass
class KuaLeftBasket:
    """抽屜盒頂上的藍綠色塑膠籃＋上面的小紙盒（照片 #5748）。"""

    width: float = 0.30
    depth: float = 0.20
    height: float = 0.07
    y0: float = 1.37

    def parts(self) -> list[Part]:
        w, d, h, y0 = self.width, self.depth, self.height, self.y0
        T = "kuaLeft_teal"
        out: list[Part] = [(T, B(0, y0 + 0.005, 0, w, 0.01, d))]
        for sx in (-1, 1):
            out.append((T, B(sx * (w / 2 - 0.005), y0 + h / 2, 0, 0.01, h, d)))
            out.append((T, B(0, y0 + h / 2, sx * (d / 2 - 0.005), w, h, 0.01)))
        out.append(("kuaLeft_orangebox", B(-0.04, y0 + h + 0.025, 0.0, 0.14, 0.05, 0.10)))
        out.append(("kuaLeft_white", B(0.08, y0 + h + 0.02, 0.01, 0.10, 0.04, 0.08)))
        return out


@dataclass
class KuaLeftTape:
    """藍色膠帶台（照片 #5748）：藍色底座＋一捲膠帶。"""

    y0: float = 1.17

    def parts(self) -> list[Part]:
        y0 = self.y0
        return [
            ("kuaLeft_blue", B(0, y0 + 0.03, 0, 0.08, 0.06, 0.16)),
            ("kuaLeft_blue", B(0, y0 + 0.075, -0.02, 0.07, 0.05, 0.08)),
            ("kuaLeft_tape", cylinder([-0.03, y0 + 0.08, 0.01], [0.03, y0 + 0.08, 0.01], 0.04, 16)),
        ]


@dataclass
class KuaLeftMugPress:
    """杯子轉印機（照片 #5748、#5724）：黑色底板、橫放的黑色圓筒加熱夾、前面藍色控制盒（白色螢幕），上方黑色壓桿。"""

    y0: float = 0.87

    def parts(self) -> list[Part]:
        y0 = self.y0
        K = "kuaLeft_black"
        return [
            (K, B(0, y0 + 0.01, -0.02, 0.24, 0.02, 0.30)),
            (K, cylinder([-0.09, y0 + 0.11, -0.06], [0.09, y0 + 0.11, -0.06], 0.075, 18)),
            (K, B(0, y0 + 0.2, -0.06, 0.06, 0.04, 0.10)),
            (K, cylinder([0, y0 + 0.21, -0.03], [0, y0 + 0.28, 0.05], 0.012, 8)),
            ("kuaLeft_blue", B(0, y0 + 0.07, 0.08, 0.15, 0.12, 0.08)),
            ("kuaLeft_white", B(0, y0 + 0.08, 0.121, 0.10, 0.05, 0.003)),
        ]


@dataclass
class KuaLeftHeatPressSmall:
    """白色小型熱轉印機（照片 #5748、#5688）：寬白色底座＋灰色底邊、米色加熱台，後面白色立柱、往前伸的白色壓頭、灰色握把。"""

    y0: float = 0.87

    def parts(self) -> list[Part]:
        y0 = self.y0
        W = "kuaLeft_white"
        return [
            ("kuaLeft_darkgrey", B(0, y0 + 0.015, 0, 0.40, 0.03, 0.42)),
            (W, B(0, y0 + 0.055, 0, 0.38, 0.05, 0.40)),
            ("kuaLeft_beige", B(0, y0 + 0.088, 0.03, 0.30, 0.016, 0.28)),
            (W, B(0, y0 + 0.2, -0.16, 0.13, 0.26, 0.08)),
            (W, B(0, y0 + 0.30, -0.06, 0.12, 0.08, 0.20)),
            (W, B(0, y0 + 0.20, 0.03, 0.13, 0.14, 0.13)),
            ("kuaLeft_beige", B(0, y0 + 0.125, 0.03, 0.22, 0.03, 0.22)),
            ("kuaLeft_metal", cylinder([0, y0 + 0.30, 0.04], [0, y0 + 0.30, 0.16], 0.012, 8)),
            ("kuaLeft_red", cylinder([0.07, y0 + 0.30, -0.05], [0.16, y0 + 0.30, -0.05], 0.015, 8)),
        ]


@dataclass
class KuaLeftRedPress:
    """紅色手壓機（照片 #5748、#5724）：銀色圓底盤、紅色機身、頂上橘紅色圓筒握把。"""

    y0: float = 0.87

    def parts(self) -> list[Part]:
        y0 = self.y0
        return [
            ("kuaLeft_metal", disk(0, y0 + 0.012, 0.03, 0.09, 0.024)),
            ("kuaLeft_red", B(0, y0 + 0.12, -0.03, 0.08, 0.2, 0.08)),
            ("kuaLeft_red", B(0, y0 + 0.17, 0.02, 0.07, 0.06, 0.08)),
            ("kuaLeft_metal", cylinder([0, y0 + 0.03, 0.03], [0, y0 + 0.14, 0.03], 0.012, 10)),
            ("kuaLeft_orangeRed", cylinder([0, y0 + 0.22, -0.03], [0, y0 + 0.30, -0.03], 0.045, 16)),
        ]


@dataclass
class KuaLeftHeatPressBig:
    """大型平板熱轉印機（照片 #5688、#5724）：黑色底座＋灰色下加熱板，上蓋（銀色加熱板＋藍色外框）往後掀開約 55°，
    後面藍色控制盒（白色螢幕），掀起的蓋子前緣有黑色握把。scanbox：0.52（沿檯面）×0.7、頂離地約 1.5。"""

    width: float = 0.45
    depth: float = 0.55
    y0: float = 0.87
    open_deg: float = 55.0

    def parts(self) -> list[Part]:
        w, d, y0 = self.width, self.depth, self.y0
        out: list[Part] = [
            ("kuaLeft_black", B(0, y0 + 0.05, 0, w, 0.10, d)),
            ("kuaLeft_darkgrey", B(0, y0 + 0.115, 0.02, w - 0.04, 0.03, d - 0.1)),
            ("kuaLeft_blue", B(0, y0 + 0.17, -d / 2 + 0.06, 0.16, 0.14, 0.12)),
            ("kuaLeft_white", B(0, y0 + 0.19, -d / 2 + 0.121, 0.10, 0.05, 0.003)),
        ]
        # 掀開的上蓋：鉸鏈在後面上方，繞 x 軸往後轉
        hinge = np.array([0, y0 + 0.16, -d / 2 + 0.12])
        lid_len = d - 0.08
        a = np.radians(self.open_deg)
        for mat, m in (
            ("kuaLeft_metal", B(0, hinge[1], hinge[2] + lid_len / 2, w - 0.04, 0.03, lid_len)),
            ("kuaLeft_blue", B(0, hinge[1] + 0.035, hinge[2] + lid_len / 2, w - 0.02, 0.04, lid_len * 0.9)),
            ("kuaLeft_black", cylinder([-0.12, hinge[1] + 0.07, hinge[2] + lid_len], [0.12, hinge[1] + 0.07, hinge[2] + lid_len], 0.015, 8)),
        ):
            out.append((mat, tilt(m, -a, [1, 0, 0], hinge)))
        out.append(("kuaLeft_blue", B(0.0, y0 + 0.2, hinge[2] - 0.02, 0.06, 0.2, 0.05)))
        return out


@dataclass
class KuaLeftBag:
    """黑色筆電提袋（照片 #5688）：立著的黑色袋子、上面兩條提把。"""

    width: float = 0.40
    depth: float = 0.13
    height: float = 0.29
    y0: float = 0.87

    def parts(self) -> list[Part]:
        w, d, h, y0 = self.width, self.depth, self.height, self.y0
        K = "kuaLeft_bag"
        out: list[Part] = [(K, B(0, y0 + h / 2, 0, w, h, d)), (K, B(0, y0 + h * 0.4, d / 2 + 0.02, w * 0.8, h * 0.6, 0.04))]
        for sz in (-1, 1):
            for sx in (-1, 1):
                out.append((K, cylinder([sx * 0.09, y0 + h, sz * 0.03], [sx * 0.04, y0 + h + 0.08, sz * 0.03], 0.008, 6)))
            out.append((K, cylinder([-0.04, y0 + h + 0.08, sz * 0.03], [0.04, y0 + h + 0.08, sz * 0.03], 0.008, 6)))
        return out


@dataclass
class KuaLeftSheet:
    """攤在檯面上的牛皮紙（照片 #5688、#5724）：一張微微翹起的牛皮紙，上面一條紅色電線。"""

    width: float = 0.40
    depth: float = 0.50
    y0: float = 0.87

    def parts(self) -> list[Part]:
        w, d, y0 = self.width, self.depth, self.y0
        flat = B(0, y0 + 0.003, 0.05, w, 0.004, d - 0.1)
        up = tilt(B(0, y0 + 0.003, -d / 2 + 0.05, w, 0.004, 0.12), np.radians(25), [1, 0, 0], [0, y0, -d / 2 + 0.11])
        return [
            ("kuaLeft_kraft", flat),
            ("kuaLeft_kraft", up),
            ("kuaLeft_red", cylinder([-0.12, y0 + 0.01, 0.0], [0.1, y0 + 0.01, 0.12], 0.005, 6)),
            ("kuaLeft_red", cylinder([0.1, y0 + 0.01, 0.12], [0.15, y0 + 0.01, -0.08], 0.005, 6)),
        ]


@dataclass
class KuaLeftPlate:
    """白色熱轉印機後面靠牆立著的黑色板子（照片 #5748）。"""

    width: float = 0.36
    height: float = 0.28
    y0: float = 0.87

    def parts(self) -> list[Part]:
        return [("kuaLeft_black", tilt(B(0, self.y0 + self.height / 2, 0, self.width, self.height, 0.02), np.radians(-8), [1, 0, 0], [0, self.y0, 0]))]


@dataclass
class KuaLeftSafetyCab:
    """黃色「緊急安全器材櫃」（照片 #5688、#5712）：放在檯面尾端靠牆，黃色鐵櫃、正面黃框玻璃門（右側銀色門把）、
    門上方紅字橫條，裡面一層隔板、一瓶噴罐。scanbox：0.41（沿檯面）×0.67 高、深約 0.28。"""

    width: float = 0.41
    depth: float = 0.28
    height: float = 0.67
    y0: float = 0.87

    def parts(self) -> list[Part]:
        w, d, h, y0 = self.width, self.depth, self.height, self.y0
        Y = "kuaLeft_yellow"
        t = 0.02
        out: list[Part] = [
            (Y, B(0, y0 + h / 2, -d / 2 + t / 2, w, h, t)),
            (Y, B(-w / 2 + t / 2, y0 + h / 2, 0, t, h, d)),
            (Y, B(w / 2 - t / 2, y0 + h / 2, 0, t, h, d)),
            (Y, B(0, y0 + t / 2, 0, w, t, d)),
            (Y, B(0, y0 + h - t / 2, 0, w, t, d)),
            (Y, B(0, y0 + h * 0.42, 0, w - 2 * t, 0.015, d - 0.03)),
            # 門框
            (Y, B(0, y0 + h - 0.05, d / 2 - 0.01, w, 0.10, 0.02)),
            (Y, B(0, y0 + 0.03, d / 2 - 0.01, w, 0.06, 0.02)),
            (Y, B(-w / 2 + 0.025, y0 + h / 2, d / 2 - 0.01, 0.05, h, 0.02)),
            (Y, B(w / 2 - 0.05, y0 + h / 2, d / 2 - 0.01, 0.10, h, 0.02)),
            ("glass", B(-0.03, y0 + h / 2, d / 2 - 0.012, w - 0.15, h - 0.16, 0.006)),
            ("kuaLeft_red", B(0, y0 + h - 0.05, d / 2 + 0.001, w * 0.75, 0.035, 0.003)),
            ("kuaLeft_metal", B(w / 2 - 0.05, y0 + h * 0.55, d / 2 + 0.008, 0.025, 0.07, 0.015)),
            ("kuaLeft_white", cylinder([0.08, y0 + h * 0.42, 0.0], [0.08, y0 + h * 0.42 + 0.2, 0.0], 0.03, 10)),
        ]
        return out


@dataclass
class KuaLeftFireBlanket:
    """掛在牆上的紅色「滅火毯」袋（照片 #5688）：紅色扁袋、頂上一條黃綠色反光帶、前面黑色提帶。背面貼牆。"""

    width: float = 0.38
    depth: float = 0.07
    height: float = 0.42
    y0: float = 1.60

    def parts(self) -> list[Part]:
        w, d, h, y0 = self.width, self.depth, self.height, self.y0
        return [
            ("kuaLeft_red", B(0, y0 + h / 2, d / 2, w, h, d)),
            ("kuaLeft_reflect", B(0, y0 + h - 0.02, d / 2 + 0.002, w + 0.004, 0.04, d + 0.004)),
            ("kuaLeft_white", B(0, y0 + h * 0.62, d + 0.002, w * 0.65, 0.08, 0.003)),
            ("kuaLeft_black", B(-0.04, y0 + h * 0.3, d + 0.004, 0.025, 0.2, 0.006)),
            ("kuaLeft_black", B(0.04, y0 + h * 0.3, d + 0.004, 0.025, 0.2, 0.006)),
        ]


@dataclass
class KuaLeftAverCart:
    """AVer 筆電充電車（照片 #5664、#5688）：上下兩節黑色鐵櫃疊在一起，每節兩扇門（散熱孔、藍色鑰匙），底下小輪子，頂上放著筆電與白色充電器。
    scanbox：0.55×0.58、頂離地 1.52。"""

    width: float = 0.58
    depth: float = 0.55
    height: float = 1.52

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        K = "kuaLeft_black"
        out: list[Part] = []
        base = 0.08
        sec = (h - base) / 2
        for k in range(2):
            y = base + sec * k
            out.append((K, B(0, y + sec / 2, 0, w, sec - 0.01, d)))
            for sx in (-1, 1):
                out.append(("kuaLeft_darkgrey", B(sx * w / 4, y + sec / 2, d / 2 + 0.003, w / 2 - 0.02, sec - 0.06, 0.006)))
                for j in range(3):
                    out.append((K, B(sx * w / 4, y + sec - 0.08 - j * 0.03, d / 2 + 0.008, w / 4, 0.01, 0.006)))
            out.append(("kuaLeft_blue", B(0.05, y + sec / 2, d / 2 + 0.012, 0.015, 0.04, 0.02)))
            out.append(("kuaLeft_white", B(w / 2 - 0.08, y + sec - 0.05, d / 2 + 0.007, 0.06, 0.02, 0.003)))
        out.append((K, B(0, base / 2 + 0.02, 0, w - 0.04, 0.04, d - 0.04)))
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append(("kuaLeft_darkgrey", cylinder([sx * (w / 2 - 0.06) - 0.015, 0.03, sz * (d / 2 - 0.06)], [sx * (w / 2 - 0.06) + 0.015, 0.03, sz * (d / 2 - 0.06)], 0.03, 10)))
        out.append(("kuaLeft_darkgrey", B(0.05, h + 0.012, -0.03, 0.34, 0.024, 0.25)))
        out.append(("kuaLeft_white", B(-0.15, h + 0.03, 0.12, 0.08, 0.06, 0.06)))
        out.append(("kuaLeft_white", B(-0.05, h + 0.025, 0.16, 0.07, 0.05, 0.05)))
        return out


# ───────────────────────── 檯面尾端、檯面下 ─────────────────────────


@dataclass
class KuaLeftPedestal:
    """木色活動抽屜櫃（照片 #5904、#6072）：黑色側板、橘木色桌面與三個抽屜面（上淺下深）、黑色弧形把手、底下小輪子。"""

    width: float = 0.43
    depth: float = 0.52
    height: float = 0.70

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        O = "kuaLeft_orangeWood"
        out: list[Part] = [
            ("kuaLeft_black", B(0, (h - 0.03) / 2 + 0.03, -0.01, w, h - 0.05, d - 0.02)),
            (O, B(0, h - 0.012, 0, w + 0.01, 0.024, d + 0.01)),
        ]
        fronts = [(0.15, h - 0.03 - 0.075), (0.2, h - 0.03 - 0.15 - 0.1), (0.25, 0.05 + 0.125)]
        for fh, yc in fronts:
            out.append((O, B(0, yc, d / 2 - 0.005, w - 0.01, fh - 0.01, 0.02)))
            out.append(("kuaLeft_black", B(0, yc + fh * 0.2, d / 2 + 0.01, 0.1, 0.012, 0.012)))
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append(("kuaLeft_darkgrey", disk(sx * (w / 2 - 0.05), 0.02, sz * (d / 2 - 0.06), 0.022, 0.03, 10)))
        return out


@dataclass
class KuaLeftDryCab:
    """黑框玻璃防潮箱（照片 #5904、#6072）：黑色外框、正面整片玻璃門、裡面兩層隔板堆著零件盒，右邊黑色門把。"""

    width: float = 0.48
    depth: float = 0.33
    height: float = 0.75

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        K = "kuaLeft_black"
        t = 0.025
        out: list[Part] = [
            (K, B(0, t / 2, 0, w, t, d)),
            (K, B(0, h - t / 2, 0, w, t, d)),
            (K, B(0, h / 2, -d / 2 + 0.01, w, h, 0.02)),
            ("glass", B(-w / 2 + 0.005, h / 2, 0, 0.01, h - 2 * t, d)),
            ("glass", B(w / 2 - 0.005, h / 2, 0, 0.01, h - 2 * t, d)),
            ("glass", B(0, h / 2, d / 2 - 0.005, w - 0.04, h - 2 * t, 0.01)),
        ]
        for sx in (-1, 1):
            out.append((K, B(sx * (w / 2 - 0.012), h / 2, d / 2 - 0.012, 0.024, h, 0.024)))
            out.append((K, B(sx * (w / 2 - 0.012), h / 2, -d / 2 + 0.012, 0.024, h, 0.024)))
        for k, y in enumerate((h * 0.36, h * 0.66)):
            out.append(("kuaLeft_darkgrey", B(0, y, 0, w - 0.04, 0.008, d - 0.04)))
        # 裡面的零件盒
        for x, y, c in ((-0.1, 0.05, "kuaLeft_carton"), (0.08, 0.05, "kuaLeft_white"), (-0.08, h * 0.36 + 0.01, "kuaLeft_red"), (0.1, h * 0.36 + 0.01, "kuaLeft_carton"), (0.0, h * 0.66 + 0.01, "kuaLeft_white")):
            out.append((c, B(x, y + 0.05, -0.02, 0.15, 0.1, 0.2)))
        out.append((K, B(w / 2 - 0.05, h * 0.55, d / 2 + 0.01, 0.02, 0.12, 0.02)))
        return out


@dataclass
class KuaLeftSuitcase:
    """立著的硬殼行李箱（照片 #5664、#5724：檯面下一個藍色、一個紫色）：圓角箱身、中間一圈接縫、頂上把手、底下兩個輪子。"""

    width: float = 0.25
    depth: float = 0.42
    height: float = 0.66
    mat: str = "kuaLeft_suitBlue"

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        out: list[Part] = [
            (self.mat, B(0, 0.04 + (h - 0.04) / 2, 0, w, h - 0.04, d)),
            ("kuaLeft_black", B(0, 0.04 + (h - 0.04) / 2, 0, w + 0.006, h - 0.06, 0.01)),
            ("kuaLeft_black", B(0, h + 0.015, 0, 0.03, 0.03, 0.14)),
        ]
        for sz in (-1, 1):
            out.append(("kuaLeft_black", cylinder([-0.02, 0.025, sz * (d / 2 - 0.04)], [0.02, 0.025, sz * (d / 2 - 0.04)], 0.025, 10)))
        return out


@dataclass
class KuaLeftCarton:
    """紙箱（照片 #5904、#3072、#3140）：一個長方體，open=True 時頂上四片翻開的蓋片。顏色用 mat（預設牛皮紙色）。
    檯面上、箱子上的用 y0 抬高。"""

    width: float = 0.40
    depth: float = 0.30
    height: float = 0.30
    y0: float = 0.0
    mat: str = "kuaLeft_carton"
    open: bool = False
    label: bool = False

    def parts(self) -> list[Part]:
        w, d, h, y0 = self.width, self.depth, self.height, self.y0
        out: list[Part] = [(self.mat, B(0, y0 + h / 2, 0, w, h, d))]
        if self.open:
            top = y0 + h
            for sx in (-1, 1):  # 左右兩片往外翻
                f = B(sx * (w / 2 + 0.005), top + min(d, 0.3) * 0.15, 0, 0.006, min(d, 0.3) * 0.3, d * 0.95)
                out.append((self.mat, tilt(f, sx * np.radians(-35), [0, 0, 1], [sx * w / 2, top, 0])))
            for sz in (-1, 1):  # 前後兩片
                f = B(0, top + min(w, 0.4) * 0.12, sz * (d / 2 + 0.005), w * 0.95, min(w, 0.4) * 0.24, 0.006)
                out.append((self.mat, tilt(f, sz * np.radians(30), [1, 0, 0], [0, top, sz * d / 2])))
        if self.label:
            out.append(("kuaLeft_white", B(w * 0.15, y0 + h * 0.5, d / 2 + 0.002, w * 0.35, h * 0.25, 0.003)))
        return out


# ───────────────────────── 玻璃房裡的收納雜項 ─────────────────────────


@dataclass
class KuaLeftCart:
    """白色三層推車（照片 #3072、#3036）：白色鐵網籃三層、四根白色立柱、頂上白色握把、底下四個灰色輪子，
    籃子裡堆著木板塊與紙盒，頂層蓋著透明塑膠袋。0.45×0.35、高 0.78。"""

    width: float = 0.45
    depth: float = 0.35
    height: float = 0.78

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        W = "kuaLeft_cartWhite"
        out: list[Part] = []
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append((W, cylinder([sx * (w / 2 - 0.015), 0.07, sz * (d / 2 - 0.015)], [sx * (w / 2 - 0.015), h, sz * (d / 2 - 0.015)], 0.01, 8)))
                out.append(("kuaLeft_darkgrey", disk(sx * (w / 2 - 0.03), 0.03, sz * (d / 2 - 0.03), 0.03, 0.025, 10)))
        for y in (0.12, 0.40, 0.68):  # 三層籃子：底板＋四邊矮框
            out.append((W, B(0, y, 0, w - 0.02, 0.01, d - 0.02)))
            for sz in (-1, 1):
                out.append((W, B(0, y + 0.05, sz * (d / 2 - 0.012), w - 0.02, 0.10, 0.008)))
            for sx in (-1, 1):
                out.append((W, B(sx * (w / 2 - 0.012), y + 0.05, 0, 0.008, 0.10, d - 0.02)))
        out.append((W, cylinder([-w / 2 - 0.02, h, 0], [-w / 2 - 0.02, h + 0.06, 0], 0.01, 8)))
        # 籃子裡的東西
        out.append(("kuaLeft_ply", B(-0.05, 0.43, 0.0, 0.3, 0.05, 0.25)))
        out.append(("kuaLeft_ply", B(0.07, 0.465, 0.02, 0.2, 0.03, 0.2)))
        out.append(("kuaLeft_carton", B(0.0, 0.73, 0.0, 0.34, 0.08, 0.24)))
        out.append(("glass", B(0.0, 0.80, 0.02, 0.44, 0.12, 0.36)))
        out.append(("glass", B(0.0, 0.20, 0.0, 0.38, 0.14, 0.28)))
        return out


@dataclass
class KuaLeftFlightCase:
    """黑色鋁框工具箱（照片 #3072、#3036）：躺平的黑色箱子，邊角一圈銀色鋁條、前面兩個銀色扣鎖。"""

    width: float = 0.75
    depth: float = 0.35
    height: float = 0.20
    y0: float = 0.0

    def parts(self) -> list[Part]:
        w, d, h, y0 = self.width, self.depth, self.height, self.y0
        out: list[Part] = [("kuaLeft_black", B(0, y0 + h / 2, 0, w, h, d))]
        for y in (y0 + 0.01, y0 + h - 0.01, y0 + h * 0.55):
            out.append(("kuaLeft_alu", B(0, y, 0, w + 0.008, 0.016, d + 0.008)))
        for sx in (-1, 1):
            out.append(("kuaLeft_alu", B(sx * (w / 2 - 0.004), y0 + h / 2, 0, 0.016, h, d + 0.008)))
            out.append(("kuaLeft_alu", B(sx * w * 0.25, y0 + h * 0.55, d / 2 + 0.01, 0.04, 0.05, 0.015)))
        return out


@dataclass
class KuaLeftBoards:
    """靠著東西斜放的一疊板材（照片 #3072、#3140）：count 片薄板，底部在地上往前散開，上緣靠在後面（−z），往後斜 lean 度。"""

    width: float = 0.6
    height: float = 0.7
    count: int = 3
    thick: float = 0.012
    lean: float = 15.0
    y0: float = 0.0
    mat: str = "kuaLeft_ply"

    def parts(self) -> list[Part]:
        out: list[Part] = []
        for k in range(self.count):
            z = k * 0.025
            x = (k - (self.count - 1) / 2) * 0.03
            p = B(x, self.y0 + self.height / 2, z, self.width - k * 0.04, self.height - k * 0.05, self.thick)
            out.append((self.mat if k % 2 == 0 else "kuaLeft_plyDark", tilt(p, -np.radians(self.lean), [1, 0, 0], [0, self.y0, z])))
        return out


@dataclass
class KuaLeftScraps:
    """靠玻璃牆堆著的雷切剩料（照片 #3036、#4212）：好幾片挖空的木板框、斜靠的長木條，散成一堆。"""

    width: float = 0.6
    depth: float = 0.6

    def parts(self) -> list[Part]:
        rng = np.random.default_rng(3)
        out: list[Part] = []
        for k in range(7):  # 挖空的木框：四條邊
            fw, fh = rng.uniform(0.25, 0.45), rng.uniform(0.3, 0.55)
            x, z = rng.uniform(-self.width / 2 + 0.15, self.width / 2 - 0.15), rng.uniform(-self.depth / 2 + 0.1, self.depth / 2 - 0.1)
            yaw = rng.uniform(-0.6, 0.6)
            lean = rng.uniform(0.15, 0.45)
            mat = "kuaLeft_ply" if k % 2 else "kuaLeft_plyLight"
            bar = 0.05
            pieces = [B(0, fh / 2, 0, bar, fh, 0.006), B(fw - bar, fh / 2, 0, bar, fh, 0.006), B(fw / 2 - bar / 2, bar / 2, 0, fw, bar, 0.006), B(fw / 2 - bar / 2, fh - bar / 2, 0, fw, bar, 0.006)]
            for p in pieces:
                p.apply_transform(trimesh.transformations.rotation_matrix(-lean, [1, 0, 0]))
                p.apply_transform(trimesh.transformations.rotation_matrix(yaw, [0, 1, 0]))
                p.apply_translation([x - fw / 2, 0, z])
                out.append((mat, p))
        for k in range(6):  # 長木條
            L = rng.uniform(0.4, 0.7)
            x, z = rng.uniform(-self.width / 2 + 0.05, self.width / 2 - 0.05), rng.uniform(-self.depth / 2 + 0.05, self.depth / 2 - 0.05)
            p = B(0, L / 2, 0, 0.04, L, 0.008)
            p.apply_transform(trimesh.transformations.rotation_matrix(rng.uniform(-0.5, 0.5), [0, 0, 1]))
            p.apply_transform(trimesh.transformations.rotation_matrix(-rng.uniform(0.2, 0.6), [1, 0, 0]))
            p.apply_translation([x, 0, z])
            out.append(("kuaLeft_plyLight", p))
        return out


@dataclass
class KuaLeftFan:
    """黑色工業電風扇（照片 #3140、#3200）：圓形黑色鐵網罩（前後兩片＋外圈）、裡面三片銀色扇葉、後面馬達、U 形支架、圓弧底座，風扇面朝 +z。"""

    diameter: float = 0.50
    y0: float = 0.90

    def parts(self) -> list[Part]:
        r, y0 = self.diameter / 2, self.y0
        cy = y0 + r + 0.08
        K = "kuaLeft_black"
        ring = trimesh.creation.annulus(r_min=r - 0.012, r_max=r, height=0.12, sections=32)
        ring.apply_translation([0, cy, 0])
        out: list[Part] = [(K, ring)]
        for z in (-0.06, 0.06):  # 前後網罩：放射條＋同心圈
            for k in range(12):
                a = k * np.pi / 6
                out.append((K, cylinder([0, cy, z], [np.cos(a) * r, cy + np.sin(a) * r, z], 0.003, 4)))
            for rr in (r * 0.4, r * 0.7):
                c = trimesh.creation.annulus(r_min=rr - 0.004, r_max=rr, height=0.006, sections=28)
                c.apply_translation([0, cy, z])
                out.append((K, c))
        out.append((K, cylinder([0, cy, -0.04], [0, cy, -0.16], 0.07, 16)))
        out.append(("kuaLeft_darkgrey", cylinder([0, cy, 0.0], [0, cy, 0.03], 0.04, 12)))
        for k in range(3):  # 三片銀色扇葉
            a = k * 2 * np.pi / 3
            blade = B(np.cos(a) * r * 0.45, cy + np.sin(a) * r * 0.45, 0.0, r * 0.75, r * 0.4, 0.01)
            blade.apply_transform(trimesh.transformations.rotation_matrix(a, [0, 0, 1], point=[np.cos(a) * r * 0.45, cy + np.sin(a) * r * 0.45, 0.0]))
            out.append(("kuaLeft_fanBlade", blade))
        for sx in (-1, 1):  # U 形支架
            out.append((K, cylinder([sx * (r + 0.01), cy, 0], [sx * (r * 0.6), y0 + 0.02, 0.0], 0.012, 8)))
        out.append((K, cylinder([-r * 0.6, y0 + 0.015, 0], [r * 0.6, y0 + 0.015, 0], 0.015, 8)))
        for sz in (-1, 1):
            out.append((K, cylinder([0, y0 + 0.015, 0], [0, y0 + 0.015, sz * 0.2], 0.015, 8)))
        return out


@dataclass
class KuaLeftLongBoards:
    """角落斜靠在牆上的長木板（照片 #3140、#3200）：兩片淺色長松木板，底部站在檯面上、上緣靠牆。"""

    width: float = 0.20
    height: float = 0.75
    count: int = 2
    y0: float = 0.90
    lean: float = 8.0
    side_lean: float = 0.0  # 往 −x 側倒的角度（照片 #3140：上緣往窗戶那側倒）

    def parts(self) -> list[Part]:
        out: list[Part] = []
        for k in range(self.count):
            x = (k - (self.count - 1) / 2) * (self.width + 0.01)
            p = B(x, self.y0 + self.height / 2, 0.02 + k * 0.02, self.width, self.height - k * 0.04, 0.018)
            p = tilt(p, -np.radians(self.lean), [1, 0, 0], [0, self.y0, 0.02])
            out.append(("kuaLeft_plyLight", tilt(p, np.radians(self.side_lean), [0, 0, 1], [x, self.y0, 0])))
        return out
