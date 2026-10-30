"""四樓外廊東段：電梯廳牆面（木紋板、白踢腳、呼叫鈕、公告）、電梯門、飲水機、玻璃門。全部建模、不貼照片。
原點在物件正下方（貼牆的在牆面中央），正面朝 +z；材質前綴 wl4e_。"""

from __future__ import annotations

from dataclasses import dataclass

from scan.game.mesh import box, cylinder

Part = list


@dataclass
class Wl4ElPanel:
    """電梯廳牆板：黑踢腳線、白色下牆、三片橫向木紋板（照片 #3048、#312）。原點在牆面中央、地面。"""

    width: float = 1.05
    height: float = 2.3

    def parts(self) -> list:
        w, h = self.width, self.height
        out = [
            ("wl4e_black", box([0, 0.03, 0.015], [w, 0.06, 0.03])),
            ("wl4e_white", box([0, 0.31, 0.01], [w, 0.5, 0.02])),
        ]
        for y0, y1 in ((0.57, 1.12), (1.13, 1.72), (1.73, h)):
            out.append(("wl4e_wood", box([0, (y0 + y1) / 2, 0.01], [w, y1 - y0, 0.02])))
        for y in (0.565, 1.125, 1.725):
            out.append(("wl4e_groove", box([0, y, 0.012], [w, 0.012, 0.024])))
        return out


@dataclass
class Wl4ElCall(Wl4ElPanel):
    """電梯呼叫面板（照片 #3048）：板上有呼叫鈕＋兩個紅色樓層燈，左邊黃色公告、右邊禁菸牌。原點在牆板中央。"""

    def parts(self) -> list:
        out = Wl4ElPanel.parts(self)
        z = 0.02
        out += [
            ("wl4e_steel", box([0.05, 1.42, z + 0.01], [0.14, 0.28, 0.02])),
            ("wl4e_black", box([0.05, 1.42, z + 0.021], [0.1, 0.22, 0.004])),
            ("wl4e_red", box([0.05, 1.5, z + 0.025], [0.05, 0.03, 0.004])),
            ("wl4e_red", box([0.05, 1.45, z + 0.025], [0.05, 0.03, 0.004])),
            ("wl4e_steel", box([0.05, 1.33, z + 0.025], [0.04, 0.05, 0.006])),
            ("wl4e_yellow", box([-0.24, 1.5, z + 0.003], [0.21, 0.3, 0.006])),
            ("wl4e_ink", box([-0.24, 1.55, z + 0.007], [0.15, 0.04, 0.003])),
            ("wl4e_ink", box([-0.24, 1.46, z + 0.007], [0.15, 0.1, 0.003])),
            ("wl4e_white", box([0.36, 1.35, z + 0.003], [0.2, 0.28, 0.006])),
            ("wl4e_red", box([0.36, 1.37, z + 0.007], [0.12, 0.12, 0.003])),
            ("wl4e_ink", box([0.36, 1.37, z + 0.01], [0.1, 0.02, 0.003])),
        ]
        return out


@dataclass
class Wl4ElBoard(Wl4ElPanel):
    """電梯 2 右邊的牆板：白色公佈欄（樓層配置圖）＋下面兩張彩色海報（照片 #312、#3084）。原點在牆板中央。"""

    width: float = 0.6

    def parts(self) -> list:
        out = Wl4ElPanel.parts(self)
        z = 0.02
        out += [
            ("wl4e_steel", box([0, 1.8, z + 0.004], [0.52, 0.5, 0.008])),
            ("wl4e_white", box([0, 1.8, z + 0.01], [0.49, 0.47, 0.006])),
            ("wl4e_chart", box([0, 1.84, z + 0.014], [0.4, 0.3, 0.003])),
            ("wl4e_poster1", box([-0.1, 1.2, z + 0.003], [0.22, 0.3, 0.006])),
            ("wl4e_poster2", box([0.14, 1.2, z + 0.003], [0.22, 0.3, 0.006])),
            ("wl4e_white", box([0, 1.0, z + 0.003], [0.5, 0.06, 0.006])),
        ]
        return out


@dataclass
class Wl4ElNiche:
    """百葉門後面的白色牆面（照片 #3084：百葉門周圍是白牆、不是木板）。原點在牆面中央、地面。"""

    width: float = 1.0
    height: float = 2.3

    def parts(self) -> list:
        return [
            ("wl4e_black", box([0, 0.03, 0.015], [self.width, 0.06, 0.03])),
            ("wl4e_white", box([0, self.height / 2, 0.01], [self.width, self.height, 0.02])),
        ]


