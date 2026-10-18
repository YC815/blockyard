import numpy as np
import pytest

from scan import preview
from scan.health import Warn
from scan.preview import PANE_H, PANE_W, STATUS_H, compose, depth_colormap


def test_compose_shape_and_panes():
    color = np.full((720, 1280, 3), 200, np.uint8)
    depth = np.full((480, 848), 2000, np.uint16)
    img = compose(color, depth, ["一", "二", "三"], [], "2F-01")
    assert img.shape == (PANE_H + STATUS_H, PANE_W * 2, 3)
    assert img[PANE_H // 2, PANE_W // 2].tolist() == [200, 200, 200]
    assert img[PANE_H // 2, PANE_W + PANE_W // 2].any()


def test_compose_handles_missing_inputs():
    img = compose(None, None, [], [], None)
    assert img.shape == (PANE_H + STATUS_H, PANE_W * 2, 3)


def test_warning_box_is_red():
    img = compose(np.zeros((360, 640, 3), np.uint8), None, [], [Warn("fast", "轉太快")], None)
    b, g, r = img[16, 14].tolist()
    assert r > 150 and g < 50 and b < 50


def test_all_warnings_drawn():
    warns = [Warn(f"k{i}", "警告") for i in range(8)]
    img = compose(np.zeros((360, 640, 3), np.uint8), None, [], warns, None)
    for k in range(8):
        b, g, r = img[16 + k * 44, 14].tolist()
        assert r > 150 and g < 50 and b < 50, f"第 {k} 條警告沒有畫出來"


def test_warning_text_is_white():
    img = compose(np.zeros((360, 640, 3), np.uint8), None, [], [Warn("fast", "轉太快")], None)
    region = img[12:50, 12:120]
    assert (region > 240).all(axis=2).any()


def test_status_text_is_drawn():
    img = compose(None, None, ["狀態一", "狀態二", "狀態三"], [], "2F-01　00:05")
    title = img[PANE_H + 8 : PANE_H + 40, :PANE_W]
    assert ((title[..., 2] > 200) & (title[..., 1] < 120) & (title[..., 0] < 120)).any()
    lines = img[PANE_H + 46 : PANE_H + 140]
    assert (lines > 200).all(axis=2).any()
    idle = compose(None, None, [], [], None)[PANE_H + 8 : PANE_H + 40, :PANE_W]
    assert (idle > 180).all(axis=2).any()


def test_depth_colormap_zero_is_black():
    c = depth_colormap(np.array([[0, 3000]], np.uint16))
    assert c[0, 0].tolist() == [0, 0, 0]
    assert c[0, 1].any()


def test_font_fallback(monkeypatch):
    monkeypatch.setattr(preview, "FONT_CANDIDATES", ("/nonexistent.ttc",))
    preview.font.cache_clear()
    try:
        assert preview.font(20).size == 20
        assert preview.cjk_font_available() is False
    finally:
        preview.font.cache_clear()


def test_font_skips_unloadable_candidate(monkeypatch, tmp_path):
    bad = tmp_path / "bad.ttc"
    bad.write_text("not a font")
    monkeypatch.setattr(preview, "FONT_CANDIDATES", (str(bad), "/System/Library/Fonts/STHeiti Medium.ttc"))
    preview.font.cache_clear()
    try:
        assert preview.font(20).path == "/System/Library/Fonts/STHeiti Medium.ttc"
    finally:
        preview.font.cache_clear()


# ---- 警告區不能蓋到狀態列：警告方塊的底色 (180, 0, 0) RGB = (0, 0, 180) BGR，狀態列裡沒有這個顏色 ----

ALL_KINDS = [  # 錄影中可能出現的每一種警告，字串照實際會顯示的寫（error 由 record 加在最前面）
    Warn("error", "相機錯誤：USB 掉了"),
    Warn("noframe", "12 秒沒收到影像：color 格式是 RGB，不是 MJPG"),
    Warn("fast", "轉太快（115°/s），放慢"),
    Warn("blur", "畫面太糊：走慢一點或開燈"),
    Warn("depth", "深度太少（10%）：太近、太空曠或對著玻璃"),
    Warn("drop", "掉幀了（累計 12）"),
    Warn("backlog", "寫檔來不及（積壓 150/300）"),
    Warn("disk", "磁碟只剩 5 GB"),
    Warn("thermal", "降頻：CPU 速度上限 70%"),
]


def _warn_box_mask(img: np.ndarray) -> np.ndarray:
    return (img == (0, 0, 180)).all(axis=2)


def _box_tops(column: np.ndarray) -> list[int]:
    """一欄由上往下，每一段連續 True 的第一列。"""
    return np.flatnonzero(np.diff(np.concatenate(([0], column.astype(int)))) == 1).tolist()


def test_every_kind_of_warning_at_once_stays_above_status_bar():
    assert len(ALL_KINDS) == 9
    img = compose(np.zeros((360, 640, 3), np.uint8), None, ["狀態一", "狀態二", "狀態三"], ALL_KINDS, "2F-01　00:05")
    boxes = _warn_box_mask(img)
    assert not boxes[PANE_H:].any(), "警告方塊蓋到狀態列了"
    assert len(_box_tops(boxes[:PANE_H, 14])) == len(ALL_KINDS), "九條警告要各自一個方塊、彼此不重疊"


@pytest.mark.parametrize("n", [1, 8, 9, 10, 13, 14, 20])
def test_warning_stack_never_reaches_status_bar(n):
    warns = [Warn(f"k{i}", "gjpqy，轉太快（12°/s）") for i in range(n)]  # 有下伸部的字：方塊最高
    img = compose(np.zeros((360, 640, 3), np.uint8), None, ["狀態一", "狀態二", "狀態三"], warns, None)
    boxes = _warn_box_mask(img)
    assert not boxes[PANE_H:].any(), f"{n} 條警告蓋到狀態列了"
    if n <= 13:  # 再多（字級縮到底了）就只保證不蓋到狀態列，方塊之間會貼在一起
        assert len(_box_tops(boxes[:PANE_H, 14])) == n, f"{n} 條警告的方塊疊在一起了"


def test_eight_warnings_keep_the_original_layout():
    """8 條以內版面不變（列距 44）：現場看慣的樣子不能因為多了第 9 種警告而改掉。"""
    warns = [Warn(f"k{i}", "轉太快") for i in range(8)]
    boxes = _warn_box_mask(compose(np.zeros((360, 640, 3), np.uint8), None, [], warns, None))
    assert _box_tops(boxes[:PANE_H, 14]) == [12 + 44 * k for k in range(8)]
