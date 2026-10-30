from dataclasses import dataclass
import numpy as np
from scan.game.mesh import box, cylinder


@dataclass
class Fz4LineLight:
    """線形燈：吊在天花板的白色長條燈管（照片 #1500、#2700）。原點在燈正下方的天花板下緣，y 為燈底離地。"""
    length: float = 4.5
    y: float = 2.62

    def parts(self):
        return [("fz4_lamp_glow", box([0, self.y, 0], [self.length, 0.04, 0.06])),
                ("fz4_lamp_body", box([0, self.y + 0.03, 0], [self.length, 0.03, 0.09]))]


@dataclass
class Fz4WallAC:
    """壁掛冷氣：白色長方機身、下緣出風口（照片 #3300）。背面貼牆，正面朝 +z。"""
    width: float = 0.95
    height: float = 0.3
    y0: float = 2.2
    on_wall = True

    def parts(self):
        w, h, y0 = self.width, self.height, self.y0
        return [("fz4_ac_body", box([0, y0 + h / 2, 0.11], [w, h, 0.22])),
                ("fz4_ac_vent", box([0, y0 + 0.04, 0.2], [w - 0.1, 0.03, 0.05]))]




def _hull(pts):
    import trimesh

    return trimesh.convex.convex_hull(np.array(pts, float))


@dataclass
class Fz4Desk:
    """梯形課桌：淺木紋梯形桌面（長邊在學生那側 -z）、四支白色圓管腳加黑輪（照片 #300、#1000、#3700）。原點在桌面正下方地面。"""
    width: float = 1.3
    depth: float = 0.7
    back: float = 0.65
    height: float = 0.74

    def parts(self):
        w, d, b, h = self.width, self.depth, self.back, self.height
        top = _hull([(x, y, z) for y in (h - 0.03, h) for x, z in ((-w / 2, -d / 2), (w / 2, -d / 2), (b / 2, d / 2), (-b / 2, d / 2))])
        out = [("fz4_table_top", top)]
        legs = [(-w / 2 + 0.08, -d / 2 + 0.07), (w / 2 - 0.08, -d / 2 + 0.07), (-b / 2 + 0.07, d / 2 - 0.07), (b / 2 - 0.07, d / 2 - 0.07)]
        for x, z in legs:
            out.append(("fz4_table_leg", cylinder([x, 0.06, z], [x, h - 0.03, z], 0.02, 8)))
            out.append(("black_metal", box([x, 0.025, z], [0.04, 0.05, 0.04])))
        out.append(("fz4_table_leg", cylinder([legs[0][0], 0.07, legs[0][1]], [legs[1][0], 0.07, legs[1][1]], 0.015, 8)))
        out.append(("fz4_table_leg", cylinder([legs[2][0], 0.07, legs[2][1]], [legs[3][0], 0.07, legs[3][1]], 0.015, 8)))
        return out


@dataclass
class Fz4Window:
    """北牆窗：白色窗框、三扇，窗內拉下灰白捲簾、下緣露出黑色玻璃（照片 #100、#300、#1000）。背面貼牆，正面朝 +z。"""
    width: float = 4.4
    height: float = 1.35
    y0: float = 0.95
    n: int = 3
    on_wall = True

    def parts(self):
        w, h, y0, n = self.width, self.height, self.y0, self.n
        pw = w / n
        out = [("fz4_wglass", box([0, y0 + h / 2, 0.01], [w, h, 0.02])),
               ("fz4_wframe", box([0, y0 + 0.025, 0.03], [w, 0.05, 0.06])), ("fz4_wframe", box([0, y0 + h - 0.025, 0.03], [w, 0.05, 0.06]))]
        for k in range(n + 1):
            out.append(("fz4_wframe", box([-w / 2 + k * pw, y0 + h / 2, 0.03], [0.05, h, 0.06])))
        for k in range(n):
            out.append(("fz4_blind", box([-w / 2 + (k + 0.5) * pw, y0 + h * 0.55 + 0.02, 0.035], [pw - 0.07, h * 0.9, 0.02])))
        return out


