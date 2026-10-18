import os
import re
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from scan.cli import main
from scan.fakecam import FakeCamera
from scan.frames import CameraError, ImuSample
from scan.health import Warn
from scan.owner import chown_back
from scan.rawfmt import SegmentReader, SegmentWriter
from scan.record import Beeper, RecordConfig, Recorder, _loop, _report, _show, current_warns, preview_images


def _wait_finished(rec, timeout=5.0):
    deadline = time.monotonic() + timeout
    while not rec.finished and time.monotonic() < deadline:
        time.sleep(0.01)
    assert rec.finished


def _wait_until(cond, timeout=5.0):
    deadline = time.monotonic() + timeout
    while not cond() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert cond()


class _FailOnceCamera(FakeCamera):
    """第一次 read 丟例外，之後照常播放。"""

    def __init__(self, root, exc, **kw):
        super().__init__(root, **kw)
        self._exc = exc

    def read(self, timeout_ms):
        if self._exc is not None:
            exc, self._exc = self._exc, None
            raise exc
        return super().read(timeout_ms)


class _StubWindow:
    """不開真視窗：只收下 show() 的畫面。"""

    def __init__(self):
        self.shown = 0

    def show(self, img):
        self.shown += 1


class _CountingCamera(FakeCamera):
    """記錄 open() 次數；第 fail_on_read 次 read 丟 CameraError（只丟一次）。
    gate：第 2 次以後的 open()（= 重開）要等它放行才完成，預設放行；clear() 它可以模擬 USB 重新枚舉要一段時間。"""

    def __init__(self, root, fail_on_read=None, close_raises=False, **kw):
        super().__init__(root, **kw)
        self.opens = 0
        self.gate = threading.Event()
        self.gate.set()
        self._fail_on_read = fail_on_read
        self._close_raises = close_raises
        self._reads = 0

    def close(self):
        if self._close_raises:
            raise CameraError("close 失敗")

    def open(self):
        self.opens += 1
        if self.opens >= 2:
            self.gate.wait(30)
        return super().open()

    def read(self, timeout_ms):
        self._reads += 1
        if self._reads == self._fail_on_read:
            raise CameraError("USB 掉了")
        return super().read(timeout_ms)


class _EndlessCamera(FakeCamera):
    """播完也不回報 finished（像真相機），讓 _loop 只會被按鍵結束。"""

    @property
    def finished(self):
        return False

    @finished.setter
    def finished(self, value):
        pass


class _SilentCamera(_EndlessCamera):
    """open() 成功，但 read() 永遠逾時回 None（USB 接觸不良）。skip_reason 照 OrbbecCamera：跳過幀時寫原因。"""

    skip_reason = None

    def read(self, timeout_ms):
        time.sleep(min(timeout_ms, 20) / 1000)
        return None


class _TrackedCamera(_CountingCamera):
    """記錄相機現在是開著還是關著：open() 完成才算開、close() 就算關。"""

    is_open = False

    def open(self):
        result = super().open()
        self.is_open = True
        return result

    def close(self):
        self.is_open = False
        super().close()


class _ScriptedWindow:
    """不開真視窗：每次 poll_key 呼叫 script(第幾次) 決定回傳哪個鍵。"""

    def __init__(self, script):
        self._script = script
        self._polls = 0

    def show(self, img):
        pass

    def close(self):
        pass

    def poll_key(self):
        time.sleep(0.005)  # 模擬 cv2.waitKey(1)，免得迴圈空轉
        self._polls += 1
        return self._script(self._polls)


