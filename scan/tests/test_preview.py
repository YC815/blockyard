import numpy as np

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
