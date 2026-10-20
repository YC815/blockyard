"""跨域右牆（u ≈ 2.3）檯面一帶：檯面上的 3D 列印機、真空成型機、乾燥箱、料架，牆上四塊黑色洞洞板與掛著的工具。
照片 #40（正面全景）、#72、#180、#1416、#1656、#1908、#1920、#1935、#1950、#2016、#2035、#2060、#2100。
全部原點在物件正下方地面、正面朝 +z；放在檯面上的東西底部抬到檯面高 0.9 m。材質名都以 kuaRight 開頭。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]
TOP = 0.90  # 右牆檯面高（scanbox：檯面點中位數 0.90）


def rot_z(m: trimesh.Trimesh, ang: float, about) -> trimesh.Trimesh:
    """在板面（x–y 平面）內繞 about 轉 ang 弧度（逆時針，從 +z 往回看）。"""
    T = trimesh.transformations.rotation_matrix(ang, [0, 0, 1], about)
    return m.apply_transform(T)


def rot_x(m: trimesh.Trimesh, ang: float, about) -> trimesh.Trimesh:
    T = trimesh.transformations.rotation_matrix(ang, [1, 0, 0], about)
    return m.apply_transform(T)


def spool(c, axis: str, r: float, w: float, fil: str, flange: str = "kuaRight_cardboard", hub: str = "kuaRight_white") -> list[Part]:
    """線材捲：兩片邊盤＋中間線材＋中心孔。axis 'x'／'y'／'z'。"""
    c = np.asarray(c, float)
    e = {"x": np.array([1.0, 0, 0]), "y": np.array([0, 1.0, 0]), "z": np.array([0, 0, 1.0])}[axis]
    ft = min(0.006, w * 0.12)
    return [
        (flange, cylinder(c - e * w / 2, c - e * (w / 2 - ft), r, 20)),
        (flange, cylinder(c + e * (w / 2 - ft), c + e * w / 2, r, 20)),
        (fil, cylinder(c - e * (w / 2 - ft), c + e * (w / 2 - ft), r * 0.88, 20)),
        (hub, cylinder(c - e * (w / 2 + 0.002), c + e * (w / 2 + 0.002), r * 0.3, 10)),
    ]


# ---------------------------------------------------------------- 檯面上的設備


@dataclass
class KuaRightBoxPrinter:
    """白色封閉式 3D 列印機（左端靠玻璃房那台）：白色方殼、上緣一圈黑框、頂部敞開露出四個黑色噴頭座與白色小盒，
    後上方四條灰色進料管繞成圈，正面左邊大片黑色玻璃門，右側面掛兩捲線材（上橘、下淺棕）。照片 #2100、#72、#1908。
    scanbox：機身 0.46×0.55、高 0.43（頂 1.33），右側料架厚 0.12，進料管圈頂到 1.68。"""

    width: float = 0.46
    depth: float = 0.55
    height: float = 0.43

    def parts(self) -> list[Part]:
        W, D, H, b = self.width, self.depth, self.height, TOP
        out: list[Part] = [
            ("kuaRight_white", box([0, b + (H - 0.03) / 2, 0], [W, H - 0.03, D])),
            ("kuaRight_black", box([0, b + H - 0.015, 0], [W, 0.03, D])),  # 上緣黑框
            ("kuaRight_black", box([0, b + H - 0.005, 0], [W - 0.06, 0.012, D - 0.06])),  # 敞開的頂部看進去是黑的
            # 正面：左邊大片黑玻璃門、右上小螢幕
            ("kuaRight_darkglass", box([-0.06, b + 0.2, D / 2 + 0.004], [W - 0.17, 0.33, 0.008])),
            ("kuaRight_black", box([W / 2 - 0.06, b + 0.3, D / 2 + 0.004], [0.06, 0.05, 0.008])),
            ("kuaRight_gray", box([0, b + 0.01, 0], [W + 0.004, 0.02, D + 0.004])),  # 底座縫
        ]
        # 頂部：四個黑色噴頭座排成一列＋白色小盒
        for i in range(4):
            out.append(("kuaRight_black", box([-0.12 + i * 0.07, b + H + 0.025, -0.08], [0.05, 0.05, 0.07])))
        out.append(("kuaRight_white", box([0.13, b + H + 0.03, -0.05], [0.07, 0.06, 0.06])))
        # 四條進料管：從後上方往上繞成細長的圈
        for i in range(4):
            x0, hw, top = -0.13 + i * 0.07, 0.03, 0.30 - abs(i - 1.5) * 0.02
            pts = [[x0 - hw, b + H + 0.05, -0.17]]
            for t in np.linspace(np.pi, 0, 7):
                pts.append([x0 + hw * np.cos(t), b + H + top - hw + hw * np.sin(t), -0.17])
            pts.append([x0 + hw, b + H + 0.05, -0.17])
            for p, q in zip(pts[:-1], pts[1:]):
                out.append(("kuaRight_tube", cylinder(p, q, 0.005, 6)))
        # 右側面：白色彎板料架＋兩捲線材（上橘、下淺棕）
        x = W / 2
        out.append(("kuaRight_white", box([x + 0.012, b + 0.21, 0.02], [0.024, 0.40, 0.24])))
        out += spool([x + 0.07, b + 0.31, 0.02], "x", 0.10, 0.07, "kuaRight_orange")
        out += spool([x + 0.07, b + 0.11, 0.02], "x", 0.10, 0.07, "kuaRight_tanfil")
        return out


@dataclass
class KuaRightVacForm:
    """白色桌上型真空成型機（右牆檯面第二台，掛著黑色洞洞板 1 的下方）：白色底座（正面斜板上黑色橢圓顯示窗＋灰色旋鈕）、
    灰色抽氣平台、上面黃色托盤與藍色小件，四根銀色立柱撐著白色加熱上蓋（正面右側灰色圓鈕），蓋上放紙箱板與白紙。
    照片 #40、#1908、#1920、#2060。scanbox：上蓋 0.65×0.43、高 1.27–1.47；底座高 0.18、往前多 3 cm。"""

    width: float = 0.65
    depth: float = 0.43

    def parts(self) -> list[Part]:
        W, D, b = self.width, self.depth, TOP
        zf = D / 2 + 0.03
        out: list[Part] = [
            ("kuaRight_white", box([0, b + 0.075, 0.015], [W, 0.15, D + 0.03])),
            ("kuaRight_white", rot_x(box([0, b + 0.09, zf - 0.03], [W - 0.04, 0.12, 0.05]), -0.45, [0, b + 0.03, zf - 0.03])),  # 正面斜板
            ("kuaRight_black", box([-0.06, b + 0.085, zf + 0.004], [0.14, 0.04, 0.012])),  # 顯示窗
            ("kuaRight_gray", cylinder([0.08, b + 0.085, zf - 0.01], [0.08, b + 0.085, zf + 0.02], 0.025, 14)),  # 旋鈕
            ("kuaRight_gray", box([0, b + 0.16, 0], [W - 0.12, 0.02, D - 0.1])),  # 抽氣平台
            ("kuaRight_white", box([0, b + 0.18, 0], [W - 0.06, 0.02, D - 0.04])),  # 夾框
            ("kuaRight_yellow", box([-0.15, b + 0.21, 0.04], [0.24, 0.04, 0.13])),  # 黃色托盤
            ("kuaRight_blue", box([-0.12, b + 0.24, 0.04], [0.16, 0.02, 0.05])),
            ("kuaRight_white", box([0, b + 0.465, 0], [W, 0.17, D])),  # 加熱上蓋
            ("kuaRight_gray", box([0, b + 0.385, D / 2 - 0.01], [W - 0.04, 0.012, 0.03])),  # 上蓋下緣
            ("kuaRight_gray", cylinder([0.24, b + 0.46, D / 2 - 0.01], [0.24, b + 0.46, D / 2 + 0.03], 0.045, 16)),  # 側邊圓鈕
            ("kuaRight_cardboard", box([-0.02, b + 0.558, 0.0], [0.52, 0.012, 0.34])),  # 蓋上的紙箱板
            ("kuaRight_paper", box([-0.12, b + 0.568, 0.05], [0.28, 0.008, 0.2])),
            ("kuaRight_wood", box([0.05, b + 0.57, -0.14], [0.42, 0.015, 0.06])),
        ]
        for sx in (-1, 1):
            for sz in (-1, 1):
                x, z = sx * (W / 2 - 0.05), sz * (D / 2 - 0.06)
                out.append(("kuaRight_silver", cylinder([x, b + 0.15, z], [x, b + 0.38, z], 0.012, 10)))
        return out