def test_records_full_sequence(tiny_tum, tmp_path):
    rec = Recorder(FakeCamera(tiny_tum, speed=50.0), RecordConfig(tmp_path))
    rec.start(segment="t")
    _wait_finished(rec)
    summary = rec.stop()
    assert summary["frames"] == 3 and summary["drops"] == 0 and summary["error"] is None
    seg = SegmentReader(Path(summary["path"]))
    assert [f.idx for f in seg.frames] == [0, 1, 2]
    assert seg.frames[0].color_dev_us == 100_000_000
    assert len(list((seg.path / "color").glob("*.jpg"))) == 3
    assert seg.imu("accel").shape[0] == 7
    assert seg.meta["summary"]["frames"] == 3
    assert seg.meta["device"]["name"] == "FakeCamera(TUM)"


def test_drops_counted_when_queue_full(tiny_tum, tmp_path, monkeypatch):
    original = SegmentWriter.write_frame

    def slow(self, *args, **kwargs):
        time.sleep(0.3)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(SegmentWriter, "write_frame", slow)
    rec = Recorder(FakeCamera(tiny_tum, speed=50.0), RecordConfig(tmp_path, queue_frames=1, writers=1))
    rec.start(segment="t")
    _wait_finished(rec)
    summary = rec.stop()
    assert summary["drops"] >= 1
    assert summary["frames"] + summary["drops"] == 3
    assert rec.health.drops == summary["drops"]


def test_filter_imu_drops_stale_and_backwards(tiny_tum, tmp_path):
    rec = Recorder(FakeCamera(tiny_tum), RecordConfig(tmp_path))

    def s(t):
        return ImuSample(t, t, 0.0, 0.0, 0.0)

    assert rec._filter_imu("gyro", [s(5)]) == []  # 第一個影像幀到之前全丟
    rec._t0_dev_us = 10_000_000
    kept = rec._filter_imu("gyro", [s(1_000_000), s(9_500_000), s(9_400_000), s(9_600_000)])
    assert [k.t_dev_us for k in kept] == [9_500_000, 9_600_000]


def test_cli_headless(tiny_tum, tmp_path):
    rc = main(
        ["record", "--fake", str(tiny_tum), "--speed", "50", "--out", str(tmp_path),
         "--auto-start", "--no-preview", "--name", "x"]
    )
    assert rc == 0
    segs = list(tmp_path.glob("*_x-01"))
    assert len(segs) == 1
    assert len(SegmentReader(segs[0]).frames) == 3


def test_beeper_rate_limits():
    calls = []
    b = Beeper(play=lambda: calls.append(1), interval_s=3.0)
    for t in (0.0, 1.0, 3.5):
        b.update([Warn("fast", "x")], t)
    assert len(calls) == 2
    b.update([], 10.0)
    assert len(calls) == 2


def test_preview_images_decodes_half_size(tiny_tum):
    cam = FakeCamera(tiny_tum, speed=100.0)
    cam.open()
    bundle = cam.read(100)
    bgr, depth = preview_images(bundle)
    assert bgr.shape == (24, 32, 3)
    assert depth is bundle.depth_mm
    assert preview_images(None) == (None, None)


# ---- addendum：執行緒不能因為例外而死掉 ----


def test_camera_exception_does_not_kill_thread(tiny_tum, tmp_path):
    cam = _FailOnceCamera(tiny_tum, RuntimeError("USB 掉了"), speed=50.0)
    rec = Recorder(cam, RecordConfig(tmp_path))
    rec.start(segment="t")
    _wait_finished(rec)
    summary = rec.stop()
    assert "USB 掉了" in summary["error"]
    assert summary["frames"] == 3  # 執行緒活下來，三幀都進佇列


def test_writer_exception_does_not_hang(tiny_tum, tmp_path, monkeypatch):
    original = SegmentWriter.write_frame

    def flaky(self, row, *args, **kwargs):
        if row.idx == 0:
            raise ValueError("壞幀")
        return original(self, row, *args, **kwargs)

    monkeypatch.setattr(SegmentWriter, "write_frame", flaky)
    rec = Recorder(FakeCamera(tiny_tum, speed=50.0), RecordConfig(tmp_path, writers=1))
    rec.start(segment="t")
    _wait_finished(rec)
    result = []
    t = threading.Thread(target=lambda: result.append(rec.stop()), daemon=True)  # daemon：失敗時不拖住 pytest 結束
    t.start()
    t.join(timeout=5)
    assert not t.is_alive(), "stop() 卡住了：寫檔執行緒死掉後佇列沒人消化"
    summary = result[0]
    assert "壞幀" in summary["error"]
    assert len(SegmentReader(Path(summary["path"])).frames) == 2
    assert summary["frames"] == 2  # frames 是真的寫成功的幀數，壞掉那幀不算


