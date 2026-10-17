import os
import threading
import time
from pathlib import Path

import numpy as np

from scan.cli import main
from scan.fakecam import FakeCamera
from scan.frames import CameraError, ImuSample
from scan.health import Warn
from scan.owner import chown_back
from scan.rawfmt import SegmentReader, SegmentWriter
from scan.record import Beeper, RecordConfig, Recorder, _show, current_warns, preview_images


def _wait_finished(rec, timeout=5.0):
    deadline = time.monotonic() + timeout
    while not rec.finished and time.monotonic() < deadline:
        time.sleep(0.01)
    assert rec.finished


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
    assert "這段因錯誤停止" in out and "USB 掉了" in out
    assert len(list(tmp_path.glob("*_x-01"))) == 1  # 錯誤後也有好好收尾（meta.json 有 summary）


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
