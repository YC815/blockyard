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
WARN_TOP, WARN_SIZE, WARN_MIN_SIZE = 12, 26, 12  # 警告方塊從彩色窗格左上往下排；字級 26 起跳，擠不下才縮小
WARN_PAD_TOP, WARN_PAD_BOTTOM, WARN_GAP = 4, 6, 5  # 方塊裡文字上方、下方留的邊，和方塊之間至少要有的空隙


@functools.lru_cache(maxsize=32)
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


def warn_layout(n: int) -> tuple[int, int]:
    """n 條警告的 (字級, 列距)。由上往下排，最後一條也要整個落在彩色窗格（PANE_H）以內，不蓋到下面的狀態列。
    8 條以內是 26 號字、列距 44（原樣）；更多就把字級往下縮，縮到底還擠不下才壓縮列距（方塊會疊在一起，但仍不碰狀態列）。"""
    for size in range(WARN_SIZE, WARN_MIN_SIZE - 1, -1):
        ascent, descent = font(size).getmetrics()
        box_h = WARN_PAD_TOP + ascent + descent + WARN_PAD_BOTTOM  # 方塊最高的情況
        pitch = min(size + 18, (PANE_H - 1 - WARN_TOP - box_h) // max(n - 1, 1))  # 最後一個方塊的最後一列 <= PANE_H - 1
        if pitch >= box_h + WARN_GAP:
            break
    return size, pitch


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
    size, pitch = warn_layout(len(warns))
    for k, w in enumerate(warns):
        x0, y0 = 12, WARN_TOP + k * pitch
        box = draw.textbbox((x0 + 8, y0 + WARN_PAD_TOP), w.text, font=font(size))
        draw.rectangle((x0, y0, box[2] + 8, box[3] + WARN_PAD_BOTTOM), fill=(180, 0, 0))
        draw.text((x0 + 8, y0 + WARN_PAD_TOP), w.text, font=font(size), fill=(255, 255, 255))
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