# ---- addendum：錯誤與時間要顯示在預覽畫面上 ----


def test_current_warns_puts_error_first(tiny_tum, tmp_path):
    rec = Recorder(FakeCamera(tiny_tum), RecordConfig(tmp_path))
    assert "error" not in [w.key for w in current_warns(rec, rec.health, 0.0)]
    rec.error = "寫檔失敗：磁碟滿了"
    assert current_warns(rec, rec.health, 0.0)[0] == Warn("error", "寫檔失敗：磁碟滿了")


def test_label_shows_elapsed(tiny_tum, tmp_path):
    rec = Recorder(FakeCamera(tiny_tum), RecordConfig(tmp_path))
    rec.start()
    try:
        assert rec.label(time.monotonic()) is None
        rec.begin_segment("2F-01")
        assert rec.label(rec._seg_t0 + 65.4) == "2F-01　01:05"
    finally:
        rec.stop()


# ---- 補充：addendum 改到、但 brief 沒測到的接線 ----


def test_show_wires_label_error_first_and_beep(tiny_tum, tmp_path, monkeypatch):
    seen = {}

    def fake_compose(color, depth, lines, warns, recording):
        seen.update(warns=warns, recording=recording)
        return np.zeros((2, 2, 3), np.uint8)

    monkeypatch.setattr("scan.preview.compose", fake_compose)  # _show 在函式內才 import compose
    rec = Recorder(FakeCamera(tiny_tum), RecordConfig(tmp_path))
    beeps = []
    beeper = Beeper(play=lambda: beeps.append(1))
    window = _StubWindow()

    rec.health.on_drop(9.0)  # 有警告，但待機中而且沒出錯：不響
    _show(window, rec, rec.health, beeper, 10.0)
    assert [w.key for w in seen["warns"]] == ["drop"] and seen["recording"] is None
    assert beeps == []

    rec.error = "寫檔失敗：磁碟滿了"  # 出錯後段落已停，沒在錄也要響
    _show(window, rec, rec.health, beeper, 10.5)
    assert seen["warns"][0] == Warn("error", "寫檔失敗：磁碟滿了") and len(seen["warns"]) == 2
    assert beeps == [1]

    rec.error = None
    rec.start(segment="2F-01")
    try:
        _show(window, rec, rec.health, beeper, rec._seg_t0 + 65.4)
        assert seen["recording"] == "2F-01　01:05"
    finally:
        rec.stop()
    assert window.shown == 3


def test_cli_error_ends_segment_and_exits_1(tiny_tum, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        "scan.record.make_camera", lambda args: _FailOnceCamera(args.fake, CameraError("USB 掉了"), speed=args.speed)
    )
    rc = main(
        ["record", "--fake", str(tiny_tum), "--speed", "50", "--out", str(tmp_path),
         "--auto-start", "--no-preview", "--name", "x"]
    )
    out = capsys.readouterr().out
    assert rc == 1
    assert "這段因錯誤停止" in out and "錯誤：相機錯誤：USB 掉了" in out
    segs = list(tmp_path.glob("*_x-01"))
    assert len(segs) == 1
    assert "USB 掉了" in SegmentReader(segs[0]).meta["summary"]["error"]  # 錯誤後有好好收尾：meta.json 有 summary 且帶著錯誤
    assert "camera_error" in (segs[0] / "events.csv").read_text()  # 相機中斷有記事件