@dataclass
class KuaRightA1Mini:
    """小型開放式 3D 列印機（Bambu A1 mini 型）：白色底座、金棕色 PEI 平台、右後方一根銀色 Z 柱（頂上紅色提把），
    銀色 X 軸橫臂往左伸、白色噴頭；底座正面右邊白色小螢幕。照片 #2035、#1920、#1935。scanbox：Z 柱在 v −0.38、頂 1.25–1.35。"""

    width: float = 0.34
    depth: float = 0.46

    def parts(self) -> list[Part]:
        W, D, b = self.width, self.depth, TOP
        cx, cz = W / 2 - 0.04, -D / 2 + 0.06
        out: list[Part] = [
            ("kuaRight_white", box([0, b + 0.03, 0], [W, 0.06, D])),
            ("kuaRight_bed", box([-0.03, b + 0.07, 0.04], [0.19, 0.01, 0.19])),
            ("kuaRight_silver", box([cx, b + 0.06 + 0.15, cz], [0.05, 0.30, 0.05])),  # Z 柱
            ("kuaRight_silver", box([cx - 0.15, b + 0.20, cz + 0.035], [0.30, 0.03, 0.025])),  # X 軸橫臂
            ("kuaRight_white", box([-0.06, b + 0.18, cz + 0.06], [0.06, 0.09, 0.06])),  # 噴頭
            ("kuaRight_white", box([cx - 0.01, b + 0.30, cz + 0.035], [0.08, 0.05, 0.04])),  # 柱頂白盒
            # 紅色提把（ㄇ字）
            ("kuaRight_maroon", box([cx - 0.04, b + 0.36, cz], [0.012, 0.07, 0.02])),
            ("kuaRight_maroon", box([cx + 0.04, b + 0.36, cz], [0.012, 0.07, 0.02])),
            ("kuaRight_maroon", box([cx, b + 0.39, cz], [0.09, 0.014, 0.02])),
            # 正面右邊的小螢幕座
            ("kuaRight_white", box([W / 2 - 0.07, b + 0.05, D / 2 + 0.01], [0.12, 0.08, 0.06])),
            ("kuaRight_screen", box([W / 2 - 0.07, b + 0.055, D / 2 + 0.042], [0.08, 0.05, 0.004])),
        ]
        return out