@dataclass
class Fz4Tv:
    """壁掛電視：黑色螢幕、細黑邊（照片 #3900、#4100）。背面貼牆，正面朝 +z。"""
    width: float = 1.25
    height: float = 0.72
    y0: float = 1.15

    def parts(self):
        w, h, y0 = self.width, self.height, self.y0
        return [("fz4_tv_black", box([0, y0 + h / 2, 0.02], [w, h, 0.04])), ("fz4_tv_screen", box([0, y0 + h / 2, 0.042], [w - 0.04, h - 0.04, 0.004]))]


@dataclass
class Fz4Panel:
    """整面白牆板：影響力、移動力西側（比照學習力西牆）掛電視用。中心在板子底面中央，長邊沿本地 x。"""
    width: float = 3.3
    height: float = 3.0
    thick: float = 0.12

    def parts(self):
        return [("wall", box([0, self.height / 2, 0], [self.width, self.height, self.thick]))]


@dataclass
class Fz4ClosedDoor:
    """關著的討論室門：黑框、深色霧面玻璃、橢圓門牌（照片 #4500）。背面貼牆，正面朝 +z。"""
    width: float = 1.05
    height: float = 2.1

    def parts(self):
        w, h = self.width, self.height
        out = [("fz4_door_glass", box([0, h / 2, 0.04], [w - 0.1, h - 0.06, 0.03])), ("fz4_door_back", box([0, h / 2, 0.0], [w, h, 0.06]))]
        for x in (-w / 2 + 0.035, w / 2 - 0.035):
            out.append(("black_metal", box([x, h / 2, 0.045], [0.07, h, 0.05])))
        out.append(("black_metal", box([0, h - 0.035, 0.045], [w, 0.07, 0.05])))
        out.append(("black_metal", box([0, 0.02, 0.045], [w, 0.04, 0.05])))
        out.append(("fz4_sign", box([0.0, 1.25, 0.06], [0.2, 0.08, 0.01])))
        out.append(("black_metal", box([w / 2 - 0.13, 1.0, 0.07], [0.03, 0.14, 0.03])))
        return out


@dataclass
class Fz4Rocker:
    """木馬搖搖椅：藍色弧形底座、米白馬身、紅色鞍與馬鬃（照片 #4300、#4440）。正面（馬頭）朝 +z，原點在底座正下方。"""

    def parts(self):
        out = []
        for x in (-0.11, 0.11):
            pts = [(z, 0.05 + 0.09 * (z / 0.5) ** 2) for z in (-0.5, -0.33, -0.17, 0.0, 0.17, 0.33, 0.5)]
            for (z0, y0), (z1, y1) in zip(pts, pts[1:]):
                out.append(("fz4_rk_blue", cylinder([x, y0, z0], [x, y1, z1], 0.03, 8)))
            for z in (-0.2, 0.22):
                out.append(("fz4_rk_cream", cylinder([x * 0.7, 0.08, z], [x * 0.7, 0.45, z * 0.85], 0.03, 8)))
        out.append(("fz4_rk_cream", box([0, 0.55, 0.0], [0.24, 0.26, 0.55])))
        out.append(("fz4_rk_cream", cylinder([0, 0.6, 0.22], [0, 0.88, 0.34], 0.07, 8)))
        out.append(("fz4_rk_cream", box([0, 0.9, 0.42], [0.12, 0.14, 0.24])))
        out.append(("fz4_rk_red", box([0, 0.69, -0.02], [0.26, 0.04, 0.28])))
        out.append(("fz4_rk_red", box([0, 0.8, 0.27], [0.03, 0.2, 0.05])))
        out.append(("fz4_rk_cream", cylinder([0, 0.64, -0.26], [0, 0.45, -0.42], 0.03, 8)))
        return out


@dataclass
class Fz4Shelf:
    """木色三層斜靠置物架：兩根斜立的側桿、三塊層板（照片 #4440）。背面貼牆，正面朝 +z。"""
    width: float = 0.9
    depth: float = 0.35
    height: float = 1.1

    def parts(self):
        w, d, h = self.width, self.depth, self.height
        out = []
        for x in (-w / 2 + 0.03, w / 2 - 0.03):
            out.append(("fz4_wood", cylinder([x, 0.0, d - 0.02], [x, h, 0.03], 0.02, 8)))
            out.append(("fz4_wood", cylinder([x, 0.0, 0.02], [x, h * 0.9, 0.02], 0.015, 8)))
        for k in range(3):
            y = 0.2 + 0.32 * k
            dd = d * (1 - (y / h) * 0.8)
            out.append(("fz4_wood", box([0, y, dd / 2 + 0.02], [w - 0.02, 0.025, dd])))
        return out