# ---- 修正回合 1：錯誤可恢復、相機中斷自動重開並記事件、磁碟滿時正常收尾 ----


def test_error_clears_on_new_segment(tiny_tum, tmp_path):
    rec = Recorder(FakeCamera(tiny_tum), RecordConfig(tmp_path))
    rec.start()
    try:
        rec.fail("寫檔失敗：測試")
        assert rec.error == "寫檔失敗：測試"
        rec.begin_segment("b")  # 按空白鍵 = 看過了
        assert rec.error is None
        assert rec.errors == ["寫檔失敗：測試"]  # 但這次執行出現過的錯誤還在（結束碼與結尾的「錯誤：」靠它）
    finally:
        rec.stop()


def test_fail_dedupes_consecutive_errors(tiny_tum, tmp_path):
    rec = Recorder(FakeCamera(tiny_tum), RecordConfig(tmp_path))
    for msg in ("a", "a", "b", "a"):
        rec.fail(msg)
    assert rec.errors == ["a", "b", "a"] and rec.error == "a"


def test_camera_reopens_after_read_error(tiny_tum, tmp_path):
    cam = _CountingCamera(tiny_tum, fail_on_read=2, speed=50.0)
    rec = Recorder(cam, RecordConfig(tmp_path))
    rec.start(segment="t")
    _wait_finished(rec)
    summary = rec.stop()
    assert cam.opens == 2  # 啟動一次 + 讀取中斷後自動重開一次
    assert summary["frames"] == 3  # 中斷前 1 幀 + 重開後 2 幀，同一段繼續錄
    events = (Path(summary["path"]) / "events.csv").read_text()
    assert "camera_error" in events and "camera_reopen" in events
    assert any("USB 掉了" in e for e in rec.errors)


def test_imu_write_error_is_not_a_camera_error(tiny_tum, tmp_path, monkeypatch):
    def full(self, kind, samples):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(SegmentWriter, "write_imu", full)
    cam = _CountingCamera(tiny_tum, speed=50.0)
    rec = Recorder(cam, RecordConfig(tmp_path))
    rec.start(segment="t")
    _wait_finished(rec)
    summary = rec.stop()
    assert summary["frames"] == 3  # IMU 寫不進去，影像幀照樣進佇列、寫完
    assert cam.opens == 1  # 寫檔問題不是相機問題：不能去重開相機
    assert rec.errors == ["寫檔失敗：[Errno 28] No space left on device"]


def test_stop_survives_disk_full_on_close(tiny_tum, tmp_path, monkeypatch):
    def full(self, summary):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(SegmentWriter, "close", full)
    rec = Recorder(FakeCamera(tiny_tum, speed=50.0), RecordConfig(tmp_path))
    rec.start(segment="t")
    _wait_finished(rec)
    threads = list(rec._threads)
    summary = rec.stop()
    assert "寫檔失敗" in summary["error"]
    assert not any(t.is_alive() for t in threads)  # 收尾寫檔失敗也要把相機、寫檔執行緒關乾淨
    second = []
    t = threading.Thread(target=lambda: second.append(rec.stop()), daemon=True)
    t.start()
    t.join(timeout=5)
    assert not t.is_alive(), "第二次 stop() 卡住了"
    assert second == [None]


def test_stop_shuts_down_even_if_end_segment_raises(tiny_tum, tmp_path, monkeypatch):
    rec = Recorder(FakeCamera(tiny_tum, speed=50.0), RecordConfig(tmp_path))
    rec.start()
    threads = list(rec._threads)

    def boom():
        raise RuntimeError("意料之外")

    monkeypatch.setattr(rec, "end_segment", boom)
    with pytest.raises(RuntimeError):  # 例外照樣往外丟，但執行緒一定要先關掉
        rec.stop()
    assert not any(t.is_alive() for t in threads)


