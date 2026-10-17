"""預覽畫面：左彩色、右深度色圖、下方狀態列，警告疊在彩色左上。中文用 Pillow 畫，OpenCV 視窗顯示。"""

from __future__ import annotations

import functools

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scan.health import Warn

FONT_CANDIDATES = (
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
)
PANE_W, PANE_H, STATUS_H = 640, 360, 150
WIN_NAME = "scan record"


@functools.lru_cache(maxsize=8)
def font(size: int):
    for p in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def cjk_font_available() -> bool:
    return getattr(font(24), "path", None) in FONT_CANDIDATES


def depth_colormap(depth_mm: np.ndarray, max_mm: int = 6000) -> np.ndarray:
    scaled = np.clip(depth_mm.astype(np.float32) * (255.0 / max_mm), 0, 255).astype(np.uint8)
    img = cv2.applyColorMap(scaled, cv2.COLORMAP_TURBO)
    img[depth_mm == 0] = 0
    return img


def compose(color_bgr, depth_mm, lines: list[str], warns: list[Warn], recording: str | None) -> np.ndarray:
    canvas = np.zeros((PANE_H + STATUS_H, PANE_W * 2, 3), np.uint8)
    if color_bgr is not None:
        canvas[:PANE_H, :PANE_W] = cv2.resize(color_bgr, (PANE_W, PANE_H), interpolation=cv2.INTER_AREA)
    if depth_mm is not None:
        canvas[:PANE_H, PANE_W:] = cv2.resize(
            depth_colormap(depth_mm), (PANE_W, PANE_H), interpolation=cv2.INTER_NEAREST
        )
    img = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(img)
    if recording:
        draw.text((16, PANE_H + 8), f"● 錄影中：{recording}　（空白鍵結束這段，Q 離開）", font=font(24), fill=(255, 70, 70))
    else:
        draw.text((16, PANE_H + 8), "待機中（空白鍵開始錄一段，Q 離開）", font=font(24), fill=(200, 200, 200))
    y = PANE_H + 46
    for line in lines:
        draw.text((16, y), line, font=font(18), fill=(230, 230, 230))
        y += 30
    for k, w in enumerate(warns):
        x0, y0 = 12, 12 + k * 44
        box = draw.textbbox((x0 + 8, y0 + 4), w.text, font=font(26))
        draw.rectangle((x0, y0, box[2] + 8, box[3] + 6), fill=(180, 0, 0))
        draw.text((x0 + 8, y0 + 4), w.text, font=font(26), fill=(255, 255, 255))
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


class PreviewWindow:
    def __init__(self) -> None:
        if not cjk_font_available():
            print("找不到中文字型（FONT_CANDIDATES 都讀不到），預覽畫面的中文會變成方塊")
        cv2.namedWindow(WIN_NAME, cv2.WINDOW_AUTOSIZE)

    def show(self, img: np.ndarray) -> None:
        cv2.imshow(WIN_NAME, img)

    def poll_key(self) -> str | None:
        k = cv2.waitKey(1) & 0xFF
        if k == 32:
            return "toggle"
        if k in (ord("q"), ord("Q"), 27):
            return "quit"
        return None

    def close(self) -> None:
        cv2.destroyWindow(WIN_NAME)
        cv2.waitKey(1)