@dataclass
class Wl4ElDoor:
    """電梯雙開不鏽鋼門：兩片門板中間一條縫、不鏽鋼門框突出牆面、門檻（照片 #3048、#312）。原點在門洞中央、門面。"""

    width: float = 0.8
    height: float = 2.1

    def parts(self) -> list:
        w, h = self.width, self.height
        out = [
            ("wl4e_steel", box([-w / 4, h / 2, 0.0], [w / 2 - 0.006, h, 0.03])),
            ("wl4e_steel", box([w / 4, h / 2, 0.0], [w / 2 - 0.006, h, 0.03])),
            ("wl4e_black", box([0, h / 2, 0.016], [0.012, h, 0.004])),
            ("wl4e_steel", box([-w / 2 - 0.04, h / 2, 0.06], [0.08, h, 0.12])),
            ("wl4e_steel", box([w / 2 + 0.04, h / 2, 0.06], [0.08, h, 0.12])),
            ("wl4e_steel", box([0, h + 0.04, 0.06], [w + 0.16, 0.08, 0.12])),
            ("wl4e_black", box([0, 0.01, 0.04], [w, 0.02, 0.08])),
        ]
        return out


@dataclass
class Wl4DispBig:
    """落地式飲水機：黑色矮櫃、上方機身有藍色顯示窗、冷熱水按鈕、出水口與不鏽鋼承水盤、紅色警示貼紙（照片 #3084、#312）。原點在機身正下方，正面朝 +z。"""

    width: float = 0.5
    depth: float = 0.45
    height: float = 1.35

    def parts(self) -> list:
        w, d = self.width, self.depth
        zf = d / 2
        return [
            ("wl4e_cab", box([0, 0.35, 0], [w - 0.04, 0.7, d - 0.04])),
            ("wl4e_black", box([0, 0.03, 0], [w - 0.02, 0.06, d - 0.02])),
            ("wl4e_cab", box([0, 0.9, 0], [w, 0.4, d])),
            ("wl4e_black", box([0, 1.2, -0.02], [w - 0.02, 0.3, d - 0.04])),
            ("wl4e_black", box([0, 1.36, -0.03], [w - 0.06, 0.04, d - 0.1])),
            ("wl4e_blue", box([0, 1.27, zf - 0.04], [0.2, 0.1, 0.006])),
            ("wl4e_red", box([-0.14, 1.27, zf - 0.04], [0.05, 0.04, 0.006])),
            ("wl4e_red", box([0.14, 1.27, zf - 0.04], [0.05, 0.04, 0.006])),
            ("wl4e_blue", box([-0.07, 1.12, zf - 0.04], [0.06, 0.05, 0.008])),
            ("wl4e_red", box([0.07, 1.12, zf - 0.04], [0.06, 0.05, 0.008])),
            ("wl4e_steel", box([0, 0.99, zf + 0.01], [0.3, 0.025, 0.08])),
            ("wl4e_steel", box([0, 0.96, zf - 0.02], [0.32, 0.02, 0.12])),
            ("wl4e_black", cylinder([0, 1.04, zf - 0.07], [0, 1.0, zf - 0.01], 0.012, 8)),
            ("wl4e_red", box([0.12, 0.8, zf + 0.002], [0.16, 0.1, 0.005])),
            ("wl4e_white", box([-0.1, 0.55, zf - 0.019], [0.12, 0.08, 0.004])),
        ]


@dataclass
class Wl4GlassDoor:
    """玻璃門組：深灰鋁框、右邊一片可開的門（把手在靠白牆那側的雙拉桿）、另一邊固定玻璃，玻璃上半有霧面橫條（照片 #396、#456）。
    原點在組合中央、地面；正面朝 +z；局部 +x 是靠白牆（有拉桿）的那邊。"""

    width: float = 1.4
    height: float = 2.1

    def parts(self) -> list:
        w, h, t = self.width, self.height, 0.05
        zf = 0.03
        x0, x1 = -w / 2, w / 2
        xm = x1 - 0.55  # 門板 / 固定玻璃分界
        out = [
            ("wl4e_frame", box([0, h - t / 2, zf], [w, t, 0.06])),
            ("wl4e_frame", box([0, 0.02, zf], [w, 0.04, 0.06])),
            ("wl4e_frame", box([x0 + t / 2, h / 2, zf], [t, h, 0.06])),
            ("wl4e_frame", box([x1 - t / 2, h / 2, zf], [t, h, 0.06])),
            ("wl4e_frame", box([xm, h / 2, zf], [t, h, 0.06])),
            ("wl4e_gglass", box([(x0 + xm) / 2, h / 2, zf], [xm - x0 - t, h - 2 * t, 0.012])),
            ("wl4e_gglass", box([(xm + x1) / 2, h / 2, zf], [x1 - xm - t, h - 2 * t, 0.012])),
        ]
        # 固定玻璃：上半霧面橫條
        for y in (1.35, 1.5, 1.65, 1.8, 1.95):
            out.append(("wl4e_frost", box([(xm + x1) / 2, y, zf + 0.008], [x1 - xm - t - 0.02, 0.1, 0.004])))
        # 拉桿（靠分界那側，在門板上）
        hx = xm - 0.07
        for dx in (-0.025, 0.025):
            out.append(("wl4e_steel", cylinder([hx + dx, 0.85, zf + 0.04], [hx + dx, 1.3, zf + 0.04], 0.012, 8)))
        for y in (0.88, 1.27):
            out.append(("wl4e_steel", box([hx, y, zf + 0.03], [0.06, 0.015, 0.02])))
        return out