@dataclass
class Fz4HighTable:
    """原木高腳桌：淺木桌面、細腳（兒童角落，照片 #4440）。原點在桌面正下方地面，長邊沿 x。"""
    width: float = 1.2
    depth: float = 0.5
    height: float = 1.0

    def parts(self):
        w, d, h = self.width, self.depth, self.height
        out = [("fz4_wood", box([0, h - 0.015, 0], [w, 0.03, d]))]
        for x in (-w / 2 + 0.05, w / 2 - 0.05):
            for z in (-d / 2 + 0.05, d / 2 - 0.05):
                out.append(("fz4_wood", cylinder([x, 0, z], [x, h - 0.03, z], 0.022, 8)))
        out.append(("fz4_wood", box([0, 0.4, 0], [w - 0.1, 0.025, 0.04])))
        return out


@dataclass
class Fz4Stool:
    """黃色鐵製高腳椅：方形椅面、四根細腳加腳環（照片 #4440）。"""
    height: float = 0.65

    def parts(self):
        h = self.height
        out = [("fz4_stool", box([0, h - 0.015, 0], [0.34, 0.03, 0.34]))]
        for x in (-0.14, 0.14):
            for z in (-0.14, 0.14):
                out.append(("fz4_stool", cylinder([x * 1.3, 0, z * 1.3], [x, h - 0.03, z], 0.014, 8)))
        out.append(("fz4_stool", box([0, 0.28, 0], [0.3, 0.02, 0.3])))
        return out


@dataclass
class Fz4Fan:
    """牆上的紙扇裝飾：圓盤加中心金色圓（兒童角落，照片 #4300、#4400）。背面貼牆，正面朝 +z，width＝直徑。"""
    width: float = 0.5
    y0: float = 2.0
    mat: str = "fz4_fan_a"

    def parts(self):
        r = self.width / 2
        return [(self.mat, cylinder([0, self.y0, 0], [0, self.y0, 0.02], r, 16)), ("fz4_fan_gold", cylinder([0, self.y0, 0.02], [0, self.y0, 0.03], r * 0.3, 12))]


@dataclass
class Fz4MeetTable:
    """討論室長木桌：淺木桌面、黑色鋼腳（照片 #4680、#4620）。原點在桌面正下方地面，長邊沿 x。"""
    width: float = 1.6
    depth: float = 0.8
    height: float = 0.74

    def parts(self):
        w, d, h = self.width, self.depth, self.height
        out = [("fz4_meet_top", box([0, h - 0.015, 0], [w, 0.03, d]))]
        for x in (-w / 2 + 0.12, w / 2 - 0.12):
            out.append(("black_metal", box([x, h / 2, 0], [0.05, h - 0.03, 0.05])))
            out.append(("black_metal", box([x, 0.015, 0], [0.05, 0.03, d - 0.2])))
        return out


@dataclass
class Fz4ArmChair:
    """討論室米色扶手椅：米色軟墊椅面與椅背、木色扶手與腳（照片 #4620、#4680）。正面朝 +z。"""

    def parts(self):
        out = [("fz4_meet_seat", box([0, 0.45, 0.0], [0.5, 0.06, 0.46])), ("fz4_meet_seat", box([0, 0.72, -0.21], [0.46, 0.4, 0.05]))]
        for x in (-0.26, 0.26):
            out.append(("fz4_meet_wood", box([x, 0.58, 0.0], [0.04, 0.04, 0.46])))
            for z in (-0.2, 0.2):
                out.append(("fz4_meet_wood", cylinder([x * 0.9, 0, z], [x, 0.45, z], 0.02, 8)))
        return out


def _rrect(w, d, r, n=5):
    """圓角矩形的頂點（x, z）：每個角 n 點。"""
    pts = []
    for cx, cz, a0 in ((w / 2 - r, d / 2 - r, 0), (-w / 2 + r, d / 2 - r, 90), (-w / 2 + r, -d / 2 + r, 180), (w / 2 - r, -d / 2 + r, 270)):
        for k in range(n):
            a = np.radians(a0 + 90 * k / (n - 1))
            pts.append((cx + r * np.cos(a), cz + r * np.sin(a)))
    return pts


