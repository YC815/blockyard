"""跨域小空間（跨域教室旁的窄長茶水／儲藏間）裡的東西：不鏽鋼水槽檯面、乾燥玻璃門櫃、抽氣式藥品櫃、黑色角鋼層架、木桌、
掃把畚箕、藍色垃圾袋、紙箱、滅火器、吸塵器、門、逃生指示燈。
原點在物件正下方地面、正面朝 +z、單位公尺。材質名都用 small_ 開頭（顏色寫在片段的 colors）。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def bx(x0, x1, y0, y1, z0, z1) -> trimesh.Trimesh:
    """用範圍寫的長方體。"""
    return box([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], [x1 - x0, y1 - y0, z1 - z0])


def vcyl(x, z, y0, y1, r, n=16) -> trimesh.Trimesh:
    return cylinder([x, y0, z], [x, y1, z], r, n)


def ellipsoid(c, r) -> trimesh.Trimesh:
    m = trimesh.creation.icosphere(2, radius=1.0)
    m.apply_scale(r)
    m.apply_translation(c)
    return m


def polyline(mat, pts, r, n=8) -> list[Part]:
    """一串點連成的管子（每段一支圓柱，接點補小球）。"""
    out: list[Part] = []
    for a, b in zip(pts[:-1], pts[1:]):
        out.append((mat, cylinder(a, b, r, n)))
    for p in pts[1:-1]:
        out.append((mat, trimesh.creation.icosphere(1, radius=r).apply_translation(p)))
    return out


def shell(x0, x1, y0, y1, z0, z1, t, side, body, front_open=True) -> list[Part]:
    """空心櫃體：左右側板（side 材質）、頂板、底板、背板（body 材質），正面開口。"""
    return [
        (side, bx(x0, x0 + t, y0, y1, z0, z1)), (side, bx(x1 - t, x1, y0, y1, z0, z1)),
        (body, bx(x0, x1, y1 - t, y1, z0, z1)), (body, bx(x0, x1, y0, y0 + t, z0, z1)),
        (body, bx(x0, x1, y0, y1, z0, z0 + t)),
    ]


def framed_window(mat, x0, x1, y0, y1, z0, z1, m_l, m_r, m_b, m_t, glass="glass") -> list[Part]:
    """門板＝四邊框（mat）圍一片玻璃：m_l/m_r/m_b/m_t 是左右下上框寬。"""
    zg = (z0 + z1) / 2
    return [
        (mat, bx(x0, x0 + m_l, y0, y1, z0, z1)), (mat, bx(x1 - m_r, x1, y0, y1, z0, z1)),
        (mat, bx(x0 + m_l, x1 - m_r, y0, y0 + m_b, z0, z1)), (mat, bx(x0 + m_l, x1 - m_r, y1 - m_t, y1, z0, z1)),
        (glass, bx(x0 + m_l, x1 - m_r, y0 + m_b, y1 - m_t, zg - 0.003, zg + 0.003)),
    ]


# ---------------------------------------------------------------- 水槽檯面


@dataclass
class SmallSink:
    """不鏽鋼水槽檯面（照片 #420、#564、#1436、#5186、#1944）：深灰木紋下櫃（四扇門、門上緣小名牌）、底部黑色踢腳；
    檯面前緣一道黑色圓邊、後面一條黑色置物檯；中間一整條長的不鏽鋼水槽（槽底低 18 cm、兩個排水孔）。
    後檯上兩支鵝頸水龍頭、一支短龍頭、一支放倒的彈簧龍頭，和一排瓶瓶罐罐（藍色鐵罐、白色洗瓶、噴罐、洗手乳、
    蛋白粉盒、礦泉水、橘蓋罐）；前緣搭一條綠色抹布、龍頭旁一條咖啡色抹布。沿 x 長 length，靠牆側 −z。"""

    length: float = 2.36
    depth: float = 0.73
    height: float = 0.86
    basin_y: float = 0.68  # 槽底
    rim: float = 0.08  # 前緣黑邊深
    ledge: float = 0.11  # 後面黑色置物檯深
    items: bool = True

    def parts(self) -> list[Part]:
        L, D, H = self.length, self.depth, self.height
        x0, x1, zb, zf = -L / 2, L / 2, -D / 2, D / 2
        out: list[Part] = []
        # 下櫃＋踢腳
        out.append(("small_sink_wood", bx(x0, x1, 0.08, H - 0.06, zb, zf - 0.03)))
        out.append(("small_black", bx(x0, x1, 0.0, 0.08, zb, zf - 0.08)))
        for k in range(1, 4):  # 門縫
            x = x0 + k * L / 4
            out.append(("small_seam", bx(x - 0.003, x + 0.003, 0.09, H - 0.07, zf - 0.03, zf - 0.027)))
        for k in range(4):  # 門上緣的小名牌
            x = x0 + (k + 0.5) * L / 4
            out.append(("small_tag", bx(x - 0.03, x + 0.03, H - 0.13, H - 0.10, zf - 0.03, zf - 0.025)))
        # 檯面：前緣黑邊（往前凸 1 cm）、後檯、兩端
        out.append(("small_black", bx(x0, x1, H - 0.07, H, zf - self.rim, zf + 0.01)))
        out.append(("small_black", bx(x0, x1, H - 0.06, H, zb, zb + self.ledge)))
        for xa, xb in ((x0, x0 + 0.04), (x1 - 0.04, x1)):
            out.append(("small_black", bx(xa, xb, H - 0.06, H, zb, zf)))
        # 不鏽鋼水槽：槽底＋四面內壁，前緣下面露一條鋼邊
        ix0, ix1, iz0, iz1 = x0 + 0.04, x1 - 0.04, zb + self.ledge, zf - self.rim
        by = self.basin_y
        out.append(("small_steel", bx(ix0, ix1, by - 0.01, by, iz0, iz1)))
        out.append(("small_steel", bx(ix0, ix1, by, H - 0.005, iz1 - 0.008, iz1)))
        out.append(("small_steel", bx(ix0, ix1, by, H - 0.005, iz0, iz0 + 0.008)))
        for xa in (ix0, ix1 - 0.008):
            out.append(("small_steel", bx(xa, xa + 0.008, by, H - 0.005, iz0, iz1)))
        out.append(("small_steel", bx(x0, x1, H - 0.085, H - 0.07, zf - 0.005, zf + 0.012)))
        for x in (0.30, -0.55):  # 排水孔
            out.append(("small_drain", vcyl(x, (iz0 + iz1) / 2, by, by + 0.004, 0.045, 20)))
        zl = zb + self.ledge / 2  # 後檯中線
        out += self._gooseneck(0.70, zl - 0.01) + self._gooseneck(0.25, zl - 0.01)
        # 短龍頭（直的、有把手）
        out.append(("small_faucet", vcyl(0.52, zl, H, H + 0.16, 0.014)))
        out.append(("small_faucet", cylinder([0.52, H + 0.15, zl], [0.52, H + 0.12, zl + 0.10], 0.008, 8)))
        out.append(("small_faucet", cylinder([0.52, H + 0.10, zl], [0.56, H + 0.17, zl], 0.005, 6)))
        # 放倒的彈簧龍頭：從後檯斜插進槽裡
        out.append(("small_faucet", vcyl(-0.30, zl, H, H + 0.05, 0.025)))
        out += polyline("small_faucet", [np.array(p) for p in ([-0.30, H + 0.05, zl], [-0.36, H + 0.20, zl + 0.02], [-0.42, H + 0.12, zl + 0.10], [-0.40, H - 0.05, zl + 0.16])], 0.014)
        out.append(("small_faucet", cylinder([-0.40, H - 0.03, zl + 0.15], [-0.40, H - 0.10, zl + 0.18], 0.022, 12)))
        if self.items:
            out += self._items(zl)
        return out

    def _gooseneck(self, x, z) -> list[Part]:
        """鵝頸龍頭：底座、直管升 0.33 m、往前彎 180°、下垂一段、圓柱出水頭。"""
        H = self.height
        out: list[Part] = [("small_faucet", vcyl(x, z, H, H + 0.06, 0.026))]
        top, r = H + 0.40, 0.11
        pts = [np.array([x, H + 0.06, z]), np.array([x, top, z])]
        for t in np.linspace(0, np.pi, 9)[1:]:
            pts.append(np.array([x, top + r * np.sin(t), z + r - r * np.cos(t)]))
        pts.append(np.array([x, top - 0.05, z + 2 * r]))
        out += polyline("small_faucet", pts, 0.012)
        out.append(("small_faucet", cylinder([x, top - 0.04, z + 2 * r], [x, top - 0.12, z + 2 * r], 0.022, 14)))
        return out

    def _items(self, zl) -> list[Part]:
        H = self.height
        out: list[Part] = []
        # 藍色鐵罐、上面的白杯
        out.append(("small_tin_blue", bx(-0.80, -0.64, H, H + 0.17, zl - 0.05, zl + 0.07)))
        out.append(("small_white", vcyl(-0.74, zl, H + 0.17, H + 0.27, 0.04)))
        for x in (-0.58, -0.50):  # 白色洗瓶
            out.append(("small_bottle_white", vcyl(x, zl, H, H + 0.18, 0.035)))
            out.append(("small_bottle_white", cylinder([x, H + 0.18, zl], [x, H + 0.24, zl], 0.008, 6)))
        out.append(("small_spray", vcyl(-0.40, zl, H, H + 0.22, 0.03)))  # 噴罐
        out.append(("small_black", vcyl(-0.40, zl, H + 0.22, H + 0.25, 0.02)))
        out.append(("small_bottle_white", bx(-0.21, -0.11, H, H + 0.20, zl - 0.035, zl + 0.035)))  # 洗手乳
        out.append(("small_green_label", bx(-0.205, -0.115, H + 0.04, H + 0.13, zl + 0.035, zl + 0.037)))
        out.append(("small_bottle_white", vcyl(-0.16, zl, H + 0.20, H + 0.26, 0.012)))
        out.append(("small_bottle_white", bx(-0.16, -0.10, H + 0.255, H + 0.265, zl - 0.006, zl + 0.03)))
        out.append(("small_bottle_clear", vcyl(-0.02, zl, H, H + 0.19, 0.035)))  # 透明洗瓶
        out.append(("small_bottle_clear", vcyl(0.08, zl, H, H + 0.10, 0.03)))  # 插棉棒的玻璃罐
        for dx in (-0.01, 0.0, 0.012):
            out.append(("small_white", cylinder([0.08 + dx, H + 0.05, zl], [0.08 + dx * 3, H + 0.25, zl + 0.01], 0.002, 4)))
        out.append(("small_carton", bx(0.12, 0.21, H, H + 0.12, zl - 0.045, zl + 0.045)))  # 蛋白粉盒
        out.append(("small_bottle_clear", vcyl(0.40, zl, H, H + 0.20, 0.032)))  # 礦泉水
        out.append(("small_cap_green", vcyl(0.40, zl, H + 0.20, H + 0.23, 0.014)))
        out.append(("small_white", vcyl(0.83, zl, H, H + 0.11, 0.055)))  # 橘蓋罐
        out.append(("small_cap_orange", vcyl(0.83, zl, H + 0.11, H + 0.13, 0.057)))
        out.append(("small_towel_brown", bx(0.88, 1.06, H, H + 0.06, zl - 0.04, zl + 0.05)))
        # 綠色抹布搭在前緣
        zf = self.depth / 2
        out.append(("small_towel_green", bx(0.30, 0.52, H, H + 0.006, zf - 0.12, zf + 0.012)))
        out.append(("small_towel_green", bx(0.33, 0.50, H - 0.10, H + 0.006, zf + 0.012, zf + 0.018)))
        return out


# ---------------------------------------------------------------- 乾燥玻璃門櫃


@dataclass
class SmallDryCabinet:
    """米色雙層玻璃門乾燥櫃（照片 #3600、#3684、#3706）：上下兩座疊起來，每座兩扇玻璃門（大玻璃窗、米色門框）、
    門縫兩側一對白色直把手；上座把手下有鑰匙孔、上緣左邊一塊灰色控制面板（按鍵、黃色貼紙）。
    下面四個黑色調整腳。櫃裡上座有層板、紙箱、白色機器；下座左邊紙箱、右邊一支白色 Vixen 望遠鏡筒。頂上堆兩個紙箱。"""

    width: float = 1.22
    depth: float = 0.50
    split: float = 0.83  # 下座頂
    height: float = 1.96
    foot: float = 0.06
    top_boxes: bool = True

    def parts(self) -> list[Part]:
        W, D, Hh, s, f = self.width, self.depth, self.height, self.split, self.foot
        x0, x1, zb, zf = -W / 2, W / 2, -D / 2, D / 2
        out: list[Part] = []
        for sx in (-1, 1):
            for sz in (-1, 1):
                out.append(("small_black", vcyl(sx * (W / 2 - 0.06), sz * (D / 2 - 0.06), 0.0, f, 0.025, 10)))
        units = [(f, s - 0.005), (s + 0.005, Hh)]
        for ui, (y0, y1) in enumerate(units):
            out += shell(x0, x1, y0, y1, zb, zf - 0.025, 0.02, "small_dry_body", "small_dry_body")
            top_band = 0.09 if ui == 1 else 0.0
            dy0, dy1 = y0 + 0.01, y1 - top_band - 0.01
            if top_band:  # 上座頂上一條橫帶＋控制面板
                out.append(("small_dry_body", bx(x0, x1, y1 - top_band, y1, zf - 0.025, zf)))
                out.append(("small_dry_panel", bx(x0 + 0.03, x0 + 0.40, y1 - 0.075, y1 - 0.02, zf, zf + 0.004)))
                for k in range(6):
                    xx = x0 + 0.12 + k * 0.042
                    out.append(("small_white", bx(xx, xx + 0.028, y1 - 0.06, y1 - 0.04, zf + 0.004, zf + 0.008)))
                out.append(("small_yellow", bx(x0 + 0.43, x0 + 0.49, y1 - 0.075, y1 - 0.035, zf, zf + 0.003)))
            mb, mt = (0.10, 0.08) if ui == 0 else (0.12, 0.07)
            for sx in (-1, 1):  # 兩扇門：門縫在中間
                xa, xb = (x0 + 0.005, -0.004) if sx < 0 else (0.004, x1 - 0.005)
                ml, mr = (0.07, 0.10) if sx < 0 else (0.10, 0.07)
                out += framed_window("small_dry_body", xa, xb, dy0, dy1, zf - 0.025, zf, ml, mr, mb, mt)
                hx = sx * 0.055
                hy0, hy1 = (dy1 - 0.20, dy1 - 0.06) if ui == 0 else (y0 + 0.50, y0 + 0.66)
                out.append(("small_handle", vcyl(hx, zf + 0.03, hy0, hy1, 0.008, 8)))
                for hy in (hy0 + 0.01, hy1 - 0.01):
                    out.append(("small_handle", cylinder([hx, hy, zf], [hx, hy, zf + 0.03], 0.006, 6)))
                if ui == 1:
                    out.append(("small_chrome", cylinder([hx, y0 + 0.44, zf], [hx, y0 + 0.44, zf + 0.008], 0.012, 12)))
            out.append(("small_seam", bx(-0.004, 0.004, dy0, dy1, zf - 0.024, zf - 0.02)))
        # 上座裡的層板與東西
        out.append(("small_dry_body", bx(x0 + 0.02, x1 - 0.02, 1.39, 1.41, zb + 0.02, zf - 0.04)))
        out.append(("small_cardboard", bx(x0 + 0.06, x0 + 0.45, s + 0.03, s + 0.30, zb + 0.05, zf - 0.08)))
        out.append(("small_cardboard", bx(x0 + 0.08, x0 + 0.40, 1.41, 1.70, zb + 0.06, zf - 0.10)))
        out.append(("small_white", bx(0.10, 0.45, 1.41, 1.62, zb + 0.06, zf - 0.10)))
        out.append(("small_tin_blue", bx(0.12, 0.42, s + 0.03, s + 0.20, zb + 0.06, zf - 0.12)))
        # 下座：左邊紙箱、右邊 Vixen 望遠鏡筒
        out.append(("small_cardboard", bx(x0 + 0.06, x0 + 0.42, f + 0.03, f + 0.35, zb + 0.05, zf - 0.08)))
        out.append(("small_white", cylinder([x0 + 0.38, f + 0.16, 0.0], [x1 - 0.06, f + 0.16, 0.0], 0.065, 20)))
        out.append(("small_cardboard", bx(0.05, x1 - 0.05, f + 0.03, f + 0.42, zb + 0.03, zb + 0.15)))
        if self.top_boxes:
            out.append(("small_cardboard", bx(x0 + 0.02, -0.04, Hh, Hh + 0.34, zb + 0.03, zf - 0.06)))
            out.append(("small_cardboard", bx(-0.02, x1 - 0.06, Hh, Hh + 0.38, zb + 0.02, zf - 0.08)))
        return out


# ---------------------------------------------------------------- 藥品櫃


@dataclass
class SmallChemCabinet:
    """抽氣式防震多功能藥品櫃（照片 #3924、#4000、#564、#3706、#4600、#4200）：白色櫃體、淺藍色側板與踢腳；
    兩扇高玻璃門（白框），門縫中間一對藍色內凹把手、下面藍色鎖座，門外側上下各一個藍色 D 形鉸鏈蓋；
    門上方一條實心頂帶，貼紅色品名牌。櫃裡白色層板（有齒狀隔條）、下面一排小玻璃抽屜、瓶罐。
    頂上一支灰色 PVC 抽氣管往上再轉橫，旁邊橫放一條白色泡棉管。"""

    width: float = 1.11
    depth: float = 0.62
    height: float = 2.00
    door_top: float = 1.68
    pipe: bool = True

    def parts(self) -> list[Part]:
        W, D, H, dt = self.width, self.depth, self.height, self.door_top
        x0, x1, zb, zf = -W / 2, W / 2, -D / 2, D / 2
        out: list[Part] = shell(x0, x1, 0.0, H, zb, zf, 0.03, "small_chem_side", "small_chem_body")
        out.append(("small_chem_side", bx(x0 + 0.03, x1 - 0.03, 0.0, 0.10, zb + 0.03, zf - 0.03)))  # 淺藍踢腳
        out.append(("small_chem_body", bx(x0 + 0.03, x1 - 0.03, dt, H, zf - 0.03, zf)))  # 頂帶
        out.append(("small_red_label", bx(0.0, 0.34, 1.74, 1.87, zf, zf + 0.004)))
        out.append(("small_white", bx(0.03, 0.31, 1.79, 1.82, zf + 0.004, zf + 0.006)))
        # 櫃內：層板＋齒狀隔條、底下一排小抽屜、瓶罐
        for y in (0.42, 0.82, 1.22):
            out.append(("small_chem_body", bx(x0 + 0.03, x1 - 0.03, y - 0.015, y, zb + 0.03, zf - 0.06)))
            out.append(("small_chem_body", bx(x0 + 0.03, x1 - 0.03, y, y + 0.06, zf - 0.08, zf - 0.07)))
            for k in range(3):
                xx = x0 + (k + 1) * W / 4
                out.append(("small_chem_body", bx(xx - 0.005, xx + 0.005, y, y + 0.06, zb + 0.05, zf - 0.08)))
        for k in range(4):
            xa = x0 + 0.05 + k * (W - 0.10) / 4
            out.append(("small_drawer", bx(xa + 0.005, xa + (W - 0.10) / 4 - 0.005, 0.13, 0.36, zf - 0.10, zf - 0.07)))
            out.append(("small_chrome", bx(xa + 0.08, xa + 0.16, 0.31, 0.32, zf - 0.07, zf - 0.06)))
        for x, y, r, h, m in ((-0.40, 0.42, 0.05, 0.16, "small_bottle_white"), (-0.22, 0.42, 0.04, 0.12, "small_bottle_white"),
                              (0.25, 0.42, 0.06, 0.08, "small_orange"), (0.35, 0.82, 0.05, 0.18, "small_bottle_white"),
                              (-0.30, 0.82, 0.045, 0.10, "small_white"), (0.15, 1.22, 0.05, 0.14, "small_bottle_white"),
                              (-0.35, 1.22, 0.05, 0.09, "small_orange")):
            out.append((m, vcyl(x, -0.05, y, y + h, r)))
        # 兩扇玻璃門
        y0 = 0.10
        for sx in (-1, 1):
            xa, xb = (x0 + 0.03, -0.003) if sx < 0 else (0.003, x1 - 0.03)
            out += framed_window("small_chem_body", xa, xb, y0, dt - 0.005, zf - 0.03, zf, 0.07, 0.07, 0.10, 0.07)
            out.append(("small_chem_blue", bx(min(sx * 0.012, sx * 0.05), max(sx * 0.012, sx * 0.05), 0.97, 1.13, zf, zf + 0.022)))  # 內凹把手
            out.append(("small_chem_blue_dark", bx(min(sx * 0.02, sx * 0.042), max(sx * 0.02, sx * 0.042), 0.99, 1.11, zf + 0.022, zf + 0.024)))
            out.append(("small_chem_blue", bx(min(sx * 0.014, sx * 0.05), max(sx * 0.014, sx * 0.05), 0.87, 0.93, zf, zf + 0.018)))  # 鎖座
            out.append(("small_chrome", cylinder([sx * 0.032, 0.90, zf + 0.018], [sx * 0.032, 0.90, zf + 0.022], 0.008, 10)))
            xe = sx * (W / 2 - 0.035)
            for yh in (1.52, 0.30):  # D 形鉸鏈蓋：方塊＋半圓
                out.append(("small_chem_blue", bx(xe - 0.03, xe + 0.03, yh - 0.04, yh + 0.04, zf, zf + 0.025)))
                out.append(("small_chem_blue", cylinder([xe - sx * 0.03, yh, zf], [xe - sx * 0.03, yh, zf + 0.025], 0.04, 16)))
        if self.pipe:
            out.append(("small_pvc", vcyl(-0.15, -0.12, H, 2.40, 0.042)))
            out.append(("small_pvc", trimesh.creation.icosphere(1, radius=0.048).apply_translation([-0.15, 2.40, -0.12])))
            out.append(("small_pvc", cylinder([-0.15, 2.40, -0.12], [W / 2, 2.40, -0.12], 0.042, 16)))
            out.append(("small_foam", cylinder([x0 + 0.02, H + 0.10, 0.12], [x1 - 0.05, H + 0.10, 0.12], 0.10, 20)))
        return out


# ---------------------------------------------------------------- 黑色角鋼層架


@dataclass
class SmallRackShelf:
    """黑色角鋼層架（照片 #4908、#4850、#5186、#5000、#4750）：四支有孔的黑色角鋼柱、底下四個輪子，
    六層黑色層板（前緣露出淺色夾板邊）。由上而下：頂上黑毛巾＋黃色一大包紙巾、紅色塑膠籃一疊、紙杯與杯子、
    紫色小電扇、冰棒棍搭的木頭模型。正面朝 +z（窄邊 width 沿 x）。"""

    width: float = 0.48
    depth: float = 0.31
    levels: tuple = (0.14, 0.58, 0.96, 1.26, 1.58, 1.96)
    caster: float = 0.07
    items: bool = True

    def parts(self) -> list[Part]:
        W, D, c = self.width, self.depth, self.caster
        top = self.levels[-1]
        out: list[Part] = []
        for sx in (-1, 1):
            for sz in (-1, 1):
                x, z = sx * (W / 2 - 0.018), sz * (D / 2 - 0.018)
                out.append(("black_metal", bx(x - 0.018, x + 0.018, c, top + 0.01, z - 0.018, z + 0.018)))
                out.append(("small_black", vcyl(x, z, c - 0.015, c, 0.02, 8)))
                out.append(("small_wheel", cylinder([x - 0.012, 0.032, z], [x + 0.012, 0.032, z], 0.032, 12)))
                # 角鋼上的孔：正面一排深色長孔
                for y in np.arange(c + 0.06, top - 0.02, 0.07):
                    out.append(("small_hole", bx(x - 0.006, x + 0.006, y, y + 0.035, sz * (D / 2 + 0.0005) - 0.0005, sz * (D / 2 + 0.0005) + 0.0005)))
        for y in self.levels:
            out.append(("small_shelf_board", bx(-W / 2 + 0.02, W / 2 - 0.02, y - 0.018, y, -D / 2 + 0.02, D / 2 - 0.02)))
            out.append(("small_plywood", bx(-W / 2 + 0.036, W / 2 - 0.036, y - 0.016, y - 0.002, D / 2 - 0.022, D / 2 - 0.016)))
            for sz in (-1, 1):
                out.append(("black_metal", bx(-W / 2, W / 2, y - 0.05, y - 0.018, sz * (D / 2 - 0.018) - 0.018, sz * (D / 2 - 0.018) + 0.018)))
        if self.items:
            out += self._items()
        return out

    def _items(self) -> list[Part]:
        lv = self.levels
        out: list[Part] = [
            ("small_towel_black", bx(-0.22, 0.04, lv[5], lv[5] + 0.07, -0.12, 0.13)),
            ("small_yellow", bx(0.0, 0.24, lv[5], lv[5] + 0.30, -0.14, 0.12)),
            ("small_blue_print", bx(0.03, 0.21, lv[5] + 0.08, lv[5] + 0.22, 0.12, 0.122)),
        ]
        for k in range(5):  # 紅色籃子一疊
            y = lv[4] + k * 0.03
            out.append(("small_red", bx(-0.21, 0.19, y, y + 0.025, -0.13, 0.12)))
        out.append(("small_red_dark", bx(-0.20, 0.18, lv[4] + 0.005, lv[4] + 0.15, -0.12, 0.11)))
        out.append(("small_orange", vcyl(0.17, -0.06, lv[4], lv[4] + 0.16, 0.05)))
        out.append(("small_white", vcyl(0.18, 0.02, lv[3], lv[3] + 0.26, 0.04)))  # 紙杯
        for x, z in ((0.07, 0.08), (0.12, 0.10), (0.02, 0.07)):
            out.append(("small_cup", vcyl(x, z, lv[3], lv[3] + 0.11, 0.03)))
        out.append(("small_rubber_green", bx(0.205, 0.215, lv[3] + 0.06, lv[3] + 0.20, 0.10, 0.16)))
        # 紫色小電扇：底座＋支柱＋直立的圓盤
        out.append(("small_purple", vcyl(0.02, 0.06, lv[2], lv[2] + 0.015, 0.04)))
        out.append(("small_purple", vcyl(0.02, 0.06, lv[2] + 0.015, lv[2] + 0.07, 0.008)))
        out.append(("small_purple", cylinder([0.02, lv[2] + 0.13, 0.05], [0.02, lv[2] + 0.13, 0.08], 0.065, 20)))
        out.append(("small_white", cylinder([0.02, lv[2] + 0.13, 0.08], [0.02, lv[2] + 0.13, 0.085], 0.02, 10)))
        # 冰棒棍木頭模型：一個長方框＋兩道交叉斜撐
        x0, x1, y0, y1, z0, z1 = -0.20, 0.20, lv[1], lv[1] + 0.22, -0.09, 0.10
        cs = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        for a in cs:
            for b in cs:
                if a < b and sum(p != q for p, q in zip(a, b)) == 1:
                    out.append(("small_stick", cylinder(a, b, 0.006, 4)))
        for z in (z0, z1):
            out.append(("small_stick", cylinder([x0, y0, z], [x1, y1, z], 0.005, 4)))
            out.append(("small_stick", cylinder([x0, y1, z], [x1, y0, z], 0.005, 4)))
        return out


# ---------------------------------------------------------------- 木桌


@dataclass
class SmallDesk:
    """矮木桌（照片 #5044、#5000）：淺木色桌面（邊緣一圈深一點的封邊）、兩片黑色側板落地、黑色背板、地上一條黑色腳條。
    桌上：後面左邊一疊盒子（藍盒＋粉紅蓋＋紅色紙盒）、白色小盒、紙箱和電線；中間一本機械手臂說明書、藍色 USB 線、
    白色遙控器（粉紅按鍵）、幾片電路板。正面（坐的人）朝 +z，黑側板在 −x 端看得到。"""

    width: float = 0.74
    depth: float = 0.56
    height: float = 0.62
    items: bool = True

    def parts(self) -> list[Part]:
        W, D, H = self.width, self.depth, self.height
        x0, x1, zb, zf = -W / 2, W / 2, -D / 2, D / 2
        out: list[Part] = [
            ("small_desk_wood", bx(x0, x1, H - 0.025, H, zb, zf)),
            ("small_desk_edge", bx(x0, x1, H - 0.025, H - 0.002, zf, zf + 0.004)),
            ("small_black", bx(x0, x0 + 0.02, 0.0, H - 0.025, zb, zf - 0.02)),
            ("small_black", bx(x1 - 0.02, x1, 0.0, H - 0.025, zb, zf - 0.02)),
            ("small_black", bx(x0 + 0.02, x1 - 0.02, 0.22, H - 0.025, zb, zb + 0.02)),
            ("small_black", bx(x0 - 0.01, x1 + 0.01, 0.0, 0.05, zf - 0.10, zf + 0.02)),
        ]
        if not self.items:
            return out
        y = H
        out += [
            ("small_blue_box", bx(x0 + 0.03, x0 + 0.37, y, y + 0.07, zb + 0.02, zb + 0.26)),
            ("small_pink", bx(x0 + 0.035, x0 + 0.365, y + 0.07, y + 0.085, zb + 0.025, zb + 0.255)),
            ("small_red", bx(x0 + 0.05, x0 + 0.36, y + 0.085, y + 0.21, zb + 0.03, zb + 0.24)),
            ("small_black", bx(x0 + 0.12, x0 + 0.24, y + 0.15, y + 0.19, zb + 0.24, zb + 0.242)),
            ("small_white", bx(x0 + 0.40, x0 + 0.52, y, y + 0.09, zb + 0.03, zb + 0.13)),
            ("small_pink", bx(x0 + 0.42, x0 + 0.50, y + 0.03, y + 0.06, zb + 0.13, zb + 0.132)),
            ("small_cardboard", bx(x1 - 0.20, x1 - 0.02, y, y + 0.18, zb + 0.02, zb + 0.20)),
            ("small_white", bx(x0 + 0.18, x0 + 0.40, y, y + 0.003, zb + 0.30, zb + 0.46)),  # 說明書
            ("small_white", bx(x0 + 0.45, x0 + 0.51, y, y + 0.025, zb + 0.32, zb + 0.48)),  # 遙控器
            ("small_pink", bx(x0 + 0.455, x0 + 0.505, y + 0.025, y + 0.028, zb + 0.34, zb + 0.44)),
        ]
        for dx, dz, m in ((0.56, 0.36, "small_pcb_green"), (0.60, 0.46, "small_pcb_black"), (0.52, 0.48, "small_pcb_black"), (0.40, 0.28, "small_pcb_green")):
            out.append((m, bx(x0 + dx, x0 + dx + 0.06, y, y + 0.015, zb + dz, zb + dz + 0.04)))
        pts = [np.array([x0 + 0.32 + 0.05 * np.cos(t), y + 0.006, zb + 0.36 + 0.06 * np.sin(t)]) for t in np.linspace(0, 4 * np.pi, 17)]
        out += polyline("small_cable_blue", pts, 0.004, 6)
        for k in range(4):  # 後面一團黑電線
            a = np.array([x1 - 0.22 + 0.04 * k, y + 0.19, zb + 0.10])
            out += polyline("small_black", [a, a + [0.03, 0.08, 0.02], a + [0.06, 0.02, 0.06], a + [0.05, -0.18, 0.08]], 0.005, 6)
        return out


# ---------------------------------------------------------------- 小東西


@dataclass
class SmallBroomSet:
    """直立式掃把＋畚箕（照片 #5044 綠色那組、#3706 灰色那組）：畚箕斗（pan 材質）＋長柄，掃把（bristle 刷毛）靠在後面。"""

    pan: str = "small_green"
    bristle: str = "small_bristle_gray"
    handle: str = "small_gray"
    grip: str = "small_green"
    height: float = 1.20

    def parts(self) -> list[Part]:
        h = self.height
        out: list[Part] = [
            (self.pan, bx(-0.14, 0.14, 0.0, 0.015, -0.04, 0.14)),
            (self.pan, bx(-0.14, 0.14, 0.0, 0.14, -0.05, -0.035)),
            (self.pan, bx(-0.14, -0.13, 0.0, 0.10, -0.04, 0.10)),
            (self.pan, bx(0.13, 0.14, 0.0, 0.10, -0.04, 0.10)),
            (self.handle, vcyl(0.0, -0.05, 0.14, h * 0.75, 0.012)),
            (self.grip, vcyl(0.0, -0.05, h * 0.75, h * 0.80, 0.016)),
            (self.bristle, bx(-0.12, 0.12, 0.10, 0.22, -0.10, -0.06)),
            (self.grip, bx(-0.12, 0.12, 0.22, 0.25, -0.10, -0.06)),
            (self.handle, cylinder([0.0, 0.25, -0.08], [0.02, h, -0.11], 0.012, 8)),
            (self.grip, cylinder([0.02, h - 0.06, -0.11], [0.02, h, -0.11], 0.016, 8)),
        ]
        return out


