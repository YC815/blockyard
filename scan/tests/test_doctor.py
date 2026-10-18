import json
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from scan import doctor, orbbec
from scan.calib import Calib, CameraCalib, Distortion, Extrinsic, Intrinsics
from scan.cli import main
from scan.doctor import CheckFailed, Ctx, check_calib, check_disk, check_sdk, check_stream, run_checks
from scan.frames import CameraError, DeviceInfo, FrameBundle, ImuSample, Stamp


class _Clock:
    """每問一次時間就走 step 秒：讓有時間門檻的檢查不靠真的等待。"""

    def __init__(self, step):
        self.t, self.step = 0.0, step

    def monotonic(self):
        self.t += self.step
        return self.t


def _ok(ctx):
    return "fine"


def _boom(ctx):
    raise CheckFailed("壞了")


def test_run_checks_skips_after_first_fail():
    out = []
    ok = run_checks([("a", _ok), ("b", _boom), ("c", _ok)], ctx=None, echo=out.append)
    assert not ok
    assert out == ["[PASS] a：fine", "[FAIL] b：壞了", "[SKIP] c"]


def test_run_checks_reports_unexpected_exceptions():
    out = []

    def crash(ctx):
        raise KeyError("x")

    assert not run_checks([("a", crash)], ctx=None, echo=out.append)
    assert out[0].startswith("[FAIL] a：KeyError")


def test_doctor_fake_end_to_end(tiny_tum, tmp_path, capsys):
    rc = main(["doctor", "--fake", str(tiny_tum), "--out", str(tmp_path), "--seconds", "2", "--write-test-mb", "8"])
    assert rc == 0
    assert (tmp_path / "doctor.png").exists()
    report = json.loads((tmp_path / "device.json").read_text())
    assert report["stream"]["frames"] == 3
    assert "全部通過" in capsys.readouterr().out


# ───────────────────────── 假相機路徑：報告內容 ─────────────────────────


def test_doctor_fake_report_and_snapshot_contents(tiny_tum, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(doctor, "time", _Clock(0.001))  # 寫入速度門檻（50 MB/s）不看這台機器當下的 fsync 快慢
    monkeypatch.setattr(doctor, "shutil", SimpleNamespace(disk_usage=lambda p: SimpleNamespace(free=200e9)))  # 也不看剩多少空間
    assert main(["doctor", "--fake", str(tiny_tum), "--out", str(tmp_path), "--seconds", "2", "--write-test-mb", "1"]) == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("[")]
    assert [line.split("：")[0] for line in lines] == ["[PASS] 串流", "[PASS] 校正參數", "[PASS] 磁碟與電量", "[PASS] 快照與裝置報告"]
    report = json.loads((tmp_path / "device.json").read_text())
    assert report["stream"]["timestamp_backwards"] == 0
    assert report["stream_settings"]["source"] == "tum"
    assert report["calib"]["color"]["intrinsics"]["width"] == 64
    assert report["disk"]["free_gb"] == 200.0 and "write_mb_s" in report["disk"]
    assert cv2.imread(str(tmp_path / "doctor.png")).shape == (48, 64, 3)  # 彩色跟深度疊圖，尺寸跟彩色一樣
    assert not (tmp_path / "write-test.bin").exists()  # 寫入測試的檔案要刪掉


class _EmptyCamera:
    """開得起來、但一幀都沒有，也不會播完。"""

    finished = True
    closed: list = []

    def __init__(self, root, speed=1.0):
        pass

    def open(self):
        return _calib(), DeviceInfo("empty", "0", "-", "file", "-"), {"source": "empty"}

    def read(self, timeout_ms):
        return None

    def drain_imu(self):
        return [], []

    def close(self):
        self.closed.append(True)


def test_doctor_failure_skips_the_rest_exits_1_and_still_saves_the_report(tmp_path, monkeypatch, capsys):
    _EmptyCamera.closed = []
    monkeypatch.setattr("scan.fakecam.FakeCamera", _EmptyCamera)
    out_dir = tmp_path / "out"
    rc = main(["doctor", "--fake", str(tmp_path), "--out", str(out_dir), "--seconds", "1"])
    out = capsys.readouterr().out
    assert rc == 1
    assert "[FAIL] 串流：1 秒內沒拿到任何完整幀" in out
    assert "[SKIP] 校正參數" in out and "[SKIP] 磁碟與電量" in out and "[SKIP] 快照與裝置報告" in out
    assert "有項目沒過" in out and "全部通過" not in out
    assert not (out_dir / "doctor.png").exists()
    report = json.loads((out_dir / "device.json").read_text())  # 失敗時也留下已收集到的資訊，方便回報
    assert report["stream"]["frames"] == 0
    assert report["stream_settings"] == {"source": "empty"}
    assert _EmptyCamera.closed == [True]