def test_camera_close_failure_never_blocks_reopen_or_stop(tiny_tum, tmp_path):
    cam = _CountingCamera(tiny_tum, fail_on_read=2, close_raises=True, speed=50.0)  # 裝置掉了之後 close() 本身也會丟例外
    rec = Recorder(cam, RecordConfig(tmp_path))
    rec.start(segment="t")
    _wait_finished(rec)
    summary = rec.stop()  # stop() 裡的 cam.close() 也會丟，但不能讓 stop() 丟出來
    assert cam.opens == 2 and summary["frames"] == 3  # close 失敗不影響重開
    assert any("相機關閉失敗" in e for e in rec.errors)


def test_loop_recovers_after_camera_error(tiny_tum, tmp_path, monkeypatch):
    cam = _CountingCamera(tiny_tum, fail_on_read=2, speed=5.0)
    cam.gate.clear()  # 重開要等操作員按了空白鍵、新的一段開始之後才完成，免得測試靠運氣
    rec = Recorder(cam, RecordConfig(tmp_path))
    stage = [0]

    def script(n):
        if stage[0] == 0 and rec.error and not rec.recording:
            stage[0] = 1
            return "toggle"  # 操作員看到紅框，按空白鍵
        if stage[0] == 1:  # _loop 已經處理完 toggle（新的一段開始了）
            stage[0] = 2
            cam.gate.set()  # 相機這時才「插回來」
        return None

    monkeypatch.setattr("scan.preview.PreviewWindow", lambda: _ScriptedWindow(script))
    monkeypatch.setattr("scan.record._afplay", lambda: None)  # 靜音
    rec.start(segment="s-01")
    summaries = []
    args = SimpleNamespace(no_preview=False, seconds=None, out=tmp_path)
    _loop(args, rec, rec.health, threading.Event(), iter(["s-02"]).__next__, summaries)
    got = [s for s in summaries if s is not None]
    assert [Path(s["path"]).name.split("_", 1)[1] for s in got] == ["s-01", "s-02"]
    assert "USB 掉了" in got[0]["error"]  # 第一段因錯誤結束
    assert got[1]["frames"] >= 1 and got[1]["error"] is None  # 按空白鍵後新的一段活得下去、而且不帶舊錯誤
    assert cam.opens == 2


