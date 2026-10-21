"""協坊：牆上掛的東西——前牆的白板＋觸控大電視（兩片推拉白板、木作外框、斜面板溝）、左牆的投影幕。
海報、開關面板、Wi-Fi 牌這類平面的東西用清單的 PhotoBox，不在這裡。
原點在物件正下方地面、正面朝 +z、x 是寬、y 往上，單位公尺。木作的部分用材質 "wall"（跟牆同一張木紋）。"""

from __future__ import annotations

from dataclasses import dataclass

import trimesh

from scan.game.mesh import box

Part = tuple[str, trimesh.Trimesh]


def B(x0, x1, y0, y1, z0, z1) -> trimesh.Trimesh:
    """用兩個角 (x0, y0, z0)–(x1, y1, z1) 定的方塊。"""
    return box([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], [abs(x1 - x0), abs(y1 - y0), abs(z1 - z0)])


def tilt_x(m: trimesh.Trimesh, ang: float, point) -> trimesh.Trimesh:
    return m.apply_transform(trimesh.transformations.rotation_matrix(ang, [1, 0, 0], point=point))


@dataclass
class XfBoardWall:
    """白板電視牆：前牆中段凸出牆面的一整組——左邊一片推拉白板（內軌）、中間 98 吋觸控大電視（黑色亮面、深灰邊框、下緣灰色飾條）、
    右邊一片推拉白板（外軌，蓋住電視右端），兩端木作立柱，下面一條木作斜面板溝（上緣鋁色板溝）。
    照片 #2892、#10188、#2366、#20700、#10500；scanbox：外框 u -10.97～-5.27，左白板面 v -0.62、電視面 -0.79、右白板面 -0.545，
    白板 0.66～2.18 m、電視 0.88～2.12 m、板溝 0.56～0.74 m。原點在整組正中央、背面（本地 z=0）在 v -0.90（牆裡面一點，蓋住牆線誤差）。"""

    width: float = 5.70  # 兩端立柱外緣
    b1_x0: float = -2.80  # 左白板（相對原點）
    b1_x1: float = -1.05
    b1_z: float = 0.28  # 白板正面離背面
    tv_x0: float = -0.86
    tv_x1: float = 1.32
    tv_z: float = 0.11
    tv_y0: float = 0.88
    tv_y1: float = 2.12
    b2_x0: float = 1.15
    b2_x1: float = 2.81
    b2_z: float = 0.355
    board_y0: float = 0.74
    top: float = 2.18
    ledge_y0: float = 0.56
    ledge_z: float = 0.27

    def board(self, x0, x1, zf) -> list[Part]:
        t, f = 0.025, 0.02  # 板厚、鋁框寬
        y0, y1 = self.board_y0, self.top
        out: list[Part] = [("xfWall_boardBack", B(x0, x1, y0, y1, zf - t, zf - 0.004))]
        out.append(("xfWall_board", B(x0 + f, x1 - f, y0 + 0.06, y1 - f, zf - 0.006, zf)))
        for a, b in ((x0, x0 + f), (x1 - f, x1)):  # 左右鋁框
            out.append(("xfWall_alu", B(a, b, y0, y1, zf - 0.008, zf + 0.004)))
        out.append(("xfWall_alu", B(x0, x1, y1 - f, y1, zf - 0.008, zf + 0.004)))  # 上框
        out.append(("xfWall_alu", B(x0, x1, y0, y0 + 0.06, zf - 0.008, zf + 0.004)))  # 下框（含板溝）
        out.append(("xfWall_alu", B(x0 + f, x1 - f, y0 + 0.055, y0 + 0.065, zf, zf + 0.03)))  # 筆槽
        return out

    def parts(self) -> list[Part]:
        hw = self.width / 2
        out: list[Part] = []
        # 背板（電視後面露出來的牆）＋兩端木作立柱
        out.append(("wall", B(-hw, hw, self.ledge_y0, self.top + 0.04, 0.0, 0.03)))
        for a, b in ((-hw, -hw + 0.07), (hw - 0.07, hw)):
            out.append(("wall", B(a, b, self.ledge_y0 - 0.06, self.top + 0.04, 0.0, self.b2_z + 0.01)))
        # 下面的斜面板溝：正面立板＋往牆斜下去的底板，上緣鋁色收邊
        out.append(("wall", B(-hw + 0.07, hw - 0.07, self.ledge_y0, self.board_y0, self.ledge_z - 0.12, self.ledge_z)))
        slope = B(-hw + 0.07, hw - 0.07, self.ledge_y0 - 0.01, self.ledge_y0 + 0.01, 0.0, self.ledge_z)
        out.append(("wall", tilt_x(slope, -0.42, [0, self.ledge_y0, self.ledge_z])))
        out.append(("xfWall_alu", B(-hw + 0.07, hw - 0.07, self.board_y0 - 0.012, self.board_y0, self.ledge_z - 0.06, self.ledge_z + 0.005)))
        # 電視：深灰外殼、黑色亮面、下緣灰色飾條
        x0, x1, y0, y1, z = self.tv_x0, self.tv_x1, self.tv_y0, self.tv_y1, self.tv_z
        out.append(("xfWall_tvBody", B(x0, x1, y0, y1, 0.03, z - 0.003)))
        out.append(("xfWall_tvGlass", B(x0 + 0.025, x1 - 0.025, y0 + 0.07, y1 - 0.025, z - 0.004, z)))
        out.append(("xfWall_tvBar", B(x0, x1, y0, y0 + 0.07, z - 0.004, z + 0.004)))
        out.append(("xfWall_tvBar", B(x0 - 0.02, x0 + 0.16, y0 - 0.06, y0, 0.03, z + 0.01)))  # 左下角插槽盒
        # 兩片白板（左內軌、右外軌）＋上方鋁軌
        out += self.board(self.b1_x0, self.b1_x1, self.b1_z)
        out += self.board(self.b2_x0, self.b2_x1, self.b2_z)
        out.append(("xfWall_alu", B(-hw + 0.07, hw - 0.07, self.top, self.top + 0.04, self.b1_z - 0.04, self.b2_z + 0.01)))
        return out