@dataclass
class SmallTrashBag:
    """藍色大垃圾袋（照片 #5044、#5000）：鼓起來的袋身，上面開口塞滿鐵片（深灰）。"""

    width: float = 0.38
    depth: float = 0.32
    height: float = 0.52

    def parts(self) -> list[Part]:
        w, d, h = self.width, self.depth, self.height
        # 袋身：下半鼓起的扁球、上半往開口收窄的截錐（開口斜向 +z）、開口一圈皺邊，裡面露出一堆鐵片
        neck = trimesh.creation.cylinder(1.0, 1.0, sections=20)
        neck.vertices[:, 2] += 0.5  # 高度 0～1（沿 z）
        top = neck.vertices[:, 2] > 0.5
        neck.vertices[top, :2] *= 0.62
        neck.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
        neck.apply_scale([w * 0.42, h * 0.40, d * 0.42])
        neck.apply_transform(trimesh.transformations.rotation_matrix(0.25, [1, 0, 0]))
        neck.apply_translation([0, h * 0.50, 0])
        lip = trimesh.creation.annulus(w * 0.24, w * 0.32, 0.03, sections=20)
        lip.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2 + 0.25, [1, 0, 0]))
        lip.apply_translation([0, h * 0.90, h * 0.10])
        return [
            ("small_bag_blue", ellipsoid([0, h * 0.30, 0], [w / 2, h * 0.30, d / 2])),
            ("small_bag_blue", neck),
            ("small_bag_blue", lip),
            ("small_scrap", ellipsoid([0, h * 0.86, h * 0.08], [w * 0.24, 0.04, d * 0.26])),
        ]


