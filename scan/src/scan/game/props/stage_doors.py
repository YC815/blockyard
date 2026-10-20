"""小舞台的關著的門（貼牆畫，牆不開洞）：逃生梯防火門（橫推把、兩側深灰邊條、門上綠色出口燈）、
「數位科技創新教室」圓窗門（木紋門板、圓窗、黑色撥桿把手）。
原點在門框底邊中點（牆面上），正面朝 +z、背面貼 z=0（牆面），單位公尺；材質前綴 stdoors_。"""

from __future__ import annotations

from dataclasses import dataclass

import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]

FRAME_D = 0.04  # 門框凸出牆面
LEAF_Z = 0.012  # 門板正面離牆面


def _frame(width: float, height: float, t: float) -> list[Part]:
    """深灰門框：左右立框＋上框，凸出牆面 FRAME_D。"""
    return [
        ("stdoors_frame", box([-(width - t) / 2, height / 2, FRAME_D / 2], [t, height, FRAME_D])),
        ("stdoors_frame", box([(width - t) / 2, height / 2, FRAME_D / 2], [t, height, FRAME_D])),
        ("stdoors_frame", box([0, height - t / 2, FRAME_D / 2], [width, t, FRAME_D])),
    ]


@dataclass
class StageDoorsFire:
    """逃生梯防火門：深灰門框、木紋門板（兩側深灰邊條）、不鏽鋼橫推把、門上綠色出口燈（照片 #3552、#3072、#7396、#7228）。關著，畫在牆上。"""

    width: float = 0.95  # 門框外寬
    height: float = 2.15  # 門框頂
    frame: float = 0.05
    strip_l: float = 0.12  # 門板 −x 側深灰邊條寬
    strip_r: float = 0.2  # 門板 +x 側深灰邊條寬（鉸鏈側，比較寬）
    bar_y: float = 0.98  # 橫推把高
    exit_sign: bool = True
    sign_y: float = 2.24  # 出口燈中心高
    sign_x: float = 0.0  # 出口燈中心的 x
    sign_w: float = 0.36  # 出口燈寬

    def parts(self) -> list[Part]:
        w, h, t = self.width, self.height, self.frame
        lw, lh = w - 2 * t, h - t  # 門板
        z = LEAF_Z / 2
        x0 = -lw / 2
        out = _frame(w, h, t)
        wood = lw - self.strip_l - self.strip_r
        out.append(("stdoors_strip", box([x0 + self.strip_l / 2, lh / 2, z], [self.strip_l, lh, LEAF_Z])))
        out.append(("stdoors_wood", box([x0 + self.strip_l + wood / 2, lh / 2, z], [wood, lh, LEAF_Z])))
        out.append(("stdoors_strip", box([lw / 2 - self.strip_r / 2, lh / 2, z], [self.strip_r, lh, LEAF_Z])))
        # 橫推把：−x 端機盒、橫桿、+x 端座
        by, bz = self.bar_y, LEAF_Z + 0.045
        bl, br = x0 + 0.04, lw / 2 - 0.08
        out.append(("stdoors_steel", box([bl + 0.04, by, LEAF_Z + 0.035], [0.08, 0.075, 0.07])))
        out.append(("stdoors_steel", cylinder([bl + 0.08, by, bz], [br, by, bz], 0.018, 10)))
        out.append(("stdoors_steel", box([br, by, LEAF_Z + 0.03], [0.04, 0.05, 0.06])))
        if self.exit_sign:
            out.append(("stdoors_exit", box([self.sign_x, self.sign_y, 0.04], [self.sign_w, 0.13, 0.06])))
            out.append(("lamp_glow", box([self.sign_x, self.sign_y, 0.0705], [self.sign_w - 0.06, 0.09, 0.002])))
            out.append(("stdoors_exit", box([self.sign_x, self.sign_y, 0.0715], [self.sign_w * 0.6, 0.07, 0.002])))
        return out


@dataclass
class StageDoorsClassroom:
    """數位科技創新教室門：深灰門框、淺木紋門板、上半圓窗（白框、淺藍玻璃）、+x 側黑色撥桿把手（門牌、教室名字用片段裡的照片貼片）（照片 #3072、#2628）。關著，畫在牆上。"""

    width: float = 0.98
    height: float = 2.12
    frame: float = 0.06
    win_r: float = 0.14
    win_x: float = 0.0
    win_y: float = 1.45
    lever_y: float = 1.0

    def parts(self) -> list[Part]:
        w, h, t = self.width, self.height, self.frame
        lw, lh = w - 2 * t, h - t
        out = _frame(w, h, t)
        out.append(("stdoors_cwood", box([0, lh / 2, LEAF_Z / 2], [lw, lh, LEAF_Z])))
        zr = LEAF_Z
        out.append(("stdoors_rim", cylinder([self.win_x, self.win_y, zr - 0.002], [self.win_x, self.win_y, zr + 0.012], self.win_r + 0.025, 28)))
        out.append(("stdoors_winglass", cylinder([self.win_x, self.win_y, zr + 0.012], [self.win_x, self.win_y, zr + 0.014], self.win_r, 28)))
        # 撥桿把手：圓座＋往 −x 伸的桿
        lx = lw / 2 - 0.07
        out.append(("black_metal", cylinder([lx, self.lever_y, zr], [lx, self.lever_y, zr + 0.05], 0.025, 12)))
        out.append(("black_metal", box([lx - 0.06, self.lever_y, zr + 0.06], [0.14, 0.02, 0.02])))
        return out
