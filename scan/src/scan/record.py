"""scan record：備援錄影。相機執行緒取幀 → 有界佇列 → 寫檔執行緒；主執行緒顯示預覽與警告。"""

from __future__ import annotations

import queue
import signal
import subprocess
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

from scan.frames import Camera, CameraError, FrameBundle, ImuSample
from scan.health import Health, SystemPoller, Warn
from scan.owner import chown_back
from scan.paths import DATA
from scan.rawfmt import FrameRow, SegmentWriter

TOOL_VERSION = "scan record 0.1"
BEEP_SOUND = "/System/Library/Sounds/Basso.aiff"


def now_us() -> int:
    return int(time.time() * 1e6)


@dataclass
class RecordConfig:
    out_root: Path
    queue_frames: int = 300  # 30 fps 約 10 秒的緩衝
    writers: int = 3


class Recorder:
    def __init__(self, cam: Camera, cfg: RecordConfig, health: Health | None = None):
        self.cam = cam
        self.cfg = cfg
        self.health = health or Health()
        self.health.capacity = cfg.queue_frames
        self.error: str | None = None
        self._queue: queue.Queue = queue.Queue(maxsize=cfg.queue_frames)
        self._seg: SegmentWriter | None = None
        self._seg_name: str | None = None
        self._seg_lock = threading.Lock()
        self._next_idx = 0
        self._seg_stats = {"frames": 0, "drops": 0}
        self._seg_t0 = 0.0
        self._latest: FrameBundle | None = None
        self._stop = threading.Event()
        self._t0_dev_us: int | None = None
        self._last_imu_us = {"accel": -1, "gyro": -1}
        self._threads: list[threading.Thread] = []

    def start(self, segment: str | None = None) -> None:
        self.calib, self.info, self.settings = self.cam.open()
        if segment:
            self.begin_segment(segment)
        cam_thread = threading.Thread(target=self._camera_loop, name="camera", daemon=True)
        writers = [
            threading.Thread(target=self._writer_loop, name=f"writer-{i}", daemon=True)
            for i in range(self.cfg.writers)
        ]
        self._threads = [cam_thread, *writers]
        for t in self._threads:
            t.start()

    def stop(self) -> dict | None:
        summary = self.end_segment()
        self._stop.set()
        if self._threads:
            self._threads[0].join(timeout=3)
            for _ in self._threads[1:]:
                self._queue.put(None)
            for t in self._threads[1:]:
                t.join(timeout=10)
        self.cam.close()
        return summary

    @property
    def recording(self) -> str | None:
        return self._seg_name

    @property
    def finished(self) -> bool:
        return self.cam.finished

    def latest(self) -> FrameBundle | None:
        return self._latest

    def label(self, now: float) -> str | None:
        """預覽狀態列用：「段名　mm:ss」（這段已錄多久，捨去到秒）；沒在錄回傳 None。"""
        name = self._seg_name
        if name is None:
            return None
        mm, ss = divmod(max(0, int(now - self._seg_t0)), 60)
        return f"{name}　{mm:02d}:{ss:02d}"

    def begin_segment(self, name: str) -> Path:
        with self._seg_lock:
            if self._seg is not None:
                raise RuntimeError("已經在錄了")
            meta = {"device": asdict(self.info), "settings": self.settings, "tool": TOOL_VERSION}
            self._seg = SegmentWriter(self.cfg.out_root, name, self.calib, meta)
            self._seg_name = name
            self._next_idx = 0
            self._seg_stats = {"frames": 0, "drops": 0}
            self._seg_t0 = time.monotonic()
            self._seg.event(now_us(), "begin", name)
            return self._seg.path

    def end_segment(self) -> dict | None:
        with self._seg_lock:
            seg, self._seg, self._seg_name = self._seg, None, None
            stats = dict(self._seg_stats)
        if seg is None:
            return None
        self._queue.join()  # 等這段排隊中的幀寫完
        summary = {
            **stats,
            "seconds": round(time.monotonic() - self._seg_t0, 2),
            "error": self.error,
            "path": str(seg.path),
        }
        seg.event(now_us(), "end")
        seg.close(summary)
        return summary

    def _camera_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._camera_step()
            except Exception as e:  # 相機、IMU 寫檔出錯都不讓執行緒死掉：記下錯誤給畫面顯示，稍等再試
                self.error = f"相機錯誤：{e}"
                self._stop.wait(1.0)

    def _camera_step(self) -> None:
        b = self.cam.read(200)
        t = time.monotonic()
        if b is not None and self._t0_dev_us is None:
            self._t0_dev_us = b.color.dev_us
        accel, gyro = self.cam.drain_imu()
        accel, gyro = self._filter_imu("accel", accel), self._filter_imu("gyro", gyro)
        self.health.on_imu(t, accel, gyro)
        if b is not None:
            self.health.on_frame(t, b.index)
            self._latest = b
        with self._seg_lock:
            seg = self._seg
            if seg is not None:
                seg.write_imu("accel", accel)
                seg.write_imu("gyro", gyro)
                if b is not None:
                    self._enqueue(seg, b, t)
        self.health.backlog = self._queue.qsize()

    def _enqueue(self, seg: SegmentWriter, b: FrameBundle, t: float) -> None:
        idx = self._next_idx
        self._next_idx += 1
        try:
            self._queue.put_nowait((seg, idx, b))
            self._seg_stats["frames"] += 1
        except queue.Full:
            self._seg_stats["drops"] += 1
            self.health.on_drop(t)

    def _writer_loop(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is None:
                    return
                seg, idx, b = item
                row = FrameRow(idx, b.color.dev_us, b.depth.dev_us, b.color.global_us, b.depth.global_us, b.color.sys_us)
                n = seg.write_frame(row, b.color_jpeg, b.depth_mm)
                self.health.on_written(time.monotonic(), n)
            except Exception as e:  # 壞一幀不能讓寫檔執行緒死掉，否則 end_segment() 的 join() 和 stop() 的 put() 會永遠卡住
                self.error = f"寫檔失敗：{e}"
            finally:
                self._queue.task_done()

    def _filter_imu(self, kind: str, samples: list[ImuSample]) -> list[ImuSample]:
        """丟掉上一輪殘留的舊樣本（OrbbecSDK_v2#189）與時間倒退的樣本；第一個影像幀到之前全丟。"""
        t0 = self._t0_dev_us
        if t0 is None:
            return []
        last = self._last_imu_us[kind]
        out = []
        for s in samples:
            if s.t_dev_us < t0 - 1_000_000 or s.t_dev_us <= last:
                continue
            out.append(s)
            last = s.t_dev_us
        self._last_imu_us[kind] = last
        return out


class Beeper:
    """警告提示音：同一種警告至少隔 interval_s 秒才再響；一次最多響一聲。"""

    def __init__(self, play=None, interval_s: float = 3.0):
        self.play = play or _afplay
        self.interval = interval_s
        self._last: dict[str, float] = {}

    def update(self, warns: list[Warn], t: float) -> None:
        for w in warns:
            if t - self._last.get(w.key, float("-inf")) >= self.interval:
                self._last[w.key] = t
                self.play()
                return


def _afplay() -> None:
    try:
        subprocess.Popen(["afplay", BEEP_SOUND], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def preview_images(b: FrameBundle | None):
    """半解析度解碼 JPEG（省 CPU），深度原樣回傳。"""
    if b is None:
        return None, None
    bgr = cv2.imdecode(np.frombuffer(b.color_jpeg, np.uint8), cv2.IMREAD_REDUCED_COLOR_2)
    return bgr, b.depth_mm


def current_warns(rec: Recorder, health: Health, now: float) -> list[Warn]:
    """健康警告；出錯時把錯誤排第一個（紅框最上面），走路的人才看得到。"""
    warns = health.warnings(now)
    if rec.error:
        warns.insert(0, Warn("error", rec.error))
    return warns


def add_parser(sub) -> None:
    p = sub.add_parser("record", help="備援錄影（Orbbec 要 sudo）")
    p.add_argument("--fake", type=Path, help="用 TUM 資料夾模擬相機")
    p.add_argument("--speed", type=float, default=1.0, help="假相機播放倍速")
    p.add_argument("--name", default="seg", help="段名，例如 2F-東側；第 n 段自動加 -01、-02")
    p.add_argument("--out", type=Path, default=DATA / "raw", help="輸出資料夾（預設 data/raw）")
    p.add_argument("--auto-start", action="store_true", help="一啟動就開始錄第一段")
    p.add_argument("--seconds", type=float, help="幾秒後自動結束")
    p.add_argument("--no-preview", action="store_true", help="不開預覽視窗")
    p.add_argument("--ae-max-ratio", type=float, help="彩色自動曝光上限 = 預設 × 比例，例如 0.3（走動時比較不糊）")
    p.add_argument("--preset", help="depth preset 名稱，例如 Default、High Accuracy")
    p.set_defaults(run=run)


def make_camera(args) -> Camera:
    if args.fake:
        from scan.fakecam import FakeCamera

        return FakeCamera(args.fake, speed=args.speed)
    from scan.orbbec import OrbbecCamera

    return OrbbecCamera(ae_max_ratio=args.ae_max_ratio, preset=args.preset)


def run(args) -> int:
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        cam = make_camera(args)
    except CameraError as e:
        print(f"相機開不起來：{e}")
        return 2
    health = Health()
    rec = Recorder(cam, RecordConfig(args.out), health)
    stop = threading.Event()
    old = {s: signal.signal(s, lambda *_: stop.set()) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    count = 0

    def next_name() -> str:
        nonlocal count
        count += 1
        return f"{args.name}-{count:02d}"

    summaries: list[dict | None] = []
    try:
        try:
            rec.start(segment=next_name() if args.auto_start else None)
        except CameraError as e:
            print(f"相機開不起來：{e}")
            return 2
        if rec.recording:
            print(f"開始錄：{rec.recording}")
        _loop(args, rec, health, stop, next_name, summaries)
    finally:
        for s, h in old.items():
            signal.signal(s, h)
        chown_back(args.out)
    for s in filter(None, summaries):
        print(f"完成：{s['path']}（{s['frames']} 幀、掉 {s['drops']} 幀、{s['seconds']} 秒）")
    if rec.error:
        print(f"錯誤：{rec.error}")
    return 1 if rec.error else 0


def _loop(args, rec: Recorder, health: Health, stop: threading.Event, next_name, summaries: list) -> None:
    poller = SystemPoller(health, args.out)
    poller.start()
    window = None
    if not args.no_preview:
        from scan.preview import PreviewWindow

        window = PreviewWindow()
    beeper = Beeper()
    deadline = time.monotonic() + args.seconds if args.seconds else None
    last_preview = 0.0
    try:
        while not stop.is_set():
            now = time.monotonic()
            if rec.error and rec.recording:
                summaries.append(rec.end_segment())
                print(f"這段因錯誤停止：{rec.error}")
            if (deadline and now >= deadline) or rec.finished:
                break
            if window is None:
                time.sleep(0.05)
                continue
            if now - last_preview >= 0.1:
                last_preview = now
                _show(window, rec, health, beeper, now)
            key = window.poll_key()
            if key == "quit":
                break
            if key == "toggle":
                if rec.recording:
                    summaries.append(rec.end_segment())
                else:
                    print(f"開始錄：{rec.begin_segment(next_name())}")
    finally:
        summaries.append(rec.stop())
        poller.stop()
        if window is not None:
            window.close()


def _show(window, rec: Recorder, health: Health, beeper: Beeper, now: float) -> None:
    from scan.preview import compose

    bgr, depth = preview_images(rec.latest())
    if bgr is not None:
        health.on_preview(bgr, depth)
    warns = current_warns(rec, health, now)
    if rec.recording or rec.error:  # 出錯後段落已停，仍要每 3 秒響一次提醒看螢幕
        beeper.update(warns, now)
    window.show(compose(bgr, depth, health.status_lines(now), warns, rec.label(now)))