@dataclass
class KuaRightDryer:
    """黑色線材乾燥箱（CREALITY 字樣）：黑色方箱、頂部前緣圓弧、正面深色玻璃窗下方藍色小螢幕、灰色底邊，頂上一根白色進料管。
    照片 #2035、#1920、#1935。scanbox：v −0.30～−0.02、頂 1.23。"""

    width: float = 0.21
    depth: float = 0.30
    height: float = 0.31

    def parts(self) -> list[Part]:
        W, D, H, b = self.width, self.depth, self.height, TOP
        out: list[Part] = [
            ("kuaRight_black", box([0, b + (H - 0.03) / 2 + 0.015, -0.015], [W, H - 0.03, D - 0.03])),
            ("kuaRight_black", cylinder([-W / 2, b + H - 0.04, D / 2 - 0.04], [W / 2, b + H - 0.04, D / 2 - 0.04], 0.04, 12)),  # 前上緣圓弧
            ("kuaRight_black", box([0, b + (H - 0.04) / 2, D / 2 - 0.02], [W, H - 0.04, 0.04])),
            ("kuaRight_gray", box([0, b + 0.0075, 0], [W + 0.004, 0.015, D + 0.004])),
            ("kuaRight_darkglass", box([0, b + 0.15, D / 2 + 0.002], [W - 0.03, 0.18, 0.006])),
            ("kuaRight_screen", box([0, b + 0.06, D / 2 + 0.003], [0.07, 0.025, 0.006])),
            ("kuaRight_tube", cylinder([0.0, b + H, -0.02], [0.0, b + H + 0.12, -0.02], 0.004, 6)),
        ]
        return out


