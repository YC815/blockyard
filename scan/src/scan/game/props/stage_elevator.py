"""小舞台大廳南牆的兩部電梯門（關著）：木紋雙開門板、木紋側壁、不鏽鋼門框、門頂不鏽鋼橫楣盒（二號梯有燈箱）。
按鈕面板、海報、禁菸標誌、公告用照片方塊（片段裡的 PhotoBox）。
原點在凹槽開口中央、牆面那條線的地面，正面朝 +z（大廳），凹槽往 −z；材質前綴 stelev_。"""

from __future__ import annotations

from dataclasses import dataclass

import trimesh

from scan.game.mesh import box

Part = tuple[str, trimesh.Trimesh]


@dataclass
class StageElevatorDoor:
    """電梯門：凹在牆裡、關著的木紋雙開門（中間一條縫），凹槽兩側木紋側壁、頂上不鏽鋼內楣、門前鋁門檻，
    開口外圈不鏽鋼門框，門框上方凸出牆面的不鏽鋼橫楣盒（lamp > 0 時正面中間有發光燈箱）。
    凹槽頂到天花板用牆色補滿（牆線把凹槽拉到天花板）。照片 #5580、#5712、#6556、#6592；掃描門板面在凹槽底、門高 2.10。
    face_l／face_r：左（−x）／右（+x）兩邊牆面的 z（兩邊牆面不一樣深時用）。"""

    width: float = 0.91  # 凹槽內寬
    depth: float = 0.34  # 牆面到門板面
    height: float = 2.10  # 門高（凹槽開口高）
    face_l: float = 0.0
    face_r: float = 0.0
    trim: float = 0.055  # 門框正面寬（內緣伸進開口 1.5 cm、包住牆角）
    head_w: float = 1.19  # 橫楣盒寬
    head_y0: float = 2.225
    head_h: float = 0.19
    head_d: float = 0.13  # 橫楣盒凸出牆面
    lamp: float = 0.0  # 燈箱寬（0＝沒有）
    top: float = 2.62  # 凹槽上方補牆補到多高（藏進天花板）

    def parts(self) -> list[Part]:
        w, D, H, t = self.width, self.depth, self.height, self.trim
        fl, fr = self.face_l, self.face_r
        f_lo, f_hi = min(fl, fr), max(fl, fr)
        out: list[Part] = []
        # 兩片門板：正面在凹槽底往前 2 cm，背面埋進牆 1 cm
        pw = w / 2 - 0.004
        for sx in (-1, 1):
            out.append(("stelev_door", box([sx * (w / 4 + 0.001), H / 2, -D + 0.005], [pw, H, 0.03])))
        out.append(("stelev_seam", box([0, H / 2, -D + 0.021], [0.008, H - 0.01, 0.002])))
        # 凹槽兩側木紋側壁（從門板到牆面）＋ 地上的鋁門檻
        for sx, f in ((-1, fl), (1, fr)):
            out.append(("stelev_door", box([sx * (w / 2 - 0.008), H / 2, (f - D) / 2], [0.016, H, f + D])))
        out.append(("stelev_sill", box([0, 0.004, -D + 0.03], [w, 0.008, 0.06])))  # 門前一條鋁門檻，凹槽地板照舊是人字拼
        # 凹槽頂：不鏽鋼內楣（門頂往上 2 cm），再往上用牆色補到天花板
        out.append(("stelev_steel", box([0, H + 0.01, (f_hi - 0.005 - D) / 2], [w, 0.02, f_hi - 0.005 + D])))
        out.append(("stelev_wall", box([0, (H + 0.02 + self.top) / 2, (f_hi - 0.005 - D) / 2], [w, self.top - H - 0.02, f_hi - 0.005 + D])))
        # 開口外圈的不鏽鋼門框（兩側直條＋門頂橫條，橫條凸出 4 cm）
        for sx, f in ((-1, fl), (1, fr)):
            out.append(("stelev_steel", box([sx * (w / 2 - 0.015 + t / 2), self.head_y0 / 2, f + 0.001], [t, self.head_y0, 0.022])))
        out.append(("stelev_steel", box([0, (H + self.head_y0) / 2, (f_hi + 0.04 + f_lo - 0.01) / 2],
                                        [w - 0.03 + 2 * t, self.head_y0 - H, f_hi + 0.04 - f_lo + 0.01])))
        # 橫楣盒
        hz0, hz1 = f_lo - 0.01, f_hi + self.head_d
        out.append(("stelev_head", box([0, self.head_y0 + self.head_h / 2, (hz0 + hz1) / 2], [self.head_w, self.head_h, hz1 - hz0])))
        if self.lamp > 0:
            out.append(("lamp_glow", box([0, self.head_y0 + self.head_h / 2, hz1 + 0.002], [self.lamp, self.head_h * 0.78, 0.004])))
        return out