def _slab(pts, y0, y1):
    return _hull([(x, y, z) for y in (y0, y1) for x, z in pts])


@dataclass
class Fz4ShellChair:
    """黃色塑膠一體殼椅：圓角椅面、弧形包覆椅背（多段曲面）、灰色鋼管斜腳（照片 #300、#3700）。正面朝 +z，椅背在 -z。"""
    parts_back: int = 8

    def seat_back(self):
        out = [("fz4_chair_yellow", _slab(_rrect(0.44, 0.42, 0.1), 0.43, 0.465)),
               ("fz4_chair_yellow", _slab([(x * 0.85, z) for x, z in _rrect(0.44, 0.42, 0.1)], 0.405, 0.435))]
        R, amax, n = 0.5, np.radians(38), self.parts_back
        zb = -0.2
        for i in range(n):
            a0, a1 = -amax + 2 * amax * i / n, -amax + 2 * amax * (i + 1) / n
            pts = []
            for a in (a0, a1):
                top = 0.88 - 0.07 * (abs(a) / amax) ** 2
                for y in (0.5, top):
                    for rr in (R - 0.012, R + 0.012):
                        pts.append((rr * np.sin(a), y, zb + R - rr * np.cos(a) - 0.12 * (y - 0.5)))
            out.append(("fz4_chair_yellow", _hull(pts)))
        out.append(("fz4_chair_yellow", _hull([(x, y, z) for x in (-0.07, 0.07) for y in (0.43, 0.6) for z in (-0.21, -0.17)])))
        return out

    def legs(self):
        out = []
        for x in (-0.19, 0.19):
            for z0, z1 in ((0.17, 0.25), (-0.17, -0.26)):
                out.append(("fz4_chair_leg", cylinder([x, 0.43, z0], [x * 1.12, 0.0, z1], 0.011, 8)))
            out.append(("fz4_chair_leg", cylinder([x * 1.12, 0.03, -0.26], [x * 1.12, 0.03, 0.25], 0.011, 8)))
        out.append(("fz4_chair_leg", cylinder([-0.21, 0.28, 0.21], [0.21, 0.28, 0.21], 0.01, 8)))
        out.append(("fz4_chair_leg", cylinder([-0.21, 0.28, -0.21], [0.21, 0.28, -0.21], 0.01, 8)))
        return out

    def parts(self):
        return self.seat_back() + self.legs()


@dataclass
class Fz4TableStack:
    """收納的梯形桌：下面一張正放、上面一張倒過來放（桌面對桌面、腳朝上）（照片 #100、#300、#220）。原點在下桌桌面正下方地面，長邊在 -z。"""
    width: float = 1.35
    depth: float = 0.58
    back: float = 0.9
    height: float = 0.74

    def parts(self):
        out = []
        for mat, m in Fz4Desk(self.width, self.depth, self.back, self.height).parts():
            out.append((mat, m))
            f = m.copy()
            v = m.vertices
            f.vertices = np.c_[-v[:, 0], 2 * self.height - v[:, 1], v[:, 2]]
            out.append((mat, f))
        return out


@dataclass
class Fz4ChairStack:
    """疊放的黃色殼椅：n 張一張套一張，往上、往後挪一點，最下面那張有腳（後方收納）。正面朝 +z。"""
    n: int = 4

    def parts(self):
        out = Fz4ShellChair().legs()
        for k in range(self.n):
            for mat, m in Fz4ShellChair().seat_back():
                m = m.copy()
                m.apply_translation([0, 0.11 * k, -0.025 * k])
                out.append((mat, m))
        return out