@dataclass
class KuaRightA1:
    """開放式 3D 列印機（Bambu A1 型）：長條白色底座（前段三條溝）、深棕灰色 PEI 平台，左右兩根銀色立柱＋頂橫樑成門型，
    中間銀色 X 軸與白色噴頭，頂橫樑左側長出白色料架臂（斜斜往上、往牆靠，伸到洞洞板中段）；正面右邊立著一片小螢幕。
    照片 #2016、#1935、#1950、#40。scanbox：立柱在 v 0.03、0.42，頂樑約 1.37，底座 u 1.69–2.25。"""

    width: float = 0.42
    depth: float = 0.54

    def parts(self) -> list[Part]:
        W, D, b = self.width, self.depth, TOP
        gz, top = -0.06, 0.47
        out: list[Part] = [
            ("kuaRight_white", box([0, b + 0.035, 0], [W - 0.02, 0.07, D])),
            ("kuaRight_bed2", box([0, b + 0.075, 0.06], [0.27, 0.01, 0.27])),
            ("kuaRight_silver", box([0, b + top + 0.015, gz], [W, 0.035, 0.045])),  # 頂橫樑
            ("kuaRight_silver", box([0, b + 0.24, gz + 0.04], [W - 0.06, 0.03, 0.03])),  # X 軸
            ("kuaRight_white", box([-0.05, b + 0.22, gz + 0.08], [0.07, 0.11, 0.07])),  # 噴頭
            # 白色料架臂：從頂橫樑斜斜往上、往後（靠牆）長到洞洞板中段，中間一根往前伸的橫桿（桿端上翹），頂端再一根短橫桿
            ("kuaRight_white", cylinder([-0.06, b + top + 0.02, gz], [-0.04, b + top + 0.14, gz - 0.10], 0.02, 10)),
            ("kuaRight_white", cylinder([-0.04, b + top + 0.14, gz - 0.10], [-0.04, b + top + 0.24, gz - 0.12], 0.018, 10)),
            ("kuaRight_white", cylinder([-0.04, b + top + 0.14, gz - 0.10], [-0.04, b + top + 0.14, gz + 0.06], 0.016, 10)),
            ("kuaRight_white", cylinder([-0.04, b + top + 0.14, gz + 0.06], [-0.04, b + top + 0.17, gz + 0.06], 0.02, 10)),
            ("kuaRight_white", cylinder([-0.04, b + top + 0.24, gz - 0.12], [-0.04, b + top + 0.24, gz - 0.04], 0.014, 10)),
            # 正面右邊立著的小螢幕
            ("kuaRight_white", box([W / 2 - 0.05, b + 0.1, D / 2 - 0.03], [0.09, 0.06, 0.012])),
            ("kuaRight_screen", box([W / 2 - 0.05, b + 0.1, D / 2 - 0.023], [0.075, 0.045, 0.003])),
        ]
        for k in (-1, 0, 1):  # 底座前段的溝
            out.append(("kuaRight_gray", box([k * 0.08, b + 0.071, D / 2 - 0.06], [0.01, 0.003, 0.1])))
        for sx in (-1, 1):
            out.append(("kuaRight_silver", box([sx * (W / 2 - 0.02), b + 0.07 + (top - 0.07) / 2, gz], [0.04, top - 0.07, 0.045])))
            out.append(("kuaRight_gray", box([sx * (W / 2 - 0.02), b + 0.08, gz], [0.05, 0.02, 0.07])))
        return out


