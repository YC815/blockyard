"""走廊吧台區（高腳桌）兩面切線牆的補件：照片背板（片段裡的 PhotoBox）截不到的那一角用單色板補。
原點在板子正面中間正下方的地面、正面朝 +z、單位公尺。材質名以 corrOffice_ 開頭。"""

from __future__ import annotations

from dataclasses import dataclass

import trimesh

from scan.game.mesh import box

Part = tuple[str, trimesh.Trimesh]


@dataclass
class CorrOfficeFill:
    """背板補色板：照片背板下緣被高腳桌、高腳椅擋住、不能截的那一塊，用照片量的顏色補（照片 #5700）。"""

    width: float = 0.92
    height: float = 0.9
    depth: float = 0.02
    y0: float = 0.0
    mat: str = "corrOffice_fill"

    def parts(self) -> list[Part]:
        return [(self.mat, box([0, self.y0 + self.height / 2, -self.depth / 2], [self.width, self.height, self.depth]))]


CorrOfficeFill.no_fit = True