@dataclass
class Fz4ScreenStand:
    """落地活動架上的螢幕：黑框深色玻璃、細鋼管立柱、底座帶輪（照片 #2200、#2900、#1500）。螢幕在 z=0 平面、正面朝 +z，架子往 -z 伸。"""
    width: float = 1.9
    height: float = 1.2
    y0: float = 0.5
    posts: int = 2

    def parts(self):
        w, h, y0 = self.width, self.height, self.y0
        out = [("fz4_tv_black", box([0, y0 + h / 2, 0.0], [w, h, 0.06])), ("fz4_tv_screen", box([0, y0 + h / 2, 0.032], [w - 0.06, h - 0.06, 0.004]))]
        xs = [-w * 0.3, w * 0.3] if self.posts == 2 else [0.0]
        for x in xs:
            out.append(("fz4_stand", box([x, (y0 + 0.12) / 2, -0.12], [0.05, y0 + 0.12, 0.05])))
            out.append(("fz4_stand", box([x, 0.06, -0.3], [0.05, 0.05, 0.62])))
            for z in (-0.55, -0.05):
                out.append(("black_metal", box([x, 0.025, z], [0.05, 0.05, 0.05])))
        out.append(("fz4_stand", box([0, y0 + 0.1, -0.1], [w * 0.7 if self.posts == 2 else 0.1, 0.05, 0.1])))
        return out


@dataclass
class Fz4ProjScreen:
    """南牆投影布幕：白色上蓋、黑邊、深灰色布幕（照片 #3300、#1500）。背面貼牆，正面朝 +z。"""
    width: float = 2.4
    height: float = 1.75
    y0: float = 0.5

    def parts(self):
        w, h, y0 = self.width, self.height, self.y0
        return [("fz4_tv_black", box([0, y0 + h / 2, 0.02], [w + 0.08, h + 0.08, 0.04])), ("fz4_pscreen", box([0, y0 + h / 2, 0.045], [w, h, 0.01])),
                ("fz4_wframe", box([0, y0 + h + 0.1, 0.07], [w + 0.1, 0.14, 0.14]))]


@dataclass
class Fz4DownlightRow:
    """降板上的筒燈一排：白色圓盤嵌在降板底面（照片 #2500）。n 盞、間距 spacing，沿本地 x。"""
    n: int = 4
    spacing: float = 1.2
    y: float = 2.4

    def parts(self):
        return [("fz4_downlight", cylinder([(k - (self.n - 1) / 2) * self.spacing, self.y - 0.012, 0], [(k - (self.n - 1) / 2) * self.spacing, self.y, 0], 0.065, 14)) for k in range(self.n)]


@dataclass
class Fz4Sensor:
    """天花板上的白色無線基地台／感測器（照片 #2500、#3300）。"""
    y: float = 2.4

    def parts(self):
        return [("fz4_ac_body", box([0, self.y - 0.04, 0], [0.3, 0.07, 0.2])), ("fz4_ac_vent", box([0, self.y - 0.078, 0], [0.12, 0.01, 0.05]))]


@dataclass
class Fz4Speaker:
    """黑色壁掛喇叭（照片 #2500、#3100）。背面貼牆，正面朝 +z。"""
    y0: float = 2.05

    def parts(self):
        return [("black_metal", box([0, self.y0 + 0.11, 0.075], [0.16, 0.22, 0.15]))]


@dataclass
class Fz4Bunting:
    """三角旗串：細繩垂成弧線、掛著交錯米黃／橙色三角旗（照片 #4440、#4500）。背面貼牆，正面朝 +z，width 是兩端距離。"""
    width: float = 2.4
    y0: float = 2.2
    n: int = 9
    mat: str = "fz4_flag_a"

    def parts(self):
        out = []
        sag = lambda t: 0.1 * (1 - (2 * t - 1) ** 2)
        for i in range(self.n):
            t0 = i / self.n
            t1 = (i + 1) / self.n
            x0, x1 = -self.width / 2 + t0 * self.width, -self.width / 2 + t1 * self.width
            out.append(("fz4_string", cylinder([x0, self.y0 + sag(t0), 0.02], [x1, self.y0 + sag(t1), 0.02], 0.004, 4)))
            xm, ym = (x0 + x1) / 2, self.y0 + sag((t0 + t1) / 2)
            out.append((self.mat if i % 2 == 0 else "fz4_flag_b", _hull([(x, y, z) for x, y in ((x0 + 0.02, ym), (x1 - 0.02, ym), (xm, ym - 0.2)) for z in (0.02, 0.025)])))
        return out


@dataclass
class Fz4ExitSign:
    """綠色出口燈（照片 #5100）。背面貼牆，正面朝 +z。"""

    def parts(self):
        return [("fz4_exit", box([0, 2.3, 0.03], [0.42, 0.17, 0.06]))]