def test_loop_survives_begin_segment_failure(tiny_tum, tmp_path, monkeypatch):
    def full(self, *a, **k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(SegmentWriter, "event", full)  # begin 事件寫不進去 = 這段開不起來
    monkeypatch.setattr(
        "scan.preview.PreviewWindow", lambda: _ScriptedWindow(lambda n: {1: "toggle", 3: "quit"}.get(n))
    )
    monkeypatch.setattr("scan.record._afplay", lambda: None)
    rec = Recorder(_EndlessCamera(tiny_tum, speed=1.0), RecordConfig(tmp_path))
    rec.start()
    summaries = []
    args = SimpleNamespace(no_preview=False, seconds=None, out=tmp_path)
    _loop(args, rec, rec.health, threading.Event(), iter(["b-01"]).__next__, summaries)  # 不能丟例外
    assert rec.errors == ["開不了新的一段：[Errno 28] No space left on device"]
    assert summaries == [None]  # 開段失敗後維持待機：沒有任何一段被開起來


def test_cli_exits_2_when_output_folder_unusable(tiny_tum, tmp_path, monkeypatch, capsys):
    blocker = tmp_path / "blocker"
    blocker.write_text("我是檔案，不是資料夾")
    rc = main(["record", "--fake", str(tiny_tum), "--out", str(blocker / "sub"), "--no-preview"])
    assert rc == 2 and "開不了輸出資料夾" in capsys.readouterr().out

    def full(*a, **k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("scan.record.SegmentWriter", full)
    rc = main(["record", "--fake", str(tiny_tum), "--out", str(tmp_path / "out"), "--auto-start", "--no-preview"])
    assert rc == 2 and "開不了輸出資料夾" in capsys.readouterr().out


# ---- 總審查修正：相機收不到影像時要警告、並以錯誤結束 ----


def test_silent_camera_warns_after_two_seconds(tiny_tum, tmp_path):
    rec = Recorder(_SilentCamera(tiny_tum), RecordConfig(tmp_path))
    rec.start(segment="walk")
    try:
        t0 = time.monotonic()
        assert "noframe" not in [w.key for w in current_warns(rec, rec.health, t0)]  # 剛開機，還沒超過 2 秒
        warns = current_warns(rec, rec.health, t0 + 3.0)  # 一直沒影像、過了 3 秒（時間用傳的，測試不用真的睡）
        assert re.fullmatch(r"[3-9] 秒沒收到影像", next(w.text for w in warns if w.key == "noframe"))
    finally:
        summary = rec.stop()
    assert summary["frames"] == 0 and summary["error"] is None  # 這就是原本的靜默：沒有錯誤、沒有警告，只有 0 幀


def test_no_frame_warning_appends_camera_skip_reason(tiny_tum, tmp_path):
    cam = _SilentCamera(tiny_tum)
    cam.skip_reason = "color 格式是 RGB，不是 MJPG"
    rec = Recorder(cam, RecordConfig(tmp_path))
    rec.start()
    try:
        t0 = time.monotonic()
        quiet = current_warns(rec, rec.health, t0)  # 還沒超過 2 秒：原因不會單獨冒出來
        assert quiet == []
        text = next(w.text for w in current_warns(rec, rec.health, t0 + 3.0) if w.key == "noframe")
    finally:
        rec.stop()
    assert re.fullmatch(r"[3-9] 秒沒收到影像：color 格式是 RGB，不是 MJPG", text)


def test_midstream_stall_does_not_show_stale_blur_and_depth(tiny_tum, tmp_path, monkeypatch):
    seen = {}

    def fake_compose(color, depth, lines, warns, recording):
        seen.update(lines=lines, warns=[w.key for w in warns])
        return np.zeros((2, 2, 3), np.uint8)

    monkeypatch.setattr("scan.preview.compose", fake_compose)
    rec = Recorder(_EndlessCamera(tiny_tum, speed=50.0), RecordConfig(tmp_path))  # 播完 3 幀後 read() 一直回 None
    rec.start()
    beeper = Beeper(play=lambda: None)
    try:
        _wait_until(lambda: rec.latest() is not None and rec.latest().index == 2)
        last = rec.health.last_frame_t
        _show(_StubWindow(), rec, rec.health, beeper, last + 0.5)  # 還有影像時：量得到清晰度（這張假圖是平的，所以「糊」）
        assert "blur" in seen["warns"] and "清晰度 0　有效深度 100%" in seen["lines"][2]
        _show(_StubWindow(), rec, rec.health, beeper, last + 3.0)  # 斷流 3 秒：預覽還是最後一幀，數字不能還當成正常
    finally:
        rec.stop()
    assert "noframe" in seen["warns"] and not {"blur", "depth"} & set(seen["warns"])
    assert "清晰度 ?　有效深度 ?" in seen["lines"][2]


def test_cli_exits_1_and_names_the_segment_when_no_frames_arrive(tiny_tum, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("scan.record.make_camera", lambda args: _SilentCamera(args.fake))
    rc = main(
        ["record", "--fake", str(tiny_tum), "--out", str(tmp_path),
         "--auto-start", "--no-preview", "--name", "x", "--seconds", "0.3"]
    )
    out = capsys.readouterr().out
    assert rc == 1
    assert "這一段沒有錄到任何影像：x-01（檢查 USB 線與相機）" in out
    assert len(list(tmp_path.glob("*_x-01"))) == 1  # 空的那一段照常收尾


def test_cli_with_frames_prints_no_empty_segment_line(tiny_tum, tmp_path, capsys):
    rc = main(
        ["record", "--fake", str(tiny_tum), "--speed", "50", "--out", str(tmp_path),
         "--auto-start", "--no-preview", "--name", "x"]
    )
    assert rc == 0 and "沒有錄到任何影像" not in capsys.readouterr().out


def test_report_names_only_the_empty_segment(capsys):
    # 第 1 段錄到影像、第 2 段沒有：結束碼 1，只點名第 2 段（None = stop() 時沒有段在錄）
    seg = {"drops": 0, "seconds": 1.0}
    summaries = [{**seg, "name": "x-01", "path": "/d/a_x-01", "frames": 2}, {**seg, "name": "x-02", "path": "/d/b_x-02", "frames": 0}, None]
    assert _report(SimpleNamespace(errors=[]), summaries) == 1
    out = capsys.readouterr().out
    assert "這一段沒有錄到任何影像：x-02（檢查 USB 線與相機）" in out and "x-01（檢查" not in out
    assert _report(SimpleNamespace(errors=[]), summaries[:1] + [None]) == 0  # 每一段都有影像、沒出錯：結束碼 0
    assert _report(SimpleNamespace(errors=["相機錯誤：USB 掉了"]), summaries[:1]) == 1  # 原本就有的規則：出過錯一律 1


def test_stop_during_slow_reopen_closes_the_camera_that_just_opened(tiny_tum, tmp_path):
    """stop() 等相機執行緒 3 秒就放棄、自己 close()；那時重開還沒完成的話，open() 回來之後相機會一直開著。"""
    cam = _TrackedCamera(tiny_tum, fail_on_read=1, speed=1.0)
    cam.gate.clear()  # 重開（第 2 次 open）卡住，模擬 USB 重新枚舉很慢（真相機約 4 秒）
    rec = Recorder(cam, RecordConfig(tmp_path))
    rec.start()
    camera_thread = rec._threads[0]
    try:
        _wait_until(lambda: cam.opens == 2)  # 讀取失敗 1 秒後開始重開，卡在 open() 裡
        rec._stop.set()  # stop() 做的事：叫停；等 3 秒沒等到就自己 close() 往下走（這裡不真的等那 3 秒）
        cam.close()
        cam.gate.set()  # 這時重開才完成
        camera_thread.join(timeout=5)
        assert not camera_thread.is_alive()
        assert cam.is_open is False  # 相機執行緒看到已經叫停，要把剛開起來的關掉
    finally:
        cam.gate.set()
        rec.stop()


# ---- owner.chown_back：只有 sudo 跑才會動作，平常測試碰不到 ----


def test_chown_back_does_nothing_when_not_root(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(os, "chown", lambda *a, **k: calls.append(a))
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    monkeypatch.setenv("SUDO_UID", "501")
    (tmp_path / "f.txt").write_text("x")
    chown_back(tmp_path)
    assert calls == []


def test_chown_back_walks_whole_tree_including_dangling_symlink(tmp_path, monkeypatch):
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "b" / "f.txt").write_text("x")
    (tmp_path / "dangling").symlink_to(tmp_path / "missing")
    visited, real_chown = [], os.chown

    def spy(path, uid, gid, **kw):
        visited.append((Path(path), uid, gid, kw))
        real_chown(path, uid, gid, **kw)  # 真的呼叫：換成自己的 uid/gid，不需要 root

    monkeypatch.setattr(os, "chown", spy)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setenv("SUDO_UID", str(os.getuid()))
    monkeypatch.setenv("SUDO_GID", str(os.getgid()))
    chown_back(tmp_path)
    assert {v[0] for v in visited} == {
        tmp_path,
        tmp_path / "a",
        tmp_path / "a" / "b",
        tmp_path / "a" / "b" / "f.txt",
        tmp_path / "dangling",
    }
    assert all(v[1:] == (os.getuid(), os.getgid(), {"follow_symlinks": False}) for v in visited)