def test_doctor_unexpected_exception_is_reported_like_a_failed_check(tmp_path, capsys):
    assert main(["doctor", "--fake", str(tmp_path / "no-such-tum"), "--out", str(tmp_path / "out"), "--seconds", "1"]) == 1
    assert "[FAIL] 串流：FileNotFoundError" in capsys.readouterr().out


def test_doctor_closes_the_camera_even_when_it_fails_to_open(tmp_path, monkeypatch, capsys):
    closed = []

    class BrokenCamera:
        def __init__(self, root, speed=1.0):
            pass

        def open(self):
            raise CameraError("boom")

        def close(self):
            closed.append(True)

    monkeypatch.setattr("scan.fakecam.FakeCamera", BrokenCamera)
    assert main(["doctor", "--fake", str(tmp_path), "--out", str(tmp_path / "out")]) == 1
    assert closed == [True]
    assert "[FAIL] 串流：CameraError: boom" in capsys.readouterr().out  # CameraError 不是 CheckFailed，帶型別名稱


# ───────────────────────── check_sdk ─────────────────────────


def test_check_sdk_needs_the_package_and_root(monkeypatch, tmp_path):
    ctx = Ctx(out=tmp_path, fake=None)
    monkeypatch.setattr(orbbec, "ob", None)
    with pytest.raises(CheckFailed, match="沒裝"):
        check_sdk(ctx)

    monkeypatch.setattr(orbbec, "ob", SimpleNamespace(get_version=lambda: "2.9.3"))
    monkeypatch.setattr(orbbec, "needs_sudo", lambda: True)
    with pytest.raises(CheckFailed, match="沒有用 root 執行.*不要用 sudo uv run"):
        check_sdk(ctx)

    monkeypatch.setattr(orbbec, "needs_sudo", lambda: False)
    assert "2.9.3" in check_sdk(ctx)
    assert ctx.report["sdk"] == "2.9.3"


# ───────────────────────── check_calib ─────────────────────────


def _calib(t_mm=15.0, imu=True):
    color = CameraCalib(Intrinsics(1280, 720, 690.5, 690.1, 640.2, 360.3), Distortion())
    depth = CameraCalib(Intrinsics(848, 480, 430.0, 430.0, 424.0, 240.0), Distortion())
    ident = Extrinsic.identity()
    d2c = Extrinsic(ident.rotation, (-t_mm / 1000, 0.0, 0.0))
    return Calib(color, depth, d2c, ident if imu else None, ident if imu else None)


def test_check_calib_prints_the_distortion_model_names_the_sdk_reported(tmp_path):
    # addendum §2：週一靠這行判斷 SDK 用的畸變模型（INVERSE／MODIFIED_BROWN_CONRADY 我們沒有支援）
    ctx = Ctx(out=tmp_path, fake=None)
    ctx.calib = _calib()
    ctx.report["stream_settings"] = {
        "color_distortion_model": "INVERSE_BROWN_CONRADY",
        "depth_distortion_model": "MODIFIED_BROWN_CONRADY",
    }
    msg = check_calib(ctx)
    assert "畸變 color INVERSE_BROWN_CONRADY／depth MODIFIED_BROWN_CONRADY" in msg
    assert "color 1280x720" in msg and "fx 690.5" in msg and "水平 FOV 86°" in msg and "平移 15.0 mm" in msg
    assert ctx.report["calib"]["color"]["intrinsics"]["fx"] == 690.5


def test_check_calib_falls_back_to_the_calib_models_without_stream_settings(tmp_path):
    ctx = Ctx(out=tmp_path, fake=Path("tum"))
    ctx.calib = _calib(t_mm=0.0, imu=False)  # 假相機：外參是單位矩陣、沒有 IMU 外參，都不算錯
    assert "畸變 color none／depth none" in check_calib(ctx)


