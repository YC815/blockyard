"""公民素養坊：課桌（黑框培訓桌、白框翻板桌、收折靠牆的白框翻板桌）與橘色塑膠椅（單張、疊起來的一落）。
原點在物件正下方地面、正面朝 +z、單位公尺。桌子的 +z 是坐人那側（椅子那側），前擋板在 -z 側。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def _caster(x: float, z: float, mat: str) -> list[Part]:
    """腳輪：一顆橫躺的小輪子＋輪架。"""
    return [(mat, cylinder([x - 0.012, 0.025, z], [x + 0.012, 0.025, z], 0.025, 10)),
            (mat, box([x, 0.058, z], [0.03, 0.02, 0.03]))]


@dataclass
class GmDeskBlack:
    """黑框培訓桌：淺木紋長條桌面、桌面下灰色前擋板（一排小孔）、黑色書網，兩端各一支直柱＋一支往坐人那側彎的 J 形腳，腳底黑色輪子（照片 #684、#1164、#3780、#2964）。
    照片反投影量桌面 1.52×0.47 m（#684），掃描量桌高 0.74–0.76 m。正面（+z）是坐人那側，前擋板在 -z。"""

    length: float = 1.50
    depth: float = 0.45
    height: float = 0.75
    top_t: float = 0.025

    def parts(self) -> list[Part]:
        L, d, h, t = self.length, self.depth, self.height, self.top_t
        out: list[Part] = [("gmDesk_top", box([0, h - t / 2, 0], [L, t, d]))]
        under = h - t
        # 前擋板：-z 側，比桌面短一點、往內縮 3 cm
        out.append(("gmDesk_panel", box([0, under - 0.19, -d / 2 + 0.035], [L - 0.22, 0.34, 0.012])))
        # 桌面下：兩端橫檔、擋板側一根長樑、書網（黑色細格）
        for sx in (-1, 1):
            out.append(("black_metal", box([sx * (L / 2 - 0.08), under - 0.02, 0], [0.03, 0.04, d - 0.06])))
        out.append(("black_metal", box([0, under - 0.03, -d / 2 + 0.07], [L - 0.16, 0.035, 0.025])))
        for k in range(4):  # 書網：幾根沿長邊的細桿
            z = -d / 2 + 0.12 + k * 0.07
            out.append(("black_metal", cylinder([-(L / 2 - 0.1), under - 0.09, z], [L / 2 - 0.1, under - 0.09, z], 0.004, 6)))
        out.append(("black_metal", box([0, under - 0.06, -d / 2 + 0.33], [L - 0.2, 0.06, 0.008])))
        for sx in (-1, 1):
            x = sx * (L / 2 - 0.08)
            # 直柱：擋板側，直下到地
            zp = -d / 2 + 0.08
            out.append(("black_metal", box([x, (under + 0.07) / 2, zp], [0.035, under - 0.07, 0.035])))
            out += [(m, g) for m, g in _caster(x, zp, "black_metal")]
            # J 形腳：從桌面下擋板側斜下去，到地面附近往坐人那側勾出去
            a = np.array([x, under - 0.03, -d / 2 + 0.13])
            b = np.array([x, 0.22, 0.0])
            c = np.array([x, 0.09, d / 2 - 0.08])
            out.append(("black_metal", cylinder(a, b, 0.017, 10)))
            out.append(("black_metal", cylinder(b, c, 0.017, 10)))
            out += [(m, g) for m, g in _caster(x, d / 2 - 0.06, "black_metal")]
        return out