@dataclass
class XfProjScreen:
    """投影幕：左牆中間的電動布幕（放下來的樣子）——白色幕布、左右細黑邊、下緣寬黑邊＋黑色配重桿，上緣收進天花板。
    照片 #2366、#10500、#9450、#1800；量：v 0.47～2.93（寬 2.46）、底 0.78、頂到天花板 2.24。"""

    width: float = 2.46
    y0: float = 0.78
    top: float = 2.24
    border: float = 0.035
    bottom_border: float = 0.06

    def parts(self) -> list[Part]:
        w, y0, y1, b = self.width, self.y0, self.top, self.border
        out: list[Part] = [("xfWall_screen", B(-w / 2 + b, w / 2 - b, y0 + self.bottom_border, y1, 0.0, 0.004))]
        for a, c in ((-w / 2, -w / 2 + b), (w / 2 - b, w / 2)):
            out.append(("xfWall_screenBlack", B(a, c, y0 + 0.02, y1, 0.0, 0.004)))
        out.append(("xfWall_screenBlack", B(-w / 2, w / 2, y0 + 0.02, y0 + self.bottom_border, 0.0, 0.004)))
        out.append(("xfWall_screenBlack", B(-w / 2 - 0.015, w / 2 + 0.015, y0, y0 + 0.025, -0.006, 0.016)))  # 配重桿
        return out


@dataclass
class XfWallSeams:
    """木紋牆板分縫：一段牆上的直縫（每 pitch 一條）＋橫縫（hlines 高度），深色細條貼在牆面上（凸出 3 mm）。
    照片 #13950、#2892、#1380、#4100：板寬約 0.39～0.40 m，橫縫離地約 0.9 m。原點在這段牆正中央、背面貼牆；first：第一條直縫離左端（從正面看）多遠。"""

    length: float = 3.0
    height: float = 2.24  # 直縫頂
    y0: float = 0.03
    pitch: float = 0.39
    first: float = 0.2
    hlines: tuple = (0.92,)
    w: float = 0.006

    def parts(self) -> list[Part]:
        L, t = self.length, 0.003
        out: list[Part] = []
        x = -L / 2 + self.first
        while x < L / 2 - 0.01:
            out.append(("xfWall_seam", B(x - self.w / 2, x + self.w / 2, self.y0, self.height, 0.0, t)))
            x += self.pitch
        for y in self.hlines:
            out.append(("xfWall_seam", B(-L / 2, L / 2, y - self.w / 2, y + self.w / 2, 0.0, t)))
        return out
