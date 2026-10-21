"""協坊：吊在左牆投影幕前面降板下的短焦投影機。
原點在物件正下方地面、正面（鏡頭）朝 +z、x 是寬、y 往上，單位公尺。"""

from __future__ import annotations

from dataclasses import dataclass

import trimesh

from scan.game.mesh import box, cylinder

Part = tuple[str, trimesh.Trimesh]


def B(x0, x1, y0, y1, z0, z1) -> trimesh.Trimesh:
    """用兩個角 (x0, y0, z0)–(x1, y1, z1) 定的方塊。"""
    return box([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], [abs(x1 - x0), abs(y1 - y0), abs(z1 - z0)])


@dataclass
class XfProjector:
    """投影機：白色短焦投影機倒吊在降板下——黑色吊頂座＋短吊管＋灰色轉接環＋黑色十字吊架，機身白色圓角方盒，
    鏡頭在正面偏一側（凹進去的黑框＋深色鏡片），側面兩塊深色散熱格柵，背面深色接線面板。
    照片 #2366、#10090、#10280、#14580、#12820、#13260；深度點（#2120–#13860）：東面 u -11.85、v 1.57～1.98、機身底 2.01。
    height：吊頂座頂（降板底）；y0：機身底；width：沿 x（左右）；depth：沿 z（前後，鏡頭方向）；body：機身高。"""

    height: float = 2.23
    y0: float = 2.03
    width: float = 0.34
    depth: float = 0.36
    body: float = 0.12

    def parts(self) -> list[Part]:
        top, y0, w, d, hb = self.height, self.y0, self.width, self.depth, self.body
        y1 = y0 + hb  # 機身頂（吊架那面，倒吊所以其實是投影機底）
        hw, hd, r = w / 2, d / 2, 0.025  # r：圓角用的內縮
        out: list[Part] = [
            # 吊頂座、吊管、轉接環、十字吊架
            ("xfProj_mount", B(-0.08, 0.08, top - 0.012, top, -0.08, 0.08)),
            ("xfProj_mount", cylinder([0, top - 0.012, 0], [0, y1 + 0.035, 0], 0.022, 12)),
            ("xfProj_collar", cylinder([0, y1 + 0.05, 0], [0, y1 + 0.018, 0], 0.045, 16)),
            ("xfProj_mount", B(-0.14, 0.14, y1, y1 + 0.018, -0.025, 0.025)),
            ("xfProj_mount", B(-0.025, 0.025, y1, y1 + 0.018, -0.13, 0.13)),
            # 機身：中間一塊全尺寸（四邊內縮做圓角感）＋上下兩片略小的
            ("xfProj_body", B(-hw, hw, y0 + r, y1 - r, -hd + r, hd - r)),
            ("xfProj_body", B(-hw + r, hw - r, y0 + r, y1 - r, -hd, hd)),
            ("xfProj_body", B(-hw + r * 0.4, hw - r * 0.4, y0 + r * 0.4, y1 - r * 0.4, -hd + r * 0.4, hd - r * 0.4)),
            ("xfProj_body", B(-hw + r, hw - r, y0, y1, -hd + r, hd - r)),
            # 朝下那面（投影機頂蓋）中間淺灰面板
            ("xfProj_panel", B(-hw + 0.05, hw - 0.05, y0 - 0.004, y0, -hd + 0.05, hd - 0.10)),
        ]
        # 鏡頭：正面偏 +x 一側，深色凹框＋鏡片
        lx, ly = hw - 0.10, y0 + hb * 0.45
        out.append(("xfProj_dark", B(lx - 0.065, lx + 0.065, ly - 0.045, ly + 0.045, hd - 0.002, hd + 0.004)))
        out.append(("xfProj_lens", cylinder([lx, ly, hd], [lx, ly, hd + 0.012], 0.038, 20)))
        # 正面另一側的進風格柵
        for i in range(4):
            yy = y0 + 0.03 + i * 0.022
            out.append(("xfProj_dark", B(-hw + 0.04, -0.02, yy, yy + 0.01, hd - 0.002, hd + 0.003)))
        # 兩側散熱格柵（各兩塊，偏後）
        for s in (-1, 1):
            for z0 in (-hd + 0.05, -hd + 0.15):
                out.append(("xfProj_dark", B(s * hw - 0.003, s * hw + 0.003, y0 + 0.035, y1 - 0.035, z0, z0 + 0.08)))
        # 背面接線面板（灰）＋幾個深色接孔
        out.append(("xfProj_port", B(-hw + 0.06, hw - 0.06, y0 + 0.02, y0 + 0.07, -hd - 0.003, -hd + 0.002)))
        for x in (-0.09, -0.04, 0.02, 0.07):
            out.append(("xfProj_dark", B(x - 0.012, x + 0.012, y0 + 0.035, y0 + 0.055, -hd - 0.005, -hd)))
        return out


XfProjector.no_fit = True