@dataclass
class SmallBox:
    """開口紙箱（照片 #5000：層架前地上那個）。"""

    width: float = 0.32
    depth: float = 0.28
    height: float = 0.30

    def parts(self) -> list[Part]:
        w, d, h, t = self.width, self.depth, self.height, 0.006
        return [("small_cardboard", bx(-w / 2, w / 2, 0, t, -d / 2, d / 2)),
                ("small_cardboard", bx(-w / 2, w / 2, 0, h, -d / 2, -d / 2 + t)), ("small_cardboard", bx(-w / 2, w / 2, 0, h, d / 2 - t, d / 2)),
                ("small_cardboard", bx(-w / 2, -w / 2 + t, 0, h, -d / 2, d / 2)), ("small_cardboard", bx(w / 2 - t, w / 2, 0, h, -d / 2, d / 2)),
                ("small_cardboard", bx(-w / 2, w / 2, h - 0.004, h, d / 2, d / 2 + 0.12))]  # 一片往前翻開的蓋子


@dataclass
class SmallExtinguisher:
    """滅火器（照片 #3706、#564）：紅色座箱（印白字「滅火器」）裡站一支紅色鋼瓶，上面黑色把手、黑色皮管繞一圈。"""

    def parts(self) -> list[Part]:
        out: list[Part] = [
            ("small_ext_red", bx(-0.11, 0.11, 0.0, 0.17, -0.10, 0.10)),
            ("small_white", bx(-0.07, 0.07, 0.06, 0.11, 0.10, 0.102)),
            ("small_ext_red", vcyl(0.0, 0.0, 0.05, 0.56, 0.075, 20)),
            ("small_ext_red", trimesh.creation.icosphere(2, radius=0.075).apply_scale([1, 0.5, 1]).apply_translation([0, 0.56, 0])),
            ("small_black", vcyl(0.0, 0.0, 0.59, 0.64, 0.02)),
            ("small_black", bx(-0.06, 0.04, 0.63, 0.645, -0.012, 0.012)),
        ]
        hose = [np.array([0.0, 0.62, 0.02]), np.array([0.08, 0.66, 0.06]), np.array([0.13, 0.55, 0.07]), np.array([0.11, 0.35, 0.08]), np.array([0.07, 0.25, 0.09])]
        out += polyline("small_black", hose, 0.01, 8)
        return out