@dataclass
class KuaRightAmsLite:
    """四捲料架（AMS lite 型）：中間灰色立柱＋頂上圓盤分料頭，四捲線材分兩前兩後立著（軸沿左右），紙盤邊、彩色／白／棕線材。
    照片 #2016、#1656、#40。scanbox：v 0.50～1.0、u 1.71～2.25、頂 1.29。"""

    def parts(self) -> list[Part]:
        b = TOP
        out: list[Part] = [
            ("kuaRight_gray", cylinder([0, b, 0], [0, b + 0.30, 0], 0.025, 10)),
            ("kuaRight_gray", cylinder([0, b + 0.29, 0], [0, b + 0.34, 0], 0.07, 16)),
            ("kuaRight_gray", box([0, b + 0.01, 0], [0.34, 0.02, 0.06])),
            ("kuaRight_gray", box([0, b + 0.01, 0], [0.06, 0.02, 0.34])),
        ]
        fils = ["kuaRight_rainbow", "kuaRight_whitefil", "kuaRight_brownfil", "kuaRight_tanfil"]
        k = 0
        for sz in (-1, 1):
            for sx in (-1, 1):
                out.append(("kuaRight_gray", box([sx * 0.11, b + 0.06, sz * 0.12], [0.03, 0.12, 0.03])))
                out += spool([sx * 0.11, b + 0.12, sz * 0.12], "x", 0.10, 0.068, fils[k])
                k += 1
        return out


@dataclass
class KuaRightSpoolStack:
    """平放疊起來的四捲線材（套著透明塑膠袋）：由上而下黑、淡紫、淡藍、白。照片 #1656、#1416、#2016。"""

    def parts(self) -> list[Part]:
        out: list[Part] = []
        for i, fil in enumerate(["kuaRight_whitefil", "kuaRight_skyfil", "kuaRight_purplefil", "kuaRight_blackfil"]):
            out += spool([0, TOP + 0.034 + i * 0.07, 0], "y", 0.10, 0.068, fil, flange="kuaRight_clear", hub="kuaRight_white")
        return out


@dataclass
class KuaRightCase:
    """黑色硬殼工具包，斜靠在牆上（洞洞板 3 左下方）：圓角黑殼、中間一道拉鍊縫。照片 #1644、#1656、#1416。"""

    def parts(self) -> list[Part]:
        b = TOP
        piv = [0, b, 0.05]
        return [
            ("kuaRight_black", rot_x(box([0, b + 0.18, 0.0], [0.36, 0.36, 0.10]), -0.3, piv)),
            ("kuaRight_gray", rot_x(box([0, b + 0.18, 0.0], [0.365, 0.012, 0.105]), -0.3, piv)),
        ]


@dataclass
class KuaRightDrawer:
    """粉紅白色三層小抽屜盒：白色外框、三格粉紅抽屜面、小把手。照片 #1416、#180。"""

    def parts(self) -> list[Part]:
        b, W, H, D = TOP, 0.17, 0.22, 0.2
        out: list[Part] = [("kuaRight_white", box([0, b + H / 2, 0], [W, H, D]))]
        for i in range(3):
            y = b + 0.015 + (i + 0.5) * (H - 0.03) / 3
            out.append(("kuaRight_pink", box([0, y, D / 2 + 0.003], [W - 0.03, (H - 0.03) / 3 - 0.012, 0.006])))
            out.append(("kuaRight_white", box([0, y, D / 2 + 0.009], [0.04, 0.012, 0.008])))
        return out


@dataclass
class KuaRightBlock:
    """檯面上的小東西：一個方塊（延長線、紙箱、焊台、膠帶台、切割墊……），材質用 mat，y0 是底部離地。"""

    width: float = 0.2
    depth: float = 0.2
    height: float = 0.1
    y0: float = TOP
    mat: str = "kuaRight_black"

    def parts(self) -> list[Part]:
        return [(self.mat, box([0, self.y0 + self.height / 2, 0], [self.width, self.height, self.depth]))]


@dataclass
class KuaRightSolder:
    """焊台：黑色底座、正面藍色面板，後面一支黑色烙鐵架（斜立的圓筒）。照片 #1416。"""

    def parts(self) -> list[Part]:
        b = TOP
        return [
            ("kuaRight_black", box([0, b + 0.035, 0], [0.13, 0.07, 0.15])),
            ("kuaRight_blue", box([0, b + 0.035, 0.077], [0.11, 0.05, 0.006])),
            ("kuaRight_black", cylinder([0.12, b, -0.02], [0.14, b + 0.12, -0.06], 0.02, 10)),
            ("kuaRight_black", box([0.12, b + 0.01, -0.02], [0.07, 0.02, 0.1])),
        ]