@dataclass
class GmDeskWhite:
    """白框翻板桌：淺木紋桌面（比黑框的寬、長），白色方管 T 形腳（中間一支直柱、底下一根長腳座兩端帶輪子），桌面下白色前擋板與白色翻板連桿；腳座還包著氣泡紙（照片 #1740、#2028、#2250、#4536）。
    掃描量桌面 1.77×0.58 m、桌高約 0.75 m。正面（+z）是坐人那側，前擋板在 -z。"""

    length: float = 1.80
    depth: float = 0.60
    height: float = 0.75
    top_t: float = 0.025

    def parts(self) -> list[Part]:
        L, d, h, t = self.length, self.depth, self.height, self.top_t
        under = h - t
        out: list[Part] = [("gmDesk_top", box([0, h - t / 2, 0], [L, t, d]))]
        out.append(("gmDesk_whitePanel", box([0, under - 0.2, -d / 2 + 0.06], [L - 0.2, 0.32, 0.01])))
        out.append(("gmDesk_white", box([0, under - 0.025, -d / 2 + 0.1], [L - 0.14, 0.03, 0.03])))  # 擋板側橫樑
        for sx in (-1, 1):
            x = sx * (L / 2 - 0.07)
            out.append(("gmDesk_white", box([x, under - 0.02, 0], [0.04, 0.04, d - 0.08])))  # 端頭橫檔
            out.append(("gmDesk_white", box([x, (under + 0.08) / 2, -0.03], [0.05, under - 0.08, 0.05])))  # 直柱
            out.append(("gmDesk_white", box([x, 0.07, 0], [0.05, 0.04, d - 0.04])))  # 腳座
            out.append(("gmDesk_wrap", box([x, 0.07, 0], [0.07, 0.07, 0.18])))  # 氣泡紙
            for z in (-d / 2 + 0.04, d / 2 - 0.04):
                out += [(m, g) for m, g in _caster(x, z, "black_metal")]
            # 翻板連桿：從桌面下斜到柱子中段
            out.append(("gmDesk_white", cylinder([x * 0.8, under - 0.04, d / 2 - 0.08], [x, 0.35, -0.03], 0.01, 6)))
        return out


@dataclass
class GmDeskFoldedStack:
    """收折靠牆的白框翻板桌（一排好幾張套在一起）：桌面翻成直立、灰色桌底朝外、木紋封邊，白色直柱與帶輪腳座，白色擋板與橫桿（照片 #2250、#2232、#4560、#1740）。
    掃描量直立桌面頂約 1.3 m、整排沿牆約 1.7 m。每張桌子的桌面在 -z 側一點、腳座往前後伸；count 張沿 +z 依序套疊（step）。"""

    length: float = 1.75
    depth: float = 0.60
    count: int = 4
    step: float = 0.08
    lean: float = 0.15  # 直立桌面往牆那側（-z）靠的角度（弧度；掃描正視圖上緣比下緣往牆多 0.2 m）

    def parts(self) -> list[Part]:
        L, d, n = self.length, self.depth, self.count
        out: list[Part] = []
        z0 = -(n - 1) * self.step / 2
        for k in range(n):
            zc = z0 + k * self.step
            # 直立桌面：底緣在 0.70 m、往上 depth；繞 x 軸往後仰
            board = box([0, d / 2, 0], [L, d, 0.025])
            T = trimesh.transformations.rotation_matrix(-self.lean, [1, 0, 0])
            T[:3, 3] = [0, 0.70, zc - 0.03]
            board.apply_transform(T)
            out.append(("gmDesk_under", board))
            edge = box([0, d, 0], [L + 0.004, 0.02, 0.028])  # 上緣木紋封邊
            edge.apply_transform(T)
            out.append(("gmDesk_top", edge))
            for yy in (0.06, d - 0.08):  # 桌面底下的白色框：沿長邊兩根橫桿（翻起來後朝外）
                rail = box([0, yy, 0.03], [L - 0.06, 0.035, 0.03])
                rail.apply_transform(T)
                out.append(("gmDesk_white", rail))
            for sx in (-1, 1):  # 兩端白色鉸鍊座（帶黑色把手）
                br = box([sx * (L / 2 - 0.1), 0.12, 0.04], [0.05, 0.22, 0.05])
                br.apply_transform(T)
                out.append(("gmDesk_white", br))
                knob = cylinder([sx * (L / 2 - 0.1), 0.05, 0.065], [sx * (L / 2 - 0.1), 0.0, 0.14], 0.008, 6)
                knob.apply_transform(T)
                out.append(("black_metal", knob))
            out.append(("gmDesk_white", box([0, 0.72, zc + 0.02], [L - 0.14, 0.03, 0.03])))  # 橫桿
            out.append(("gmDesk_whitePanel", box([0, 0.5, zc + 0.03], [L - 0.2, 0.3, 0.01])))
            for sx in (-1, 1):
                x = sx * (L / 2 - 0.07 - k * 0.012)
                out.append(("gmDesk_white", box([x, 0.4, zc], [0.05, 0.64, 0.05])))
                out.append(("gmDesk_white", box([x, 0.07, zc + 0.08], [0.05, 0.04, d - 0.1])))
                out.append(("gmDesk_wrap", box([x, 0.07, zc], [0.07, 0.07, 0.18])))
                for z in (zc + 0.08 - (d - 0.14) / 2, zc + 0.08 + (d - 0.14) / 2):
                    out += [(m, g) for m, g in _caster(x, z, "black_metal")]
        return out