@dataclass
class Fz4Cloud:
    """牆上的白色雲朵貼飾（照片 #4300、#5100）。背面貼牆，正面朝 +z。"""
    width: float = 0.35
    y0: float = 1.55

    def parts(self):
        s = self.width
        return [("fz4_cloud", cylinder([x * s, self.y0 + y * s, 0], [x * s, self.y0 + y * s, 0.015], r * s, 14)) for x, y, r in ((-0.25, 0.0, 0.25), (0.0, 0.1, 0.32), (0.27, 0.0, 0.25), (0.0, -0.05, 0.28))]


Fz4WallAC.no_fit = True
Fz4DownlightRow.no_fit = True
Fz4Sensor.no_fit = True
Fz4Speaker.no_fit = True
Fz4Bunting.no_fit = True
Fz4ExitSign.no_fit = True
Fz4Cloud.no_fit = True
Fz4ProjScreen.no_fit = True
Fz4ScreenStand.no_fit = True
Fz4Window.no_fit = True
Fz4Tv.no_fit = True
Fz4Panel.no_fit = True
Fz4ClosedDoor.no_fit = True
Fz4TableStack.no_fit = True
Fz4ChairStack.no_fit = True
Fz4LineLight.no_fit = True


@dataclass
class Fz4FireBox:
    """紅色滅火器箱：紅色箱體、白色小標、玻璃窗（照片 #5220）。背面貼牆，正面朝 +z。"""
    y0: float = 1.0

    def parts(self):
        y = self.y0
        return [("fz4_red", box([0, y + 0.28, 0.07], [0.36, 0.56, 0.14])), ("fz4_exit_white", box([0, y + 0.3, 0.145], [0.2, 0.3, 0.005])),
                ("fz4_red", box([0, y + 0.45, 0.15], [0.3, 0.08, 0.01]))]


@dataclass
class Fz4UmbrellaStand:
    """傘架：灰色圓筒，插著幾把傘（照片 #5220）。"""

    def parts(self):
        out = [("fz4_stand", cylinder([0, 0, 0], [0, 0.55, 0], 0.13, 14))]
        for dx, dz, c in ((-0.05, 0.02, "fz4_flag_b"), (0.05, -0.03, "fz4_stool"), (0.0, 0.06, "fz4_rk_blue")):
            out.append((c, cylinder([dx, 0.4, dz], [dx * 1.5, 0.95, dz * 1.5], 0.02, 6)))
        return out


Fz4FireBox.no_fit = True
Fz4UmbrellaStand.no_fit = True


@dataclass
class Fz4Lectern:
    """放筆電的講台：靠牆、面向牆的矮桌（淺灰桌面、兩側板、上面一台筆電），非面向觀眾。原點在桌面正下方地面，正面（面牆）朝 +z。"""
    width: float = 1.1
    depth: float = 0.55
    height: float = 0.85

    def parts(self):
        w, d, h = self.width, self.depth, self.height
        out = [("fz4_meet_top", box([0, h - 0.02, 0], [w, 0.04, d]))]
        for x in (-w / 2 + 0.02, w / 2 - 0.02):
            out.append(("black_metal", box([x, (h - 0.04) / 2, 0], [0.04, h - 0.04, d - 0.04])))
        out.append(("black_metal", box([0, 0.4, d / 2 - 0.03], [w - 0.08, 0.6, 0.02])))
        out.append(("black_metal", box([0.0, h + 0.01, 0.05], [0.34, 0.02, 0.24])))
        out.append(("black_metal", box([0.0, h + 0.13, 0.16], [0.34, 0.22, 0.015])))
        return out


Fz4Lectern.no_fit = True


@dataclass
class Fz4WallTv:
    """壁掛電視：黑色邊框、深色螢幕（照片 #1608、#708）。原點在牆面、底邊下方地面，正面朝 +z；底離地 y0。"""
    width: float = 1.25
    height: float = 0.72
    y0: float = 1.15
    on_wall = True

    def parts(self):
        w, h, y0 = self.width, self.height, self.y0
        return [
            ("fz4_tv_bezel", box([0, y0 + h / 2, 0.025], [w, h, 0.05])),
            ("fz4_tv_glass", box([0, y0 + h / 2, 0.052], [w - 0.05, h - 0.05, 0.004])),
        ]