@pytest.mark.parametrize(
    "calib, message",
    [
        (_calib(t_mm=0.0), "不合理"),
        (_calib(t_mm=3.0), "不合理"),
        (_calib(t_mm=150.0), "不合理"),
        (_calib(imu=False), "IMU 外參"),
    ],
)
def test_check_calib_rejects_implausible_real_calibration(tmp_path, calib, message):
    ctx = Ctx(out=tmp_path, fake=None)
    ctx.calib = calib
    with pytest.raises(CheckFailed, match=message):
        check_calib(ctx)


# ───────────────────────── check_disk ─────────────────────────

AC_POWER = "Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t87%; charging; 1:00 remaining\n"


def test_check_disk_measures_and_cleans_up(tmp_path, monkeypatch):
    monkeypatch.setattr(doctor, "_run", lambda cmd: AC_POWER)
    monkeypatch.setattr(doctor, "shutil", SimpleNamespace(disk_usage=lambda p: SimpleNamespace(free=200e9)))
    monkeypatch.setattr(doctor, "time", _Clock(0.01))  # 4 MB 花 0.01 秒
    ctx = Ctx(out=tmp_path / "new" / "out", fake=None, write_test_mb=4)
    msg = check_disk(ctx)  # 資料夾還不存在也行
    assert "剩 200 GB" in msg and "87%（接電源）" in msg
    assert ctx.report["disk"]["battery"] == "87%（接電源）"
    assert list(ctx.out.iterdir()) == []


def test_check_disk_fails_when_nearly_full_or_slow(tmp_path, monkeypatch):
    monkeypatch.setattr(doctor, "_run", lambda cmd: "")
    ctx = Ctx(out=tmp_path, fake=None, write_test_mb=1)
    monkeypatch.setattr(doctor, "shutil", SimpleNamespace(disk_usage=lambda p: SimpleNamespace(free=10e9)))
    with pytest.raises(CheckFailed, match="磁碟只剩 10 GB"):
        check_disk(ctx)

    monkeypatch.setattr(doctor, "shutil", SimpleNamespace(disk_usage=lambda p: SimpleNamespace(free=200e9)))
    monkeypatch.setattr(doctor, "time", _Clock(2.0))  # 1 MB 花了 2 秒 = 0.5 MB/s
    with pytest.raises(CheckFailed, match="寫入只有"):
        check_disk(ctx)
    assert ctx.report["disk"]["battery"] is None  # pmset 沒回東西就是 None，顯示成「?」


# ───────────────────────── check_stream 的門檻（真相機路徑，用固定吐幀的相機） ─────────────────────────


class _ScriptedCamera:
    """check_stream 的非 fake 路徑會自己建 OrbbecCamera；測試把它換成這個，固定吐幀與 IMU 樣本。"""

    finished = False

    def __init__(
        self, frames=10**6, gyro_per_read=0, flat_clock=False, settings=None, late_reads=0, dev_step_us=33_333, skip_reason=None
    ):
        """late_reads：前幾次 read 都逾時（第一幀很晚才來）；dev_step_us：相鄰兩幀在「裝置時間」差多少微秒。"""
        self.frames, self.gyro_per_read, self.flat_clock = frames, gyro_per_read, flat_clock
        self.late_reads, self.dev_step_us = late_reads, dev_step_us
        self.settings = settings if settings is not None else {"imu": "ok"}
        if skip_reason is not None:
            self.skip_reason = skip_reason
        self.n = self.reads = 0
        self.closed = False

    def open(self):
        return _calib(), DeviceInfo("scripted", "0", "-", "USB3.2", "-"), self.settings

    def read(self, timeout_ms):
        self.reads += 1
        if self.reads <= self.late_reads or self.n >= self.frames:
            return None
        self.n += 1
        dev = 1_000_000 if self.flat_clock else 1_000_000 + self.n * self.dev_step_us
        return FrameBundle(self.n, b"", np.zeros((2, 2), np.uint16), Stamp(dev, dev, dev), Stamp(dev + 4000, dev, dev))

    def drain_imu(self):
        return [], [ImuSample(self.n * 5000 + k, 0, 0.0, 0.0, 0.0) for k in range(self.gyro_per_read)]

    def close(self):
        self.closed = True