@dataclass
class SmallStickVacuum:
    """紅色直立吸塵器（照片 #3706、#3924）靠牆斜放，旁邊一支長木尺。原點在地上的吸頭，往 −z（牆）靠。"""

    def parts(self) -> list[Part]:
        out: list[Part] = [
            ("small_vac_red", bx(-0.12, 0.12, 0.0, 0.05, -0.04, 0.05)),
            ("small_vac_red", cylinder([0, 0.05, 0.0], [0, 1.10, -0.10], 0.022, 10)),
            ("small_vac_red", cylinder([0, 0.55, -0.04], [0, 0.85, -0.07], 0.045, 14)),
            ("small_vac_red", cylinder([0, 1.05, -0.10], [0, 1.18, -0.115], 0.03, 10)),
            ("small_stick", bx(0.10, 0.13, 0.0, 1.55, -0.03, -0.01)),
        ]
        return out


@dataclass
class SmallDoor:
    """出入口的門（照片 #420、#5186、#1944）：黑色鋁框、整片玻璃門（中段 0.85–1.75 m 是霧面），黑色長把手；
    門框旁牆上兩個白色開關面板。本地原點在牆面、門往 +z 是房間裡；寬 width（含框）。"""

    width: float = 0.87
    height: float = 2.13
    frame: float = 0.05
    on_wall_switch: bool = True

    def parts(self) -> list[Part]:
        w, h, f = self.width, self.height, self.frame
        out: list[Part] = [
            ("black_metal", bx(-w / 2, -w / 2 + f, 0, h, -0.06, 0.04)),
            ("black_metal", bx(w / 2 - f, w / 2, 0, h, -0.06, 0.04)),
            ("black_metal", bx(-w / 2, w / 2, h - f, h, -0.06, 0.04)),
        ]
        ix0, ix1, top = -w / 2 + f, w / 2 - f, h - f
        out += [("black_metal", bx(ix0, ix0 + 0.03, 0, top, -0.02, 0.0)), ("black_metal", bx(ix1 - 0.03, ix1, 0, top, -0.02, 0.0)),
                ("black_metal", bx(ix0, ix1, 0, 0.08, -0.02, 0.0)), ("black_metal", bx(ix0, ix1, top - 0.03, top, -0.02, 0.0))]
        gx0, gx1 = ix0 + 0.03, ix1 - 0.03
        out.append(("glass", bx(gx0, gx1, 0.08, 0.85, -0.012, -0.008)))
        out.append(("small_frost", bx(gx0, gx1, 0.85, 1.75, -0.012, -0.008)))
        out.append(("glass", bx(gx0, gx1, 1.75, top - 0.03, -0.012, -0.008)))
        hx = ix0 + 0.07  # 把手在離鉸鏈遠的那側
        out.append(("black_metal", bx(hx - 0.012, hx + 0.012, 0.85, 1.15, 0.03, 0.05)))
        for y in (0.88, 1.12):
            out.append(("black_metal", bx(hx - 0.008, hx + 0.008, y - 0.008, y + 0.008, 0.0, 0.03)))
        if self.on_wall_switch:
            out.append(("small_white", bx(-w / 2 - 0.16, -w / 2 - 0.08, 1.25, 1.47, 0.0, 0.012)))
            out.append(("small_switch", bx(-w / 2 - 0.145, -w / 2 - 0.095, 1.33, 1.40, 0.012, 0.016)))
            out.append(("small_white", bx(-w / 2 - 0.15, -w / 2 - 0.09, 1.05, 1.17, 0.0, 0.012)))
        return out


@dataclass
class SmallExitSign:
    """逃生指示燈（照片 #5186、#30）：白色燈箱，兩面綠色發光面板（跑步小人），從天花板吊兩支細桿。原點在正下方地面。"""

    bottom: float = 2.20
    ceiling: float = 2.42

    def parts(self) -> list[Part]:
        b = self.bottom
        out: list[Part] = [("small_white", bx(-0.19, 0.19, b, b + 0.15, -0.03, 0.03))]
        for z in (0.031, -0.035):
            out.append(("small_exit_green", bx(-0.17, 0.17, b + 0.015, b + 0.135, z, z + 0.004)))
        out.append(("small_white", bx(-0.10, -0.03, b + 0.04, b + 0.11, 0.035, 0.037)))
        for x in (-0.12, 0.12):
            out.append(("black_metal", vcyl(x, 0.0, b + 0.15, self.ceiling, 0.004, 6)))
        return out