# ---------------------------------------------------------------- 牆上的洞洞板


def plier(x, y, L, ang, mat, spread=0.18, head="kuaRight_steel") -> list[Part]:
    """掛著的鉗子（頭在上、兩支把手往下張開）：x, y 是鉗頭位置，ang 整支在板面內轉的角度。"""
    z = 0.035
    parts = [(head, box([x, y - 0.02, z], [0.03, 0.05, 0.015]))]
    for s in (-1, 1):
        h = box([x, y - 0.04 - L * 0.37, z], [0.016, L * 0.75, 0.016])
        rot_z(h, s * spread, [x, y - 0.04, z])
        parts.append((mat, h))
    return [(m, rot_z(g, ang, [x, y, z])) for m, g in parts]


def ring(x, y, r, mat, t=0.03) -> list[Part]:
    """套在掛勾上的膠帶捲（正面看是圓圈）。"""
    m = trimesh.creation.annulus(r_min=r * 0.62, r_max=r, height=t, sections=20)
    m.apply_translation([x, y, 0.03 + t / 2])
    return [(mat, m), ("kuaRight_white", box([x, y + r * 0.6, 0.03], [0.012, 0.012, 0.05]))]


def hook(x, y) -> list[Part]:
    return [("kuaRight_white", box([x, y, 0.035], [0.012, 0.012, 0.04])), ("kuaRight_white", box([x, y + 0.012, 0.055], [0.012, 0.03, 0.012]))]