def _stream(tmp_path, monkeypatch, cam, step, seconds=1.0):
    monkeypatch.setattr(orbbec, "OrbbecCamera", lambda: cam)
    monkeypatch.setattr(doctor, "time", _Clock(step))
    ctx = Ctx(out=tmp_path, fake=None, seconds=seconds)
    return ctx, check_stream(ctx)


def test_check_stream_passes_with_enough_frames_and_imu(tmp_path, monkeypatch):
    cam = _ScriptedCamera(gyro_per_read=5)
    ctx, msg = _stream(tmp_path, monkeypatch, cam, step=0.01)
    s = ctx.report["stream"]
    assert s["frames"] > 90 and s["gyro_hz"] > 400 and s["timestamp_backwards"] == 0
    assert s["fps"] == pytest.approx(30.0, abs=0.1)  # 幀間隔 1/30 秒（裝置時間）= 30 fps，跟迴圈跑多快無關
    assert s["color_depth_gap_ms_median"] == pytest.approx(4.0)
    assert "color/depth 時間差中位數 4.0 ms" in msg
    assert ctx.report["stream_settings"] == {"imu": "ok"}
    assert ctx.cam is cam and ctx.calib is not None and ctx.last is not None


def test_check_stream_fails_on_low_fps(tmp_path, monkeypatch):
    cam = _ScriptedCamera(gyro_per_read=500, dev_step_us=100_000)  # 裝置每 0.1 秒才吐一幀 = 10 fps
    with pytest.raises(CheckFailed, match=r"只有 10\.0 fps"):
        _stream(tmp_path, monkeypatch, cam, step=0.1)


def test_check_stream_measures_fps_from_device_time_not_from_startup_latency(tmp_path, monkeypatch):
    # 真相機第一幀要等 1.7 秒才來（UVC 開串流的延遲），之後每 1/30 秒一幀。
    # 用「open() 之後的牆鐘時間」算會變 8 fps 而誤判 USB2；要用裝置時間戳算。
    cam = _ScriptedCamera(gyro_per_read=20, late_reads=17)
    ctx, msg = _stream(tmp_path, monkeypatch, cam, step=0.1, seconds=10.0)
    s = ctx.report["stream"]
    assert s["fps"] == pytest.approx(30.0, abs=0.1)
    assert s["seconds"] == pytest.approx(10.1, abs=0.3)  # seconds 還是牆鐘
    assert 70 < s["frames"] < 90  # 前面 17 次逾時沒有幀；牆鐘算 frames / seconds 只有 8 左右
    assert msg.startswith("30.0 fps")


def test_check_stream_with_a_single_frame_reports_zero_fps(tmp_path, monkeypatch):
    cam = _ScriptedCamera(frames=1, gyro_per_read=500)
    with pytest.raises(CheckFailed, match=r"只有 0\.0 fps"):
        _stream(tmp_path, monkeypatch, cam, step=0.01)
    assert cam.n == 1


def test_check_stream_fails_on_low_imu_rate_and_says_why(tmp_path, monkeypatch):
    cam = _ScriptedCamera(gyro_per_read=0, settings={"imu": "開不起來：busy"})
    with pytest.raises(CheckFailed, match="IMU 只有 0 Hz（開不起來：busy）"):
        _stream(tmp_path, monkeypatch, cam, step=0.01)


def test_check_stream_fails_without_any_frame(tmp_path, monkeypatch):
    with pytest.raises(CheckFailed, match="沒拿到任何完整幀") as e:
        _stream(tmp_path, monkeypatch, _ScriptedCamera(frames=0), step=0.01)
    assert str(e.value) == "1 秒內沒拿到任何完整幀"  # 相機沒說跳過原因就不加


def test_check_stream_says_why_frames_were_skipped(tmp_path, monkeypatch):
    cam = _ScriptedCamera(frames=0, skip_reason="depth 資料長度 100，應為 200")
    with pytest.raises(CheckFailed) as e:
        _stream(tmp_path, monkeypatch, cam, step=0.01)
    assert str(e.value) == "1 秒內沒拿到任何完整幀（depth 資料長度 100，應為 200）"


def test_check_stream_fails_when_timestamps_go_backwards(tmp_path, monkeypatch):
    with pytest.raises(CheckFailed, match="時間戳倒退"):
        _stream(tmp_path, monkeypatch, _ScriptedCamera(gyro_per_read=5, flat_clock=True), step=0.01)
