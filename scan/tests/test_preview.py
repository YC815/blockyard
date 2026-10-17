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


def test_depth_colormap_zero_is_black():
    c = depth_colormap(np.array([[0, 3000]], np.uint16))
    assert c[0, 0].tolist() == [0, 0, 0]
    assert c[0, 1].any()


def test_font_fallback(monkeypatch):
    monkeypatch.setattr(preview, "FONT_CANDIDATES", ("/nonexistent.ttc",))
    preview.font.cache_clear()
    try:
        assert preview.font(20) is not None
    finally:
        preview.font.cache_clear()
