"""預覽畫面：左彩色、右深度色圖、下方狀態列，警告疊在彩色左上。中文用 Pillow 畫，OpenCV 視窗顯示。"""

from __future__ import annotations

import functools
import json
import os
import time
from pathlib import Path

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


def _atomic_write(path: Path, data: bytes) -> None:
    """寫暫存再 os.replace，讀的人不會看到寫一半的檔；權限放寬（root 寫的，一般使用者要讀得到）。"""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def write_done(ui_dir: Path, summary: str, exit_code: int) -> None:
    """結束時最後一次寫 status.json：{done: true, summary, exit_code}。"""
    Path(ui_dir).mkdir(parents=True, exist_ok=True)
    status = {"pid": os.getpid(), "done": True, "summary": summary, "exit_code": exit_code, "updated": time.time()}
    _atomic_write(Path(ui_dir) / "status.json", json.dumps(status, ensure_ascii=False).encode())


class FileWindow:
    """和 PreviewWindow 同介面，但不開視窗：預覽寫成 <dir>/preview.jpg，指令從 <dir>/control 讀，狀態寫 <dir>/status.json。
    給管理頁用（root 行程沒辦法開視窗）。dir 由一般使用者建，root 寫進去的檔都開成 644，control 由一般使用者寫、root 刪。"""

    def __init__(self, ui_dir: Path, status_fn=None, image_interval: float = 0.2, status_interval: float = 1.0) -> None:
        self.dir = Path(ui_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.status_fn = status_fn
        self.image_interval, self.status_interval = image_interval, status_interval
        self._last_image = self._last_status = float("-inf")
        (self.dir / "control").unlink(missing_ok=True)  # 上一次殘留的指令不算數

    def show(self, img: np.ndarray) -> None:
        now = time.monotonic()
        if now - self._last_image >= self.image_interval:
            self._last_image = now
            ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])
            if ok:
                _atomic_write(self.dir / "preview.jpg", buf.tobytes())
        if now - self._last_status >= self.status_interval:
            self._last_status = now
            self.write_status()

    def write_status(self) -> None:
        status = {"pid": os.getpid(), "recording": None, "seconds": 0, "frames": 0, "drops": 0, "warns": [], "error": None}
        if self.status_fn:
            status.update(self.status_fn())
        status["updated"] = time.time()
        _atomic_write(self.dir / "status.json", json.dumps(status, ensure_ascii=False).encode())

    def poll_key(self) -> str | None:
        f = self.dir / "control"
        try:
            cmd = f.read_text().strip()
            f.unlink(missing_ok=True)
        except OSError:
            return None
        return cmd if cmd in ("toggle", "quit") else None

    def close(self) -> None:
        pass
