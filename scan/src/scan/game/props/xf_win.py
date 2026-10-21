"""協坊：南牆整排窗（捲簾收起來、窗外畫成天空）。
牆線畫在捲簾面上、牆是實心的：窗不挖洞，整組貼在牆面往房間裡凸幾公分——最裡面一片天空色面板（發光，顏色在清單 colors），
前面深灰鋁框、兩扇推拉窗的窗框、最上面收起來的捲簾。全部是方塊，匯 Roblox 不用特別處理。
原點在窗正下方、牆面上（本地 z=0 是牆面，+z 朝房間裡），x 是寬、y 往上，單位公尺。"""

from __future__ import annotations

from dataclasses import dataclass

import trimesh

from scan.game.mesh import box

Part = tuple[str, trimesh.Trimesh]
SKY_BANDS = 6  # 天空由下（近地平線、淡）到上（深）分幾條色帶：材質 xfWin_sky0…5（4 條在近看時看得出階梯）


def B(x0, x1, y0, y1, z0, z1) -> trimesh.Trimesh:
    return box([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], [abs(x1 - x0), abs(y1 - y0), abs(z1 - z0)])


@dataclass
class XfWindow:
    """南牆鋁窗：深灰鋁框、兩扇推拉窗、上緣收起的淺灰捲簾，窗外是天空色（照片 #12640、#11912、#4800、#7044、#13500）。"""

    width: float = 1.7  # 窗洞寬（兩側白色窗間柱之間）
    y0: float = 0.85  # 窗台＝矮櫃檯面
    height: float = 1.35  # 到降板底（約 2.20）
    frame: float = 0.06  # 外框寬
    depth: float = 0.07  # 外框凸出牆面
    sash: float = 0.035  # 推拉窗框寬

    def parts(self) -> list[Part]:
        w, f, d, s = self.width / 2, self.frame, self.depth, self.sash
        y0, y1 = self.y0, self.y0 + self.height
        out: list[Part] = []
        # 天空：窗洞裡一片，分幾條水平色帶做漸層
        iy0, iy1 = y0 + f, y1 - f
        for k in range(SKY_BANDS):
            a, b = iy0 + (iy1 - iy0) * k / SKY_BANDS, iy0 + (iy1 - iy0) * (k + 1) / SKY_BANDS
            out.append((f"xfWin_sky{k}", B(-w + f, w - f, a, b, 0.004, 0.012)))
        # 外框（下框厚一點，是窗台那條黑色鋁料）
        out += [("xfWin_frame", B(-w, w, y0, y0 + f + 0.02, 0, d)), ("xfWin_frame", B(-w, w, y1 - f, y1, 0, d)),
                ("xfWin_frame", B(-w, -w + f, y0, y1, 0, d)), ("xfWin_frame", B(w - f, w, y0, y1, 0, d))]
        # 兩扇推拉窗：左扇在外軌（靠牆）、右扇在內軌，中間重疊一點
        ya, yb = y0 + f + 0.02, y1 - f
        for x0, x1, z0, z1 in ((-w + f, 0.02, 0.014, 0.034), (-0.02, w - f, 0.036, 0.056)):
            out += [("xfWin_frame", B(x0, x1, ya, ya + s, z0, z1)), ("xfWin_frame", B(x0, x1, yb - s, yb, z0, z1)),
                    ("xfWin_frame", B(x0, x0 + s, ya, yb, z0, z1)), ("xfWin_frame", B(x1 - s, x1, ya, yb, z0, z1))]
        # 收起來的捲簾：上緣一捲布＋鋁色下襬桿
        out.append(("xfWin_blind", B(-w + f, w - f, y1 - 0.12, y1, 0.012, 0.1)))
        out.append(("xfWin_hem", B(-w + f + 0.02, w - f - 0.02, y1 - 0.135, y1 - 0.12, 0.05, 0.075)))
        return out
