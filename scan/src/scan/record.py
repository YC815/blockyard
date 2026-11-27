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
    subdir: str = ""  # "raw"：專案結構，每段的錄影放在 <段資料夾>/raw/
    queue_frames: int = 300  # 30 fps 約 10 秒的緩衝
    writers: int = 3


class Recorder:
    def __init__(self, cam: Camera, cfg: RecordConfig, health: Health | None = None):
        self.cam = cam
        self.cfg = cfg
        self.health = health or Health()
        self.health.capacity = cfg.queue_frames
        self.error: str | None = None  # 還沒被看過的錯誤（預覽紅框）；開新的一段（按空白鍵）就算看過，會清掉
        self.errors: list[str] = []  # 這次執行出現過的每個錯誤（連續相同的只記一次）：結束碼與結尾的「錯誤：」靠它
        self._error_lock = threading.Lock()
        self._queue: queue.Queue = queue.Queue(maxsize=cfg.queue_frames)
        self._seg: SegmentWriter | None = None
        self._seg_name: str | None = None
        self._seg_lock = threading.Lock()
        self._next_idx = 0
        # 每一段自己一份，佇列裡的幀帶著它：frames 由寫檔執行緒在寫成功後累加（要拿 _stats_lock），drops 由相機執行緒累加
        self._seg_stats = {"frames": 0, "drops": 0}
        self._stats_lock = threading.Lock()
        self._seg_t0 = 0.0
        self._latest: FrameBundle | None = None
        self._stop = threading.Event()
        self._t0_dev_us: int | None = None
        self._last_imu_us = {"accel": -1, "gyro": -1}
        self._threads: list[threading.Thread] = []

    def start(self, segment: str | None = None) -> None:
        self.calib, self.info, self.settings = self.cam.open()
        self.health.on_open(time.monotonic())  # 從現在起，超過 no_frame_s 秒沒影像就警告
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
        try:
            return self.end_segment()
        finally:  # 收尾就算出錯，執行緒與相機也一定要關；第二次呼叫沒有執行緒可關，直接回 None
            self._stop.set()
            threads, self._threads = self._threads, []
            if threads:
                threads[0].join(timeout=3)
                for _ in threads[1:]:
                    self._queue.put(None)
                for t in threads[1:]:
                    t.join(timeout=10)
            try:
                self.cam.close()
            except Exception as e:
                self.fail(f"相機關閉失敗：{e}")

    def fail(self, msg: str) -> None:
        """通報錯誤：error 是預覽紅框（開新的一段就算看過），errors 是整次執行的紀錄（連續相同的只記一次）。"""
        with self._error_lock:
            self.error = msg
            if not self.errors or self.errors[-1] != msg:
                self.errors.append(msg)

    @property
    def recording(self) -> str | None:
        return self._seg_name

    @property
    def stats(self) -> dict:
        """目前這一段的 {frames, drops}（唯讀複本）。"""
        with self._stats_lock:
            return dict(self._seg_stats)

    def seconds(self, now: float) -> int:
        return max(0, int(now - self._seg_t0)) if self._seg_name else 0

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
            self.error = None  # 按空白鍵 = 看過了；問題還在的話，相機／寫檔執行緒會再報一次，_loop 就會再結束這一段
            meta = {"device": asdict(self.info), "settings": self.settings, "tool": TOOL_VERSION}
            seg = SegmentWriter(self.cfg.out_root, name, self.calib, meta, subdir=self.cfg.subdir)
            seg.event(now_us(), "begin", name)  # 先寫完 begin 才公開這一段：中途失敗（磁碟滿了）時 Recorder 維持待機
            self._next_idx = 0
            self._seg_stats = {"frames": 0, "drops": 0}
            self._seg_t0 = time.monotonic()
            self._seg, self._seg_name = seg, name
            return seg.path

    def end_segment(self) -> dict | None:
        with self._seg_lock:
            seg, stats = self._seg, self._seg_stats
            self._seg, self._seg_name = None, None
            seconds = round(time.monotonic() - self._seg_t0, 2)  # 錄影時間，不含下面等寫檔排空的時間
        if seg is None:
            return None
        self._queue.join()  # 等這段排隊中的幀寫完
        with self._stats_lock:
            written = dict(stats)
        summary = {**written, "name": seg.meta["name"], "seconds": seconds, "error": self.error, "path": str(seg.path)}
        try:
            seg.event(now_us(), "end")
        except OSError as e:  # 磁碟滿了：收尾寫不進去也要把這段關乾淨，錯誤記進 summary，不往外丟
            self.fail(f"寫檔失敗：{e}")
        summary["error"] = self.error
        try:
            seg.close(summary)
        except OSError as e:
            self.fail(f"寫檔失敗：{e}")
            summary["error"] = self.error
        return summary

    def _camera_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._camera_step()
            except Exception as e:  # 其他沒料到的錯誤也不讓執行緒死掉：記下錯誤給畫面顯示，稍等再試
                self.fail(f"相機錯誤：{e}")
                self._stop.wait(1.0)

    def _camera_step(self) -> None:
        try:
            b = self.cam.read(200)
        except Exception as e:
            self._camera_failed(e)
            return
        t = time.monotonic()
        if b is not None and self._t0_dev_us is None:
            self._t0_dev_us = b.color.dev_us
        try:
            accel, gyro = self.cam.drain_imu()
        except Exception as e:
            self._camera_failed(e)
            return
        accel, gyro = self._filter_imu("accel", accel), self._filter_imu("gyro", gyro)
        self.health.on_imu(t, accel, gyro)
        if b is not None:
            self.health.on_frame(t, b.index)
            self._latest = b
        with self._seg_lock:
            seg = self._seg
            if seg is not None:
                try:
                    seg.write_imu("accel", accel)
                    seg.write_imu("gyro", gyro)
                except OSError as e:  # 寫檔問題不是相機問題：只通報，不重開相機，影像幀照常入列
                    self.fail(f"寫檔失敗：{e}")
                if b is not None:
                    self._enqueue(seg, b, t)
        self.health.backlog = self._queue.qsize()

    def _camera_failed(self, e: Exception) -> None:
        """讀取中斷：在目前這段記事件、通報錯誤，然後每秒關掉再重開相機，直到成功或被叫停。"""
        self._event("camera_error", str(e))  # 先記事件再通報：_loop 看到錯誤才結束這一段，事件一定寫得進去
        self.fail(f"相機錯誤：{e}")
        while not self._stop.wait(1.0):
            try:
                self.cam.close()
            except Exception:
                pass  # 裝置已經掉了，close 失敗不影響重開
            try:
                calib, info, settings = self.cam.open()
            except Exception as e2:
                self.fail(f"相機重開失敗：{e2}")
                continue
            if self._stop.is_set():  # 重開比 stop() 肯等的久：stop() 已經 close() 過了，剛開起來的要自己關，不然相機一直被佔著
                self.cam.close()
                return
            with self._seg_lock:  # begin_segment 也在這把鎖裡讀 calib／info／settings
                self.calib, self.info, self.settings = calib, info, settings
            self._t0_dev_us = None  # 重開後裝置時鐘可能從頭算
            self._last_imu_us = {"accel": -1, "gyro": -1}
            self._event("camera_reopen")
            return

    def _event(self, name: str, detail: str = "") -> None:
        """在目前這段的 events.csv 記一筆；沒在錄就不記，寫失敗也不影響錄影（寫檔錯誤另有人通報）。"""
        with self._seg_lock:
            if self._seg is not None:
                try:
                    self._seg.event(now_us(), name, detail)
                except OSError:
                    pass

    def _enqueue(self, seg: SegmentWriter, b: FrameBundle, t: float) -> None:
        stats = self._seg_stats
        idx = self._next_idx
        self._next_idx += 1
        try:
            self._queue.put_nowait((seg, stats, idx, b))
        except queue.Full:
            stats["drops"] += 1
            self.health.on_drop(t)

    def _writer_loop(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is None:
                    return
                seg, stats, idx, b = item
                row = FrameRow(idx, b.color.dev_us, b.depth.dev_us, b.color.global_us, b.depth.global_us, b.color.sys_us)
                n = seg.write_frame(row, b.color_jpeg, b.depth_mm)
                with self._stats_lock:
                    stats["frames"] += 1  # 真的寫成功才算
                self.health.on_written(time.monotonic(), n)
            except Exception as e:  # 壞一幀不能讓寫檔執行緒死掉，否則 end_segment() 的 join() 和 stop() 的 put() 會永遠卡住
                self.fail(f"寫檔失敗：{e}")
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
    warns = health.warnings(now, no_frame_note=getattr(rec.cam, "skip_reason", None))  # OrbbecCamera 才有 skip_reason
    if rec.error:
        warns.insert(0, Warn("error", rec.error))
    return warns


def add_parser(sub) -> None:
    p = sub.add_parser("record", help="備援錄影（Orbbec 要 sudo）")
    p.add_argument("--fake", type=Path, help="用 TUM 資料夾模擬相機")
    p.add_argument("--speed", type=float, default=1.0, help="假相機播放倍速")
    p.add_argument("--name", default="seg", help="段名，例如 2F-東側；第 n 段自動加 -01、-02")
    p.add_argument("--out", type=Path, default=DATA / "raw", help="輸出資料夾（預設 data/raw）；有 --project 時不用")
    p.add_argument("--project", type=Path, help="專案資料夾（data/projects/<專案>）：錄進 <專案>/段/<時間>_<段名>/raw/")
    p.add_argument("--auto-start", action="store_true", help="一啟動就開始錄第一段")
    p.add_argument("--seconds", type=float, help="幾秒後自動結束")
    p.add_argument("--no-preview", action="store_true", help="不開預覽視窗")
    p.add_argument("--ui-dir", type=Path, help="不開視窗，改用資料夾和管理頁溝通（preview.jpg、control、status.json）")
    p.add_argument("--ae-max-ratio", type=float, help="彩色自動曝光上限 = 預設 × 比例，例如 0.3（走動時比較不糊）")
    p.add_argument("--preset", help="depth preset 名稱，例如 Default、High Accuracy")
    p.set_defaults(run=run)


def make_camera(args) -> Camera:
    if args.fake:
        from scan.fakecam import FakeCamera

        return FakeCamera(args.fake, speed=args.speed)
    from scan.orbbec import OrbbecCamera

    return OrbbecCamera(ae_max_ratio=args.ae_max_ratio, preset=args.preset)


class _Tee:
    """印到原本的 stdout，同時留一份當 status.json 的 summary。"""

    def __init__(self, out):
        self.out, self.parts = out, []

    def write(self, s):
        self.parts.append(s)
        n = self.out.write(s)
        self.out.flush()
        return n

    def flush(self):
        self.out.flush()


def run(args) -> int:
    if not getattr(args, "ui_dir", None):
        return _run(args)
    import contextlib
    import sys

    from scan.preview import write_done

    tee = _Tee(sys.stdout)
    code = 1
    try:
        with contextlib.redirect_stdout(tee):
            code = _run(args)
    except BaseException as e:
        tee.parts.append(f"錯誤：{type(e).__name__}: {e}\n")
        raise
    finally:
        write_done(args.ui_dir, "".join(tee.parts).strip(), code)
        chown_back(args.ui_dir)
    return code


def _run(args) -> int:
    subdir = ""
    if args.project:
        if not (args.project / "project.json").exists():
            print(f"{args.project} 不是專案資料夾（沒有 project.json）：先在管理頁建立專案")
            return 2
        args.out, subdir = args.project / "段", "raw"
    try:
        args.out.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        print(f"開不了輸出資料夾：{e}")
        return 2
    try:
        cam = make_camera(args)
    except CameraError as e:
        print(f"相機開不起來：{e}")
        return 2
    health = Health()
    rec = Recorder(cam, RecordConfig(args.out, subdir), health)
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
        except OSError as e:  # 第一段開不起來（資料夾沒權限、磁碟滿了）
            print(f"開不了輸出資料夾：{e}")
            return 2
        if rec.recording:
            print(f"開始錄：{rec.recording}")
        _loop(args, rec, health, stop, next_name, summaries)
    finally:
        for s, h in old.items():
            signal.signal(s, h)
        chown_back(args.out)
    return _report(rec, summaries)


def _report(rec: Recorder, summaries: list) -> int:
    """結尾的總結：每一段的結果、出過的錯、沒錄到任何影像的段。有錯或有空的段，結束碼就是 1。"""
    done = [s for s in summaries if s]
    for s in done:
        print(f"完成：{s['path']}（{s['frames']} 幀、掉 {s['drops']} 幀、{s['seconds']} 秒）")
    for e in rec.errors:
        print(f"錯誤：{e}")
    empty = [s for s in done if s["frames"] == 0]
    for s in empty:  # 相機一直沒給影像：資料夾建好了、卻是空的，不能讓它看起來像錄成功
        print(f"這一段沒有錄到任何影像：{s['name']}（檢查 USB 線與相機）")
    return 1 if rec.errors or empty else 0


def _loop(args, rec: Recorder, health: Health, stop: threading.Event, next_name, summaries: list) -> None:
    poller = SystemPoller(health, args.out)
    poller.start()
    window = None
    if getattr(args, "ui_dir", None):
        from scan.preview import FileWindow

        window = FileWindow(args.ui_dir, lambda: _status(rec, health))
    elif not args.no_preview:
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
                    try:
                        print(f"開始錄：{rec.begin_segment(next_name())}")
                    except OSError as e:  # 開不了新的一段（磁碟滿了）：維持待機，錯誤顯示在畫面上
                        rec.fail(f"開不了新的一段：{e}")
    finally:
        summaries.append(rec.stop())
        poller.stop()
        if window is not None:
            window.close()


def _status(rec: Recorder, health: Health) -> dict:
    now = time.monotonic()
    return {
        "recording": rec.recording,
        "seconds": rec.seconds(now),
        **rec.stats,
        "warns": [w.text for w in current_warns(rec, health, now)],
        "error": rec.error,
    }


def _show(window, rec: Recorder, health: Health, beeper: Beeper, now: float) -> None:
    from scan.preview import compose

    bgr, depth = preview_images(rec.latest())
    if bgr is not None:
        health.on_preview(bgr, depth)
    warns = current_warns(rec, health, now)
    if rec.recording or rec.error:  # 出錯後段落已停，仍要每 3 秒響一次提醒看螢幕
        beeper.update(warns, now)
    window.show(compose(bgr, depth, health.status_lines(now), warns, rec.label(now)))
