"""跨域教室的零件櫃、多抽屜收納櫃、抽屜盒（都放在檯面上，底部抬到 y0）。"""

from __future__ import annotations

from dataclasses import dataclass

import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


@dataclass
class KuaDrawerCabinet:
    """多抽屜零件櫃：外框＋一層層模組（modules 層疊起來，模組之間一道較厚的隔板），每個模組裡是抽屜格。
    big_frac>0：每個模組靠一側有一欄寬抽屜（big_rows 個），其餘寬度分成 cols 欄 × rows 排的小抽屜；big_frac=0 就全是 cols×rows。
    big_left：寬抽屜欄在「站在正面看」的左手邊（本地 −x）。
    抽屜面凸出外框一點、上緣一條把手唇、中間一塊較暗的「裡面的零件」。顏色（框架、抽屜、把手）用材質名參數換。
    照片：白框 #864、#792；灰框 #792；黑框直櫃 #1188；左牆黑框 #5796；白色小抽屜盒 #216。"""

    width: float = 0.44
    depth: float = 0.26
    height: float = 0.70
    y0: float = 0.95  # 底部離地（檯面高）
    modules: int = 1
    rows: int = 5
    cols: int = 2
    big_frac: float = 0.0
    big_rows: int = 2
    big_left: bool = True
    rim: float = 0.012  # 外框邊條寬
    divider: float = 0.014  # 模組之間的隔板厚
    gap: float = 0.006  # 抽屜之間的縫
    top_lip: float = 0.0  # 頂板往前凸出（白色小抽屜盒頂上那片）
    frame_mat: str = "kuaDrawer_white"
    drawer_mat: str = "kuaDrawer_clear"
    handle_mat: str = "kuaDrawer_clearHandle"
    content_mat: str = "kuaDrawer_content"  # 透過半透明抽屜面看到的裡面零件（抽屜面中間一塊較暗）；空字串＝不做

    def parts(self) -> list[Part]:
        w, d, h, y0 = self.width, self.depth, self.height, self.y0
        r, dv, g = self.rim, self.divider, self.gap
        zf = d / 2  # 外框正面
        out: list[Part] = [(self.frame_mat, box([0, y0 + h / 2, -0.004], [w, h, d - 0.008]))]  # 櫃體（抽屜縫裡看到的是框色）
        # 正面外框條：左右、上下
        for sx in (-1, 1):
            out.append((self.frame_mat, box([sx * (w / 2 - r / 2), y0 + h / 2, zf - 0.006], [r, h, 0.012])))
        for y in (y0 + r / 2, y0 + h - r / 2):
            out.append((self.frame_mat, box([0, y, zf - 0.006], [w, r, 0.012])))
        if self.top_lip > 0:
            out.append((self.frame_mat, box([0, y0 + h + 0.006, self.top_lip / 2], [w + 0.01, 0.012, d + self.top_lip])))
        inner_w = w - 2 * r
        mod_h = (h - 2 * r - dv * (self.modules - 1)) / self.modules
        x0 = -w / 2 + r
        big_w = inner_w * self.big_frac if self.big_frac > 0 else 0.0
        small_w = inner_w - big_w
        for m in range(self.modules):
            yb = y0 + r + m * (mod_h + dv)
            if m > 0:
                out.append((self.frame_mat, box([0, yb - dv / 2, zf - 0.006], [w, dv, 0.012])))
            cells = []
            if big_w > 0:
                bx = x0 if self.big_left else x0 + small_w
                sx0 = x0 + big_w if self.big_left else x0
                cells += [(bx, big_w, yb + i * mod_h / self.big_rows, mod_h / self.big_rows) for i in range(self.big_rows)]
                # 寬抽屜欄與小抽屜之間的直隔條
                xs = sx0 if self.big_left else bx
                out.append((self.frame_mat, box([xs, yb + mod_h / 2, zf - 0.006], [0.008, mod_h, 0.012])))
            else:
                sx0 = x0
            cw, ch = small_w / self.cols, mod_h / self.rows
            cells += [(sx0 + c * cw, cw, yb + i * ch, ch) for c in range(self.cols) for i in range(self.rows)]
            for cx, cwid, cy, chei in cells:
                fw, fh = cwid - g, chei - g
                mx, my = cx + cwid / 2, cy + chei / 2
                out.append((self.drawer_mat, box([mx, my, zf - 0.004], [fw, fh, 0.014])))  # 抽屜面（凸出外框 3 mm）
                if self.content_mat:
                    out.append((self.content_mat, box([mx, my - fh * 0.08, zf + 0.0035], [fw * 0.8, fh * 0.62, 0.002])))
                lip_h = min(0.012, fh * 0.2)
                out.append((self.handle_mat, box([mx, cy + chei - g / 2 - lip_h / 2 - 0.002, zf + 0.007], [fw * 0.45, lip_h, 0.008])))
        return out


@dataclass
class KuaDrawerCubby:
    """粉紅愛心小置物盒：白色三層格（上、中各一格，下層兩格），格子內襯粉紅背板、頂上一片粉紅愛心蓋（照片 #1212、#216）。開口朝 +z。"""

    width: float = 0.22
    depth: float = 0.17
    height: float = 0.20
    y0: float = 0.96
    t: float = 0.012

    def parts(self) -> list[Part]:
        w, d, h, y0, t = self.width, self.depth, self.height, self.y0, self.t
        out: list[Part] = [
            ("kuaDrawer_pink", box([0, y0 + h / 2, -d / 2 + t / 2], [w, h, t])),  # 粉紅背板
        ]
        for sx in (-1, 1):
            out.append(("kuaDrawer_white", box([sx * (w / 2 - t / 2), y0 + h / 2, 0], [t, h, d])))
        for y in (0, h / 3, 2 * h / 3, h - t):
            out.append(("kuaDrawer_white", box([0, y0 + y + t / 2, 0], [w, t, d])))
        out.append(("kuaDrawer_white", box([0, y0 + h / 6, 0], [t, h / 3, d])))  # 下層中間隔板
        # 愛心蓋：兩個圓＋一塊轉 45° 的方塊，平放在頂上
        ly = y0 + h + 0.01
        rr = w * 0.26
        for sx in (-1, 1):
            out.append(("kuaDrawer_pink", cylinder([sx * rr * 0.75, ly - 0.01, -rr * 0.3], [sx * rr * 0.75, ly + 0.01, -rr * 0.3], rr, 16)))
        out.append(("kuaDrawer_pink", box([0, ly, rr * 0.25], [rr * 1.5, 0.02, rr * 1.5], 0.785)))
        return out