def holes(W: float, H: float, y0: float, z: float, pitch: float = 0.038, size: float = 0.012) -> trimesh.Trimesh:
    """洞洞板的方孔：板面前一層深黑小方片（每孔兩個三角形，不挖真的洞）。孔距 3.8 cm、孔 1.2 cm（照片 #1950 對 A4 紙比例量）。"""
    nx, ny = int((W - 0.03) // pitch), int((H - 0.03) // pitch)
    xs = (np.arange(nx + 1) - nx / 2) * pitch
    ys = y0 + H / 2 + (np.arange(ny + 1) - ny / 2) * pitch
    X, Y = np.meshgrid(xs, ys)
    c = np.stack([X.ravel(), Y.ravel()], 1)
    d = size / 2
    v = np.concatenate([np.c_[c + [sx, sy], np.full(len(c), z)] for sx, sy in ((-d, -d), (d, -d), (d, d), (-d, d))])
    n = len(c)
    i = np.arange(n)
    f = np.concatenate([np.c_[i, i + n, i + 2 * n], np.c_[i, i + 2 * n, i + 3 * n]])
    return trimesh.Trimesh(v, f, process=False)


@dataclass
class KuaRightPegboard:
    """黑色洞洞板（方孔板）＋掛在上面的工具。原點在牆面、板子正下方地面；板子離牆 1.5 cm、厚 1.2 cm，正面朝 +z。
    which 決定板上掛什麼（照片逐塊對：1＝#2060，2＝#1935、#1950，3＝#1950、#180，4＝#1416、#180）。尺寸從掃描牆面暗區量。"""

    width: float = 0.9
    height: float = 0.46
    y0: float = 1.28
    which: str = "1"

    def parts(self) -> list[Part]:
        W, H, y0 = self.width, self.height, self.y0
        out: list[Part] = [("kuaRight_board", box([0, y0 + H / 2, 0.021], [W, H, 0.012])), ("kuaRight_hole", holes(W, H, y0, 0.0278))]
        for x in (-W / 2 + 0.06, W / 2 - 0.06):  # 四個角的支撐座
            for y in (y0 + 0.05, y0 + H - 0.05):
                out.append(("kuaRight_board", box([x, y, 0.0075], [0.04, 0.04, 0.015])))
        P = lambda fx, fy: (-W / 2 + fx * W, y0 + H - fy * H)  # noqa: E731  照片上的相對位置（左→右、上→下）
        getattr(self, f"_b{self.which}")(out, P)
        return out

    def _b1(self, out, P):
        x, y = P(0.86, 0.13)  # 紅色 C 型夾
        out += [("kuaRight_red", box([x - 0.04, y, 0.04], [0.015, 0.09, 0.02])), ("kuaRight_red", box([x, y + 0.04, 0.04], [0.08, 0.015, 0.02])),
                ("kuaRight_red", box([x, y - 0.04, 0.04], [0.08, 0.015, 0.02])), ("kuaRight_steel", box([x + 0.025, y, 0.04], [0.008, 0.07, 0.008]))]
        x, y = P(0.945, 0.06)
        out.append(("kuaRight_green", box([x, y, 0.035], [0.025, 0.02, 0.03])))
        out += hook(*P(0.06, 0.31)) + hook(*P(0.91, 0.27))
        x, y = P(0.92, 0.74)  # 黑色彈簧夾（頭紅）
        out += [("kuaRight_black", box([x, y, 0.045], [0.08, 0.2, 0.04])), ("kuaRight_red", box([x, y + 0.1, 0.05], [0.04, 0.03, 0.03]))]

    def _b2(self, out, P):
        x, y = P(0.12, 0.44)  # 紅色美工刀（大）
        out += [("kuaRight_red", box([x, y, 0.04], [0.06, 0.28, 0.025])), ("kuaRight_steel", box([x + 0.012, y + 0.02, 0.054], [0.02, 0.2, 0.004]))]
        x, y = P(0.31, 0.36)  # 貼著的 A4 紙
        out.append(("kuaRight_paper", box([x, y, 0.028], [0.21, 0.297, 0.002])))
        x, y = P(0.48, 0.27)  # 黑色大彈簧夾
        out += [("kuaRight_black", box([x, y, 0.05], [0.12, 0.2, 0.05])), ("kuaRight_black", box([x, y - 0.12, 0.05], [0.06, 0.1, 0.04])),
                ("kuaRight_red", cylinder([x, y + 0.1, 0.05], [x, y + 0.13, 0.05], 0.02, 8))]
        x, y = P(0.66, 0.25)  # 黑色剝線器座＋兩根木頭掛釘
        out.append(("kuaRight_black", box([x, y, 0.04], [0.09, 0.05, 0.03])))
        for dx in (-0.025, 0.025):
            out.append(("kuaRight_wood", cylinder([x + dx, y - 0.03, 0.03], [x + dx, y - 0.03, 0.08], 0.01, 8)))
        out += hook(*P(0.56, 0.55))
        out += plier(*P(0.84, 0.12), 0.15, 0.0, "kuaRight_teal", spread=0.22)  # 藍綠色剝線鉗
        out += plier(*P(0.98, -0.02), 0.24, 0.0, "kuaRight_green", spread=0.16, head="kuaRight_black")  # 綠色壓接鉗

    def _b3(self, out, P):
        x, y = P(0.04, 0.27)  # 黃色角度尺夾
        out += [("kuaRight_yellow", rot_z(box([x, y, 0.04], [0.025, 0.16, 0.012]), 0.6, [x, y, 0.04])),
                ("kuaRight_yellow", box([x + 0.03, y - 0.02, 0.04], [0.07, 0.07, 0.012]))]
        x0, y = P(0.07, 0.12)  # 淡藍色長管（掛在最上排）
        x1, _ = P(0.32, 0.12)
        out += [("kuaRight_lightblue", cylinder([x0, y, 0.06], [x1, y, 0.06], 0.03, 14)), ("kuaRight_white", cylinder([x0 - 0.03, y, 0.06], [x0, y, 0.06], 0.02, 10))]
        out.append(("kuaRight_red", box([*P(0.2, 0.38), 0.035], [0.07, 0.17, 0.012])))  # 紅白包裝
        out.append(("kuaRight_paper", box([*P(0.2, 0.38), 0.042], [0.04, 0.1, 0.004])))
        out += plier(*P(0.17, 0.6), 0.2, 1.45, "kuaRight_yellow", spread=0.1)  # 黃色剝線鉗（橫掛，頭在左、柄往右）
        out.append(("kuaRight_gray", box([*P(0.47, 0.32), 0.04], [0.07, 0.11, 0.02])))  # 黑色吊卡包裝
        out.append(("kuaRight_yellow", box([*P(0.5, 0.6), 0.04], [0.07, 0.1, 0.02])))  # 起子組
        out.append(("kuaRight_black", box([*P(0.5, 0.6), 0.052], [0.05, 0.07, 0.004])))
        out.append(("kuaRight_gray", box([*P(0.67, 0.3), 0.04], [0.08, 0.13, 0.02])))  # 透明吊卡
        out.append(("kuaRight_blue", box([*P(0.9, 0.25), 0.04], [0.06, 0.17, 0.02])))  # 藍色包裝
        out.append(("kuaRight_teal", box([*P(0.75, 0.85), 0.045], [0.07, 0.15, 0.03])))  # 藍色測試器盒
        # 線鋸：銀色ㄇ字框＋木柄
        xa, ya = P(0.8, 0.5)
        xb, yb = P(1.02, 0.85)
        for p, q in (([xa, ya, 0.04], [xb, ya, 0.04]), ([xb, ya, 0.04], [xb, yb, 0.04]), ([xa, ya, 0.04], [xa, yb, 0.04])):
            out.append(("kuaRight_steel", cylinder(p, q, 0.005, 6)))
        out.append(("kuaRight_wood", cylinder([xa, yb, 0.04], [xa, yb - 0.1, 0.04], 0.013, 8)))

    def _b4(self, out, P):
        rings = [(0.06, 0.02, "kuaRight_black"), (0.13, 0.022, "kuaRight_paper"), (0.2, 0.025, "kuaRight_paper"), (0.3, 0.042, "kuaRight_cardboard"),
                 (0.42, 0.045, "kuaRight_paper"), (0.54, 0.045, "kuaRight_paper"), (0.66, 0.045, "kuaRight_clear")]
        for fx, r, m in rings:  # 最上排的膠帶捲
            x, y = P(fx, 0.2)
            out += ring(x, y, r, m)
        for i, fx in enumerate((0.84, 0.88, 0.92)):  # 右上紅色起子
            out.append(("kuaRight_red", box([*P(fx, 0.22), 0.04], [0.018, 0.11, 0.018])))
        for i, (fx, a) in enumerate(((0.97, -0.5), (1.0, -0.7), (1.02, -0.9))):  # 往右散開的彩色起子
            x, y = P(fx, 0.2)
            out.append((("kuaRight_blue", "kuaRight_yellow", "kuaRight_red")[i], rot_z(box([x, y, 0.04], [0.014, 0.13, 0.014]), a, [x - 0.04, y, 0.04])))
        out += plier(*P(0.45, 0.35), 0.15, 0.0, "kuaRight_blue")
        out += plier(*P(0.57, 0.35), 0.14, 0.0, "kuaRight_black")
        for fx in (0.12, 0.2, 0.28, 0.36, 0.44):  # 一排黃柄鉗子
            out += plier(*P(fx, 0.62), 0.19, 0.0, "kuaRight_yellow", spread=0.17)
        out += plier(*P(0.6, 0.64), 0.17, 0.0, "kuaRight_orange", spread=0.2)
        x, y = P(0.71, 0.68)  # 剪刀
        out += [("kuaRight_steel", box([x, y, 0.04], [0.02, 0.1, 0.008])), ("kuaRight_blue", ring(x - 0.02, y - 0.08, 0.025, "kuaRight_blue")[0][1]),
                ("kuaRight_blue", ring(x + 0.02, y - 0.08, 0.025, "kuaRight_blue")[0][1])]
        out += plier(*P(0.97, 0.64), 0.16, 0.0, "kuaRight_black")
        out.append(("kuaRight_steel", box([*P(0.02, 0.8), 0.04], [0.03, 0.12, 0.01])))  # 左下 L 形掛架
        out.append(("kuaRight_paper", box([*P(0.04, 0.32), 0.045], [0.045, 0.08, 0.04])))  # 左上白盒
        out.append(("kuaRight_green", box([*P(0.9, 0.8), 0.04], [0.07, 0.05, 0.03])))