def _chair(y: float, dz: float, hole: bool = True) -> list[Part]:
    """一張橘色塑膠殼椅（座面抬高 y、往後移 dz）：殼＝座面（後段中間一個長條孔）＋略往後仰、左右微包的椅背，銀色鋼管腳：前柱、地上滑軌、後柱。"""
    sh, w, dd = 0.455, 0.47, 0.45
    out: list[Part] = []
    out.append(("gmChair_shell", box([0, sh - 0.015 + y, 0.02 + dz], [w, 0.03, dd - 0.04])))
    out.append(("gmChair_shell", box([0, sh - 0.03 + y, dd / 2 - 0.02 + dz], [w - 0.02, 0.04, 0.04])))  # 座面前緣往下捲
    out.append(("gmChair_shell", box([0, sh + 0.02 + y, -dd / 2 + 0.03 + dz], [w - 0.02, 0.06, 0.05])))  # 座面接椅背的彎角
    if hole:  # 座面後段的提把長孔（照片 #2628、#1740）
        out.append(("gmChair_hole", box([0, sh + 0.001 + y, -dd / 2 + 0.11 + dz], [0.11, 0.002, 0.025])))
    # 椅背：三片，中間往後仰、兩側再往前包一點
    for k in (-1, 0, 1):
        pw = w / 3 + 0.005
        panel = box([0, 0, 0], [pw, 0.34, 0.025])
        T = trimesh.transformations.rotation_matrix(-0.2, [1, 0, 0])
        T = trimesh.transformations.rotation_matrix(-k * 0.3, [0, 1, 0]) @ T
        T[:3, 3] = [k * w / 3 * 0.98, sh + 0.21 + y, -dd / 2 + dz + abs(k) * 0.025]
        panel.apply_transform(T)
        out.append(("gmChair_shell", panel))
    for sx in (-1, 1):
        x = sx * (w / 2 - 0.035)
        f_top = np.array([x, sh - 0.03 + y, dd / 2 - 0.06 + dz])
        f_bot = np.array([x + sx * 0.01, 0.012 + y * 0.15, dd / 2 - 0.04 + dz])
        b_top = np.array([x, sh - 0.03 + y, -dd / 2 + 0.08 + dz])
        b_bot = np.array([x + sx * 0.02, 0.012 + y * 0.15, -dd / 2 - 0.02 + dz])
        out.append(("gmChair_leg", cylinder(f_top, f_bot, 0.0095, 8)))
        out.append(("gmChair_leg", cylinder(b_top, b_bot, 0.0095, 8)))
        out.append(("gmChair_leg", cylinder(f_bot, b_bot, 0.0095, 8)))  # 地上滑軌
        out.append(("gmChair_leg", cylinder(f_top, b_top, 0.008, 8)))  # 座面下側桿
    return out


@dataclass
class GmChairOrange:
    """橘色塑膠椅：一體成形的橘色殼（座面＋略往後仰的椅背、椅背上緣提把孔），銀色鋼管腳（前柱、後柱、地上滑軌），可堆疊（照片 #1164、#2628、#3036、#684）。
    座高約 0.45 m、椅背頂約 0.82 m（掃描）。正面（坐的人面向）朝 +z。"""

    def parts(self) -> list[Part]:
        return _chair(0.0, 0.0)


@dataclass
class GmChairStack:
    """疊起來的橘色塑膠椅（一落 count 張，每張往上 4.5 cm、往後 1.5 cm），靠牆放（照片 #2628、#2796、#4560）。
    掃描量一落頂端座面約 0.63 m、椅背頂約 1.0 m，推得一落 5 張。正面朝 +z。"""

    count: int = 5

    def parts(self) -> list[Part]:
        out: list[Part] = []
        for k in range(self.count):
            out += _chair(k * 0.045, -k * 0.015, hole=k == self.count - 1)
        return out
