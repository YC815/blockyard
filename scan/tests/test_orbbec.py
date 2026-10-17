"""OrbbecCamera、camset，以及 doctor 的 SDK 路徑。

真相機週一才有，所以這裡用一個形狀照 pyorbbecsdk.pyi 的假 SDK，把 Python 這一側的接線全部跑過一遍。
SDK 真正的行為（外參單位、callback 在哪個執行緒、設定會不會保留…）只能到時候用 scan doctor 驗。
"""

import itertools
import json
import time
from collections import deque
from functools import cache
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from scan import doctor, orbbec
from scan.calib import Distortion, Intrinsics
from scan.cli import main
from scan.frames import CameraError, DeviceInfo, ImuSample, Stamp
from scan.orbbec import to_distortion, to_extrinsic, to_intrinsics, translation_m
from scan.rawfmt import SegmentReader
from scan.record import RecordConfig, Recorder


def test_translation_m_converts_millimetres():
    assert translation_m([15.0, 0.0, 0.0]) == pytest.approx((0.015, 0.0, 0.0))
    assert translation_m([0.015, 0.0, 0.0]) == pytest.approx((0.015, 0.0, 0.0))


def test_to_extrinsic():
    e = SimpleNamespace(rot=np.eye(3, dtype=np.float32).ravel(), transform=np.array([-15.0, 0.2, 0.1], np.float32))
    x = to_extrinsic(e)
    assert x.rotation == (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
    assert x.translation == pytest.approx((-0.015, 0.0002, 0.0001))


def test_to_intrinsics():
    i = to_intrinsics(SimpleNamespace(width=1280, height=720, fx=690.5, fy=690.1, cx=640.2, cy=360.3))
    assert (i.width, i.height, i.fx) == (1280, 720, 690.5)


def _dist(name, **k):
    base = dict(k1=0.0, k2=0.0, k3=0.0, k4=0.0, k5=0.0, k6=0.0, p1=0.0, p2=0.0)
    base.update(k)
    return SimpleNamespace(model=SimpleNamespace(name=name), **base)


def test_to_distortion_models():
    assert to_distortion(_dist("NONE")) == Distortion()
    bc = to_distortion(_dist("BROWN_CONRADY", k1=0.1, k2=-0.2, k3=0.03, p1=0.001, p2=0.002))
    assert bc == Distortion("brown_conrady", (0.1, -0.2, 0.001, 0.002, 0.03, 0.0, 0.0, 0.0))
    kb = to_distortion(_dist("KANNALA_BRANDT4", k1=0.1, k2=0.2, k3=0.3, k4=0.4))
    assert kb == Distortion("kannala_brandt4", (0.1, 0.2, 0.3, 0.4))


def test_camera_without_sdk_raises(monkeypatch):
    monkeypatch.setattr(orbbec, "ob", None)
    with pytest.raises(CameraError):
        orbbec.OrbbecCamera()


# ───────────────────────── addendum §1：係數全 0 的畸變 ─────────────────────────


def test_to_distortion_zero_coefficients_mean_no_distortion():
    # SDK 用 KANNALA_BRANDT4／BROWN_CONRADY_K6 加全 0 表示「沒有畸變」；calib 裡全 0 的 KB 是等距魚眼，不能漏過去
    assert to_distortion(_dist("KANNALA_BRANDT4")) == Distortion()
    assert to_distortion(_dist("BROWN_CONRADY_K6")) == Distortion()


def test_to_distortion_zero_check_covers_every_coefficient():
    only_p1 = to_distortion(_dist("BROWN_CONRADY", p1=0.001))
    assert only_p1 == Distortion("brown_conrady", (0.0, 0.0, 0.001, 0.0, 0.0, 0.0, 0.0, 0.0))
    only_k6 = to_distortion(_dist("BROWN_CONRADY_K6", k6=1e-6))
    assert only_k6 == Distortion("brown_conrady", (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1e-6))
    only_k4 = to_distortion(_dist("KANNALA_BRANDT4", k4=0.01))
    assert only_k4 == Distortion("kannala_brandt4", (0.0, 0.0, 0.0, 0.01))
    assert to_distortion(_dist("NONE", k1=0.5)) == Distortion()  # 模型說沒有就是沒有


# ───────────────────────── addendum §3：曝光上限與 preset 設定失敗 ─────────────────────────

AE_PID = "OB_PROP_COLOR_AE_MAX_EXPOSURE_INT"


@pytest.fixture
def ae_sdk(monkeypatch):
    monkeypatch.setattr(
        orbbec,
        "ob",
        SimpleNamespace(
            OBPropertyID=SimpleNamespace(OB_PROP_COLOR_AE_MAX_EXPOSURE_INT=AE_PID),
            OBPermissionType=SimpleNamespace(PERMISSION_READ="R", PERMISSION_READ_WRITE="RW"),
        ),
    )


def _ae_device(set_error=None):
    state = {"now": 500, "set": []}

    def set_int_property(pid, value):
        if set_error is not None:
            raise set_error
        state["set"].append((pid, value))
        state["now"] = value

    dev = SimpleNamespace(
        is_property_supported=lambda pid, perm: True,
        get_int_property_range=lambda pid: SimpleNamespace(
            min=1, max=1000, step=1, default_value=500, current=state["now"]
        ),
        get_int_property=lambda pid: state["now"],
        set_int_property=set_int_property,
    )
    return dev, state


def test_set_color_ae_max_scales_the_default_by_ratio(ae_sdk):
    dev, state = _ae_device()
    r = orbbec.set_color_ae_max(dev, 0.3)
    assert state["set"] == [(AE_PID, 150)]
    assert r["supported"] is True
    assert r["set"] == 150
    assert r["now"] == 150
    assert "error" not in r


def test_set_color_ae_max_clamps_to_the_device_range(ae_sdk):
    dev, _ = _ae_device()
    assert orbbec.set_color_ae_max(dev, 5.0)["set"] == 1000
    assert orbbec.set_color_ae_max(dev, 0.0001)["set"] == 1


def test_set_color_ae_max_failure_does_not_raise(ae_sdk):
    dev, _ = _ae_device(set_error=RuntimeError("唯讀"))
    r = orbbec.set_color_ae_max(dev, 0.3)  # 設定失敗不能讓錄影開不起來
    assert r["error"] == "唯讀"
    assert r["supported"] is True
    assert r["now"] == 500  # 照實回報目前的值
    assert "set" not in r


def test_ae_max_reports_unsupported_when_the_property_is_missing_or_read_only(ae_sdk):
    dev = SimpleNamespace(is_property_supported=lambda pid, perm: perm == "R")  # 只讀，不能寫
    assert orbbec.color_ae_max(SimpleNamespace(is_property_supported=lambda pid, perm: False)) == {"supported": False}
    assert orbbec.set_color_ae_max(dev, 0.3) == {"supported": False}


def test_color_ae_max_read_failure_is_reported_not_raised(ae_sdk):
    # 這個值只是記進 meta.json 的資訊，讀不到不能讓錄影開不起來
    def boom(pid):
        raise RuntimeError("usb 掉了")

    dev = SimpleNamespace(is_property_supported=lambda pid, perm: True, get_int_property_range=boom)
    assert orbbec.color_ae_max(dev) == {"error": "usb 掉了"}


def test_presets_lists_names_and_reports_errors():
    dev = SimpleNamespace(get_available_preset_list=lambda: ["Default", "High Accuracy"], get_current_preset_name=lambda: "Default")
    assert orbbec.presets(dev) == {"available": ["Default", "High Accuracy"], "current": "Default"}

    def boom():
        raise RuntimeError("不支援")

    assert orbbec.presets(SimpleNamespace(get_available_preset_list=boom)) == {"error": "不支援"}


# ───────────────────────── addendum §5：open() 可以在 close() 之後再呼叫 ─────────────────────────


def test_reset_state_clears_leftovers(monkeypatch):
    monkeypatch.setattr(orbbec, "ob", SimpleNamespace())  # __init__ 不碰 SDK
    cam = orbbec.OrbbecCamera()
    cam._imu_profiles["accel"] = object()
    cam._accel.append(ImuSample(1, 1, 0.0, 0.0, 0.0))
    cam._gyro.append(ImuSample(1, 1, 0.0, 0.0, 0.0))
    cam.finished = True
    cam._reset_state()
    assert cam._imu_profiles == {}
    assert cam._accel == []
    assert cam._gyro == []
    assert cam.finished is False


class _StopRaises:
    def __init__(self):
        self.stops = 0

    def stop(self):
        self.stops += 1
        raise RuntimeError("device gone")


def test_close_is_idempotent_and_survives_a_lost_device(monkeypatch):
    monkeypatch.setattr(orbbec, "ob", SimpleNamespace())
    cam = orbbec.OrbbecCamera()
    cam._pipeline, cam._imu_pipeline = _StopRaises(), _StopRaises()
    main_p, imu_p = cam._pipeline, cam._imu_pipeline
    cam.close()
    cam.close()
    assert (main_p.stops, imu_p.stops) == (1, 1)
    assert cam._pipeline is None and cam._imu_pipeline is None
    assert cam.finished is False  # 真相機永遠不會播完


# ───────────────────────── 假 SDK ─────────────────────────


def _enum(*names):
    return SimpleNamespace(**{n: SimpleNamespace(name=n) for n in names})


def _ext(*t_mm):
    """OBExtrinsic：rot 是 float32 的 9 個數（row-major），transform 是 float32 的平移，單位毫米。"""
    return SimpleNamespace(rot=np.eye(3, dtype=np.float32).ravel(), transform=np.array(t_mm, np.float32))


@cache
def _jpeg(width, height):
    ok, buf = cv2.imencode(".jpg", np.full((height, width, 3), 90, np.uint8))
    assert ok
    return buf.tobytes()


class FakeProfile:
    """VideoStreamProfile／AccelStreamProfile／GyroStreamProfile 共用的替身。"""

    def __init__(self, fmt, width=0, height=0, fps=0, intrinsic=None, distortion=None, extrinsic=None):
        self.fmt, self.width, self.height, self.fps = fmt, width, height, fps
        self.intrinsic, self.distortion, self.extrinsic = intrinsic, distortion, extrinsic
        self.extrinsic_targets = []

    def as_video_stream_profile(self):
        return self

    def get_format(self):
        return self.fmt

    def get_width(self):
        return self.width

    def get_height(self):
        return self.height

    def get_fps(self):
        return self.fps

    def get_intrinsic(self):
        return self.intrinsic

    def get_distortion(self):
        return self.distortion

    def get_extrinsic_to(self, other):
        self.extrinsic_targets.append(other)
        return self.extrinsic


class FakeProfileList:
    def __init__(self, profiles):
        self._profiles = list(profiles)

    def __len__(self):
        return len(self._profiles)

    def __getitem__(self, i):
        return self._profiles[i]

    def get_video_stream_profile(self, width=0, height=0, fmt=None, fps=0):
        for p in self._profiles:
            if (p.width, p.height, p.fmt, p.fps) == (width, height, fmt, fps):
                return p
        raise RuntimeError(f"沒有 {width}x{height}@{fps}")


class FakeDevice:
    def __init__(self, usb, firmware):
        self.usb, self.firmware = usb, firmware
        self.calls = []
        self.presets = ["Default", "High Accuracy"]
        self.current_preset = "Default"
        self.load_preset_error = None
        self.ae = {"min": 1, "max": 1000, "default": 500, "now": 500}
        self.ae_writable = True
        self.set_error = None
        self.timer_sync_error = self.global_ts_error = None
        self.global_ts_supported = True

    def timer_sync_with_host(self):
        if self.timer_sync_error is not None:
            raise self.timer_sync_error
        self.calls.append("timer_sync_with_host")

    def is_global_timestamp_supported(self):
        return self.global_ts_supported

    def enable_global_timestamp(self, enable):
        if self.global_ts_error is not None:
            raise self.global_ts_error
        self.calls.append(("enable_global_timestamp", enable))

    def load_preset(self, name):
        if self.load_preset_error is not None:
            raise self.load_preset_error
        self.calls.append(("load_preset", name))
        self.current_preset = name

    def get_available_preset_list(self):
        return list(self.presets)

    def get_current_preset_name(self):
        return self.current_preset

    def is_property_supported(self, pid, permission):
        return self.ae_writable or permission.name == "PERMISSION_READ"

    def get_int_property_range(self, pid):
        a = self.ae
        return SimpleNamespace(min=a["min"], max=a["max"], step=1, default_value=a["default"], current=a["now"])

    def get_int_property(self, pid):
        return self.ae["now"]

    def set_int_property(self, pid, value):
        if self.set_error is not None:
            raise self.set_error
        self.calls.append(("set_int_property", pid, value))
        self.ae["now"] = value

    def get_device_info(self):
        return SimpleNamespace(
            get_name=lambda: "Orbbec Gemini 336L",
            get_serial_number=lambda: "CP1234567",
            get_firmware_version=lambda: self.firmware,
            get_connection_type=lambda: self.usb,
            get_pid=lambda: 0x0807,
        )


class FakeConfig:
    def __init__(self):
        self.streams, self.accel, self.gyro, self.mode = [], False, False, None

    def enable_stream(self, profile):
        self.streams.append(profile)

    def enable_accel_stream(self):
        self.accel = True

    def enable_gyro_stream(self):
        self.gyro = True

    def set_frame_aggregate_output_mode(self, mode):
        self.mode = mode


class FakePipeline:
    def __init__(self, sdk, device):
        self.sdk, self.device = sdk, device
        self.imu = device is not None  # ob.Pipeline(device) 是 IMU 那條，ob.Pipeline() 是影像那條
        self.config = self.callback = None
        self.stops = 0
        sdk.pipelines.append(self)

    def get_device(self):
        return self.sdk.device

    def get_stream_profile_list(self, sensor_type):
        return {"COLOR_SENSOR": self.sdk.color_list, "DEPTH_SENSOR": self.sdk.depth_list}[sensor_type.name]

    def get_d2c_depth_profile_list(self, color_profile, mode):
        return self.sdk.d2c_list

    def start(self, config, callback=None):
        error = self.sdk.imu_start_error if callback is not None else self.sdk.start_error
        if error is not None:
            raise error
        self.config, self.callback = config, callback
        if callback is not None:
            self.sdk.imu_callback = callback
            self.sdk.feed_imu(self.sdk.imu_on_start)

    def stop(self):
        self.stops += 1

    def wait_for_frames(self, timeout_ms):
        if self.sdk.read_error is not None:
            raise self.sdk.read_error
        if not self.sdk.framesets:
            time.sleep(0.002)  # 真的 wait_for_frames 要逾時才回 None；不要讓呼叫端空轉
            return None
        self.sdk.feed_imu(self.sdk.imu_per_wait)
        return self.sdk.framesets.popleft()


class FakeImuFrame:
    def __init__(self, profile, t_us, x, y, z):
        self.profile, self.t_us, self.xyz = profile, t_us, (x, y, z)

    def get_stream_profile(self):
        return self.profile

    def get_timestamp_us(self):
        return self.t_us

    def get_global_timestamp_us(self):
        return self.t_us + 5_000_000

    def get_x(self):
        return self.xyz[0]

    def get_y(self):
        return self.xyz[1]

    def get_z(self):
        return self.xyz[2]


class FakeImuSet:
    def __init__(self, accel=None, gyro=None):
        self.accel, self.gyro = accel, gyro

    def get_accel_frame(self):
        return self.accel

    def get_gyro_frame(self):
        return self.gyro


class FakeVideoFrame:
    def __init__(self, fmt, data, index, t_us, width=0, height=0, scale=1.0, data_size=None):
        self.fmt, self.data, self.index, self.t_us = fmt, data, index, t_us
        self.width, self.height, self.scale = width, height, scale
        self.data_size = data.size if data_size is None else data_size

    def get_format(self):
        return self.fmt

    def get_data(self):  # 真的 Frame.get_data() 回 NDArray[uint8]
        return self.data

    def get_data_size(self):
        return self.data_size

    def get_index(self):
        return self.index

    def get_timestamp_us(self):
        return self.t_us

    def get_global_timestamp_us(self):
        return self.t_us + 1_000_000

    def get_system_timestamp_us(self):
        return self.t_us + 2_000_000

    def get_width(self):
        return self.width

    def get_height(self):
        return self.height

    def get_depth_scale(self):
        return self.scale


class FakeFrameSet:
    def __init__(self, color, depth):
        self.color, self.depth = color, depth

    def get_color_frame(self):
        return self.color

    def get_depth_frame(self):
        return self.depth


class FakeSdk:
    """pyorbbecsdk 的替身。每建一條新的影像 Pipeline() 就多一代（generation），
    讓「重開前後」的 IMU profile 與外參可以區分：accel 平移 = (generation, 2, 3) mm，gyro = (4·generation, 5, 6) mm。"""

    def __init__(self, usb="USB3.2", firmware="1.2.20"):
        self.OBFormat = _enum("RGB", "MJPG", "YUYV", "Y16")
        self.OBSensorType = _enum("COLOR_SENSOR", "DEPTH_SENSOR")
        self.OBPropertyID = SimpleNamespace(OB_PROP_COLOR_AE_MAX_EXPOSURE_INT=AE_PID)
        self.OBPermissionType = _enum("PERMISSION_READ", "PERMISSION_READ_WRITE")
        self.OBFrameAggregateOutputMode = _enum("FULL_FRAME_REQUIRE")
        self.OBAlignMode = _enum("HW_MODE")
        self.device = FakeDevice(usb, firmware)
        self.pipelines: list[FakePipeline] = []
        self.generation = 0
        self.pipeline_error = self.start_error = self.imu_start_error = self.read_error = None
        self.framesets: deque = deque()
        self.imu_on_start = 1  # IMU pipeline 一 start 就收到幾筆
        self.imu_per_wait = 0  # 每次 wait_for_frames 之前 IMU 又收到幾筆
        self.imu_callback = None
        self.imu_profiles: dict = {}
        self._imu_t = 0

        f = self.OBFormat
        color_intr = SimpleNamespace(width=1280, height=720, fx=690.5, fy=690.1, cx=640.2, cy=360.3)
        depth_intr = SimpleNamespace(width=848, height=480, fx=430.0, fy=430.0, cx=424.0, cy=240.0)
        self.color_dist = _dist("BROWN_CONRADY", k1=0.1, k2=-0.2, k3=0.03, p1=0.001, p2=0.002)
        self.depth_dist = _dist("NONE")
        self.color_p = FakeProfile(f.MJPG, 1280, 720, 30, color_intr, self.color_dist)
        self.depth_p = FakeProfile(f.Y16, 848, 480, 30, depth_intr, self.depth_dist, _ext(-15.0, 0.2, 0.1))
        self.color_list = FakeProfileList(
            [self.color_p, FakeProfile(f.MJPG, 640, 480, 30), FakeProfile(f.YUYV, 640, 480, 30)]
        )
        self.depth_list = FakeProfileList([self.depth_p, FakeProfile(f.Y16, 640, 480, 30)])
        self.d2c_list = FakeProfileList([FakeProfile(f.Y16, 640, 480, 30)])

    def Pipeline(self, device=None):
        if self.pipeline_error is not None:
            raise self.pipeline_error
        if device is None:
            self.generation += 1
            g = float(self.generation)
            self.imu_profiles = {
                "accel": FakeProfile("ACCEL", extrinsic=_ext(g, 2.0, 3.0)),
                "gyro": FakeProfile("GYRO", extrinsic=_ext(4.0 * g, 5.0, 6.0)),
            }
        return FakePipeline(self, device)

    def Config(self):
        return FakeConfig()

    def get_version(self):
        return "2.9.3"

    def feed_imu(self, n):
        for _ in range(n):
            self._imu_t += 5000
            self.imu_callback(
                FakeImuSet(
                    FakeImuFrame(self.imu_profiles["accel"], self._imu_t, 0.1, -9.8, 0.2),
                    FakeImuFrame(self.imu_profiles["gyro"], self._imu_t, 0.01, 0.02, 0.03),
                )
            )

    def frameset(self, index, t_us, *, depth_value=2000, scale=1.0, color_fmt=None, with_depth=True):
        jpeg = _jpeg(1280, 720)
        padded = np.frombuffer(jpeg + b"\0" * 16, np.uint8)  # 真的 buffer 可能比有效資料長，所以要照 get_data_size() 切
        color = FakeVideoFrame(color_fmt or self.OBFormat.MJPG, padded, index, t_us, 1280, 720, data_size=len(jpeg))
        raw = np.full((480, 848), depth_value, np.uint16)
        depth = FakeVideoFrame(self.OBFormat.Y16, raw.view(np.uint8).ravel(), index, t_us + 4000, 848, 480, scale)
        return FakeFrameSet(color, depth if with_depth else None)


@pytest.fixture
def sdk(monkeypatch):
    s = FakeSdk()
    monkeypatch.setattr(orbbec, "ob", s)
    monkeypatch.setattr(orbbec, "needs_sudo", lambda: False)  # 不讓測試結果看主機是不是 root
    return s


# ───────────────────────── OrbbecCamera.open() ─────────────────────────


def test_open_builds_calib_info_and_settings(sdk):
    cam = orbbec.OrbbecCamera(ae_max_ratio=0.3, preset="High Accuracy")
    calib, info, settings = cam.open()

    assert calib.color.intrinsics == Intrinsics(1280, 720, 690.5, 690.1, 640.2, 360.3)
    assert calib.color.distortion == Distortion("brown_conrady", (0.1, -0.2, 0.001, 0.002, 0.03, 0.0, 0.0, 0.0))
    assert calib.depth.intrinsics == Intrinsics(848, 480, 430.0, 430.0, 424.0, 240.0)
    assert calib.depth.distortion == Distortion()
    assert calib.depth_to_color.translation == pytest.approx((-0.015, 0.0002, 0.0001))  # SDK 的毫米 → 公尺
    assert calib.accel_to_color.translation == pytest.approx((0.001, 0.002, 0.003))
    assert calib.gyro_to_color.translation == pytest.approx((0.004, 0.005, 0.006))
    assert info == DeviceInfo("Orbbec Gemini 336L", "CP1234567", "1.2.20", "USB3.2", "2.9.3")
    assert settings == {
        "global_timestamp": True,
        "preset": {"available": ["Default", "High Accuracy"], "current": "High Accuracy"},
        "color_ae_max": {"supported": True, "default": 500, "min": 1, "max": 1000, "now": 150, "set": 150},
        "imu": "ok",
        "color": "1280x720 MJPG @30",
        "depth": "848x480 Y16 @30",
        "color_distortion_model": "BROWN_CONRADY",
        "depth_distortion_model": "NONE",
    }
    assert json.loads(json.dumps(settings)) == settings  # 每段的 meta.json 直接 json.dumps，裡面不能有 SDK 物件
    assert sdk.device.calls == [
        "timer_sync_with_host",
        ("enable_global_timestamp", True),
        ("load_preset", "High Accuracy"),
        ("set_int_property", AE_PID, 150),
    ]

    assert sdk.depth_p.extrinsic_targets == [sdk.color_p]  # 外參都是「到 color」
    assert [p.extrinsic_targets for p in sdk.imu_profiles.values()] == [[sdk.color_p], [sdk.color_p]]

    main_p, imu_p = sdk.pipelines
    assert main_p.config.streams == [sdk.color_p, sdk.depth_p]
    assert main_p.config.mode is sdk.OBFrameAggregateOutputMode.FULL_FRAME_REQUIRE
    assert main_p.callback is None
    assert imu_p.imu and imu_p.device is sdk.device and imu_p.config.accel and imu_p.config.gyro
    assert imu_p.callback == cam._on_imu


def test_open_without_options_only_reads_the_exposure_setting(sdk):
    cam = orbbec.OrbbecCamera()
    _, _, settings = cam.open()
    assert settings["color_ae_max"] == {"supported": True, "default": 500, "min": 1, "max": 1000, "now": 500}
    assert settings["preset"]["current"] == "Default"
    assert sdk.device.calls == ["timer_sync_with_host", ("enable_global_timestamp", True)]  # 沒載 preset、沒寫曝光


def test_reopen_after_close_takes_imu_extrinsics_from_the_new_session(sdk):
    cam = orbbec.OrbbecCamera()
    first, _, _ = cam.open()
    cam.close()
    cam.finished = True
    second, _, settings = cam.open()  # 錄影中斷自動重開：close() 之後同一個物件再 open()
    assert first.accel_to_color.translation == pytest.approx((0.001, 0.002, 0.003))
    assert second.accel_to_color.translation == pytest.approx((0.002, 0.002, 0.003))  # 新的一代，不是舊 session 留下的
    assert second.gyro_to_color.translation == pytest.approx((0.008, 0.005, 0.006))
    assert settings["imu"] == "ok"
    assert cam.finished is False
    accel, gyro = cam.drain_imu()
    assert len(accel) == len(gyro) == 1  # 只有新 session 的樣本，舊的已清掉


def test_open_wraps_preset_failure_in_camera_error(sdk):
    sdk.device.load_preset_error = RuntimeError("bad preset")
    cam = orbbec.OrbbecCamera(preset="Nope")
    with pytest.raises(CameraError) as e:
        cam.open()
    assert str(e.value) == "載入 depth preset「Nope」失敗：bad preset；可用：['Default', 'High Accuracy']"
    assert isinstance(e.value.__cause__, RuntimeError)
    assert all(p.config is None for p in sdk.pipelines)  # 還沒開串流


def test_open_tolerates_timestamp_sync_problems(sdk):
    sdk.device.timer_sync_error = RuntimeError("不支援")  # 同步失敗只是少了對時，不影響錄影
    sdk.device.global_ts_error = RuntimeError("busy")
    _, _, settings = orbbec.OrbbecCamera().open()
    assert settings["global_timestamp"] == "失敗：busy"

    sdk.device.global_ts_supported = False
    _, _, settings = orbbec.OrbbecCamera().open()
    assert "global_timestamp" not in settings  # 裝置不支援就不記


def test_open_continues_when_the_exposure_cannot_be_set(sdk):
    sdk.device.set_error = RuntimeError("唯讀")
    _, _, settings = orbbec.OrbbecCamera(ae_max_ratio=0.3).open()  # 錄影照常，結果記在 settings
    assert settings["color_ae_max"]["error"] == "唯讀"
    assert settings["color_ae_max"]["now"] == 500
    assert settings["imu"] == "ok"  # 後面的步驟照走


def test_open_records_a_read_only_exposure_property_as_unsupported(sdk):
    sdk.device.ae_writable = False
    _, _, settings = orbbec.OrbbecCamera(ae_max_ratio=0.3).open()
    assert settings["color_ae_max"] == {"supported": False}


@pytest.mark.parametrize("needs_sudo, expected", [(True, "sudo scan/.venv/bin/scan"), (False, "RTAB-Map")])
def test_open_without_device_raises_camera_error_with_hint(sdk, monkeypatch, needs_sudo, expected):
    monkeypatch.setattr(orbbec, "needs_sudo", lambda: needs_sudo)
    sdk.pipeline_error = RuntimeError("no device")
    with pytest.raises(CameraError, match="找不到相機或開不起來：no device") as e:
        orbbec.OrbbecCamera().open()
    assert expected in str(e.value)


def test_open_lists_what_the_device_offers_when_the_profile_is_missing(sdk):
    with pytest.raises(CameraError) as e:
        orbbec.OrbbecCamera(color=(1920, 1080, 30)).open()
    assert "找不到 1920x1080@30" in str(e.value)
    assert "1280x720 MJPG @30" in str(e.value) and "640x480 YUYV @30" in str(e.value)


def test_open_stream_start_failure(sdk):
    sdk.start_error = RuntimeError("busy")
    with pytest.raises(CameraError, match="串流開不起來：busy"):
        orbbec.OrbbecCamera().open()


def test_open_survives_imu_that_wont_start(sdk):
    sdk.imu_start_error = RuntimeError("busy")
    cam = orbbec.OrbbecCamera()
    calib, _, settings = cam.open()
    assert settings["imu"] == "開不起來：busy"
    assert calib.accel_to_color is None and calib.gyro_to_color is None
    assert cam._imu_pipeline is None
    assert cam._pipeline is not None  # 影像照樣開著


def test_open_survives_imu_without_extrinsics(sdk, monkeypatch):
    sdk.imu_on_start = 0  # IMU pipeline 開了，但一個樣本都沒收到
    ticks = itertools.count(0.0, 0.5)
    monkeypatch.setattr(orbbec, "time", SimpleNamespace(monotonic=lambda: next(ticks), sleep=lambda s: None))
    calib, _, settings = orbbec.OrbbecCamera().open()
    assert settings["imu"].startswith("有開但拿不到外參")
    assert calib.accel_to_color is None and calib.gyro_to_color is None


def test_open_without_imu_does_not_touch_it(sdk):
    _, _, settings = orbbec.OrbbecCamera(imu=False).open()
    assert "imu" not in settings
    assert [p.imu for p in sdk.pipelines] == [False]


# ───────────────────────── read() / drain_imu() / close() ─────────────────────────


def test_read_converts_the_frameset_into_a_bundle(sdk):
    cam = orbbec.OrbbecCamera()
    cam.open()
    fs = sdk.frameset(7, 1_000_000)
    sdk.framesets.append(fs)
    b = cam.read(100)
    assert b.index == 7
    assert b.color_jpeg == _jpeg(1280, 720)  # 只取 get_data_size() 那麼多，不含 buffer 尾巴
    assert b.depth_mm.dtype == np.uint16 and b.depth_mm.shape == (480, 848)
    assert int(b.depth_mm[0, 0]) == 2000
    assert b.color == Stamp(1_000_000, 2_000_000, 3_000_000)
    assert b.depth == Stamp(1_004_000, 2_004_000, 3_004_000)
    fs.depth.data[:] = 0  # SDK 之後會重用 buffer
    assert int(b.depth_mm[0, 0]) == 2000


def test_read_applies_the_depth_scale(sdk):
    cam = orbbec.OrbbecCamera()
    cam.open()
    sdk.framesets.append(sdk.frameset(0, 0, depth_value=20000, scale=0.1))
    sdk.framesets.append(sdk.frameset(1, 0, depth_value=40000, scale=2.0))
    assert int(cam.read(100).depth_mm[0, 0]) == 2000
    assert int(cam.read(100).depth_mm[0, 0]) == 65535  # 超過 uint16 就夾住，不要繞回 0


def test_read_returns_none_for_timeouts_and_unusable_frames(sdk):
    cam = orbbec.OrbbecCamera()
    cam.open()
    assert cam.read(100) is None  # 逾時
    sdk.framesets.append(sdk.frameset(0, 0, with_depth=False))
    assert cam.read(100) is None  # 缺 depth
    sdk.framesets.append(sdk.frameset(1, 0, color_fmt=sdk.OBFormat.YUYV))
    assert cam.read(100) is None  # 不是 MJPG，不能當 JPEG 存


def test_read_failure_becomes_camera_error(sdk):
    cam = orbbec.OrbbecCamera()
    cam.open()
    sdk.read_error = RuntimeError("usb")
    with pytest.raises(CameraError, match="讀取失敗：usb"):
        cam.read(100)
    with pytest.raises(CameraError):
        orbbec.OrbbecCamera().read(100)  # 還沒 open


def test_imu_callback_buffers_samples_until_drained(monkeypatch):
    monkeypatch.setattr(orbbec, "ob", SimpleNamespace())
    cam = orbbec.OrbbecCamera()
    pa, pg = object(), object()
    cam._on_imu(FakeImuSet(FakeImuFrame(pa, 1000, 0.1, -9.8, 0.2), FakeImuFrame(pg, 1000, 0.01, 0.02, 0.03)))
    cam._on_imu(FakeImuSet(accel=FakeImuFrame(pa, 2000, 0.0, -9.7, 0.0)))  # 只有加速度計
    cam._on_imu(SimpleNamespace(as_frame_set=lambda: FakeImuSet(gyro=FakeImuFrame(pg, 3000, 0.0, 0.0, 0.0))))
    cam._on_imu(None)
    accel, gyro = cam.drain_imu()
    assert accel == [ImuSample(1000, 5_001_000, 0.1, -9.8, 0.2), ImuSample(2000, 5_002_000, 0.0, -9.7, 0.0)]
    assert [s.t_dev_us for s in gyro] == [1000, 3000]
    assert cam.drain_imu() == ([], [])
    assert cam._imu_profiles == {"accel": pa, "gyro": pg}


def test_imu_callback_without_global_timestamp_uses_zero(monkeypatch):
    monkeypatch.setattr(orbbec, "ob", SimpleNamespace())
    cam = orbbec.OrbbecCamera()
    f = FakeImuFrame(object(), 1000, 1.0, 2.0, 3.0)

    def unsupported():
        raise RuntimeError("不支援")

    f.get_global_timestamp_us = unsupported
    cam._on_imu(FakeImuSet(accel=f))
    assert cam.drain_imu()[0] == [ImuSample(1000, 0, 1.0, 2.0, 3.0)]


def _raises():
    raise RuntimeError("SDK 壞了")


@pytest.mark.parametrize("what", ["frameset", "value", "profile"])
def test_imu_callback_never_raises_into_the_sdk_thread(monkeypatch, what):
    # callback 是 SDK 的執行緒呼叫的；Python 例外丟回去可能讓整個行程 abort
    monkeypatch.setattr(orbbec, "ob", SimpleNamespace())
    cam = orbbec.OrbbecCamera()
    frame = FakeImuFrame(object(), 1000, 0.0, 0.0, 0.0)
    if what == "frameset":
        frames = SimpleNamespace(get_accel_frame=_raises, get_gyro_frame=_raises)
    elif what == "value":
        frame.get_x = _raises
        frames = FakeImuSet(accel=frame)
    else:
        frame.get_stream_profile = _raises
        frames = FakeImuSet(accel=frame)
    cam._on_imu(frames)  # 不丟例外
    assert cam.drain_imu() == ([], [])
    cam._on_imu(FakeImuSet(accel=FakeImuFrame(object(), 2000, 0.0, 0.0, 0.0)))  # 之後的樣本照常收
    assert [s.t_dev_us for s in cam.drain_imu()[0]] == [2000]


def test_imu_buffer_is_capped_and_keeps_the_newest(monkeypatch):
    monkeypatch.setattr(orbbec, "ob", SimpleNamespace())
    monkeypatch.setattr(orbbec, "IMU_BUFFER_MAX", 10)
    cam = orbbec.OrbbecCamera()
    for t in range(1, 26):
        cam._on_imu(FakeImuSet(accel=FakeImuFrame(object(), t, 0.0, 0.0, 0.0)))
    accel, _ = cam.drain_imu()
    assert len(accel) <= 10
    assert accel[-1].t_dev_us == 25
    assert accel[0].t_dev_us > 1


def test_imu_samples_arriving_while_drained_are_not_lost(monkeypatch):
    # 相機執行緒 drain_imu() 剛好卡在 SDK 執行緒取到 frame、還沒進鎖之間：樣本要進新的緩衝，不能丟給已經交出去的舊 list
    monkeypatch.setattr(orbbec, "ob", SimpleNamespace())
    cam = orbbec.OrbbecCamera()

    class DrainedMidway(FakeImuSet):
        def get_gyro_frame(self):
            cam.drain_imu()
            return super().get_gyro_frame()

    p = object()
    cam._on_imu(DrainedMidway(FakeImuFrame(p, 1000, 0.1, 0.2, 0.3), FakeImuFrame(p, 1000, 0.4, 0.5, 0.6)))
    accel, gyro = cam.drain_imu()
    assert len(accel) == 1 and len(gyro) == 1


def test_close_stops_both_pipelines_once(sdk):
    cam = orbbec.OrbbecCamera()
    cam.open()
    cam.close()
    cam.close()
    assert [p.stops for p in sdk.pipelines] == [1, 1]


# ───────────────────────── 小工具 ─────────────────────────


def test_describe_and_pick_profile(sdk):
    f = sdk.OBFormat
    assert orbbec.describe(sdk.color_p) == "1280x720 MJPG @30"
    assert orbbec.video_profiles(sdk.color_list) == ["1280x720 MJPG @30", "640x480 MJPG @30", "640x480 YUYV @30"]
    assert orbbec.video_profiles(FakeProfileList([sdk.color_p, object()])) == ["1280x720 MJPG @30"]  # 讀不出來的跳過
    picked = orbbec.pick_profile(sdk.color_list, 640, 480, (f.RGB, f.YUYV), 30)  # 第一個格式沒有就換下一個
    assert (picked.width, picked.fmt) == (640, f.YUYV)
    with pytest.raises(CameraError, match=r"找不到 1920x1080@30 的 profile；裝置提供：1280x720 MJPG @30, 640x480"):
        orbbec.pick_profile(sdk.color_list, 1920, 1080, (f.MJPG,), 30)


def test_stamp_falls_back_to_zero_without_global_timestamp():
    def unsupported():
        raise RuntimeError("不支援")

    f = SimpleNamespace(get_timestamp_us=lambda: 5, get_system_timestamp_us=lambda: 7, get_global_timestamp_us=unsupported)
    assert orbbec.stamp(f) == Stamp(5, 0, 7)
    f.get_global_timestamp_us = lambda: 6
    assert orbbec.stamp(f) == Stamp(5, 6, 7)


@pytest.mark.parametrize("platform, euid, sudo", [("darwin", 501, True), ("darwin", 0, False), ("linux", 1000, False)])
def test_needs_sudo_only_on_macos_without_root(monkeypatch, platform, euid, sudo):
    monkeypatch.setattr(orbbec.sys, "platform", platform)
    monkeypatch.setattr(orbbec.os, "geteuid", lambda: euid)
    assert orbbec.needs_sudo() is sudo
    assert ("sudo scan/.venv/bin/scan" in orbbec.hint()) is sudo
    assert "不要用 sudo uv run" in orbbec.SUDO_HINT


# ───────────────────────── scan camset ─────────────────────────


def test_camset_sets_preset_and_exposure_then_prints_the_state(sdk, capsys):
    assert main(["camset", "--preset", "High Accuracy", "--ae-max-ratio", "0.3"]) == 0
    out = capsys.readouterr().out
    assert sdk.device.calls == [("load_preset", "High Accuracy"), ("set_int_property", AE_PID, 150)]
    assert "已設定曝光上限" in out and "'set': 150" in out
    assert "'now': 150" in out and "'current': 'High Accuracy'" in out  # 最後兩行印的是設定後的狀態


def test_camset_without_options_only_shows_the_state(sdk, capsys):
    assert main(["camset"]) == 0
    out = capsys.readouterr().out
    assert sdk.device.calls == []
    assert "'now': 500" in out and "'current': 'Default'" in out


def test_camset_preset_failure_prints_the_message_and_returns_2(sdk, capsys):
    sdk.device.load_preset_error = RuntimeError("bad preset")
    assert main(["camset", "--preset", "Nope", "--ae-max-ratio", "0.3"]) == 2
    out = capsys.readouterr().out
    assert "載入 depth preset「Nope」失敗：bad preset；可用：['Default', 'High Accuracy']" in out
    assert sdk.device.calls == []  # 預設就失敗，後面的曝光不做


def test_camset_without_sdk_or_camera_returns_2(sdk, monkeypatch, capsys):
    sdk.pipeline_error = RuntimeError("no device")
    assert main(["camset"]) == 2
    assert "找不到相機：no device" in capsys.readouterr().out
    monkeypatch.setattr(orbbec, "ob", None)
    assert main(["camset"]) == 2
    assert "pyorbbecsdk2 沒裝" in capsys.readouterr().out


# ───────────────────────── scan doctor 的 SDK 路徑（同一個假 SDK） ─────────────────────────


def test_check_device_reports_profiles_and_presets(sdk, tmp_path):
    ctx = doctor.Ctx(out=tmp_path, fake=None)
    msg = doctor.check_device(ctx)
    assert "Orbbec Gemini 336L" in msg and "序號 CP1234567" in msg and "韌體 1.2.20" in msg and "USB3.2" in msg
    assert "建議更新" not in msg
    r = ctx.report
    assert r["device"] == {
        "name": "Orbbec Gemini 336L",
        "serial": "CP1234567",
        "firmware": "1.2.20",
        "connection": "USB3.2",
        "pid": "0x807",
    }
    assert r["profiles"] == {
        "color": ["1280x720 MJPG @30", "640x480 MJPG @30", "640x480 YUYV @30"],
        "depth": ["848x480 Y16 @30", "640x480 Y16 @30"],
    }
    assert r["hw_d2c_color_640x480"]["MJPG"] == ["640x480 Y16 @30"]
    assert r["hw_d2c_color_640x480"]["YUYV"] == ["640x480 Y16 @30"]
    assert r["hw_d2c_color_640x480"]["RGB"].startswith("沒有：")  # 這支相機沒有 RGB 640x480
    assert r["presets"] == {"available": ["Default", "High Accuracy"], "current": "Default"}
    assert r["color_ae_max"]["default"] == 500


def test_check_device_flags_usb2_old_firmware_and_missing_camera(sdk, tmp_path):
    sdk.device.usb = "USB2.1"
    ctx = doctor.Ctx(out=tmp_path, fake=None)
    with pytest.raises(doctor.CheckFailed, match="要 USB3"):
        doctor.check_device(ctx)
    assert ctx.report["device"]["connection"] == "USB2.1"  # FAIL 之前收集到的資訊還在

    sdk.device.usb, sdk.device.firmware = "USB3.2", "1.2.9"
    assert "韌體低於 1.2.20，建議更新" in doctor.check_device(doctor.Ctx(out=tmp_path, fake=None))

    sdk.pipeline_error = RuntimeError("no device")
    with pytest.raises(doctor.CheckFailed, match="找不到相機：no device"):
        doctor.check_device(doctor.Ctx(out=tmp_path, fake=None))


class _Clock:
    """每問一次時間就走 step 秒：讓有時間門檻的檢查不靠真的等待。"""

    def __init__(self, step):
        self.t, self.step = 0.0, step

    def monotonic(self):
        self.t += self.step
        return self.t


def test_every_real_check_runs_against_the_fake_sdk(sdk, tmp_path, monkeypatch):
    """週一 sudo scan doctor 的預演：REAL_CHECKS 六項串在一起，走 OrbbecCamera 與假 SDK。"""
    monkeypatch.setattr(doctor, "time", _Clock(0.01))
    monkeypatch.setattr(doctor, "shutil", SimpleNamespace(disk_usage=lambda p: SimpleNamespace(free=200e9)))
    monkeypatch.setattr(doctor, "_run", lambda cmd: "Now drawing from 'AC Power'\n -InternalBattery-0\t87%; charging\n")
    sdk.imu_per_wait = 4
    sdk.framesets.extend(sdk.frameset(k, 1_000_000 + k * 33_333) for k in range(300))
    ctx = doctor.Ctx(out=tmp_path, fake=None, seconds=1.0, write_test_mb=2)
    out: list[str] = []
    try:
        ok = doctor.run_checks(doctor.REAL_CHECKS, ctx, echo=out.append)
    finally:
        ctx.cam.close()

    assert ok, out
    assert [line.split("：")[0] for line in out] == [
        "[PASS] SDK 與權限",
        "[PASS] 找到相機",
        "[PASS] 串流",
        "[PASS] 校正參數",
        "[PASS] 磁碟與電量",
        "[PASS] 快照與裝置報告",
    ]
    assert "畸變 color BROWN_CONRADY／depth NONE" in out[3]  # addendum §2：週一靠這行判斷畸變模型
    assert "87%（接電源）" in out[4]
    report = json.loads((tmp_path / "device.json").read_text())
    assert report["sdk"] == "2.9.3"
    assert report["stream"]["frames"] > 50 and report["stream"]["gyro_hz"] > 50
    assert report["stream_settings"]["imu"] == "ok"
    assert report["calib"]["depth_to_color"]["translation"] == pytest.approx([-0.015, 0.0002, 0.0001])
    assert cv2.imread(str(tmp_path / "doctor.png")).shape == (720, 1280, 3)
    assert [p.stops for p in sdk.pipelines] == [0, 1, 1]  # check_device 那條沒開串流；串流那兩條都 stop 過一次


# ───────────────────────── 與 Recorder 接起來（scan record 週一會走的路） ─────────────────────────


def _wait(cond, timeout=10.0):
    deadline = time.monotonic() + timeout
    while not cond() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert cond(), "等太久"


def test_recorder_records_a_segment_through_the_orbbec_adapter(sdk, tmp_path):
    sdk.imu_per_wait = 3
    sdk.framesets.extend(sdk.frameset(k, 1_000_000 + k * 33_333) for k in range(5))
    rec = Recorder(orbbec.OrbbecCamera(ae_max_ratio=0.3), RecordConfig(tmp_path))
    rec.start(segment="walk")
    _wait(lambda: rec.health.recorded >= 5)
    summary = rec.stop()

    assert summary["frames"] == 5 and summary["drops"] == 0 and summary["error"] is None
    seg = SegmentReader(Path(summary["path"]))
    assert [f.idx for f in seg.frames] == [0, 1, 2, 3, 4]
    assert seg.frames[0].color_dev_us == 1_000_000 and seg.frames[0].color_global_us == 2_000_000
    assert seg.color(0).shape == (720, 1280, 3)
    assert seg.depth(0).shape == (480, 848) and int(seg.depth(0)[0, 0]) == 2000
    assert seg.imu("accel").shape[0] > 0 and seg.imu("gyro").shape[0] > 0
    assert seg.calib.accel_to_color is not None and seg.calib.gyro_to_color is not None
    assert seg.calib.color.distortion.model == "brown_conrady"
    assert seg.meta["device"]["serial"] == "CP1234567"
    assert seg.meta["settings"]["imu"] == "ok" and seg.meta["settings"]["color_ae_max"]["set"] == 150
    assert [p.stops for p in sdk.pipelines] == [1, 1]  # stop() 把相機關了


def test_recorder_reopens_the_orbbec_adapter_after_a_read_error(sdk, tmp_path):
    """Task 6 的錄影程式讀取失敗時會 cam.close() 再 cam.open() 同一個物件。"""
    sdk.framesets.extend(sdk.frameset(k, 1_000_000 + k * 33_333) for k in range(3))
    rec = Recorder(orbbec.OrbbecCamera(), RecordConfig(tmp_path))
    rec.start(segment="walk")
    _wait(lambda: rec.health.recorded >= 3)
    sdk.read_error = RuntimeError("USB 掉了")
    _wait(lambda: rec.errors)
    sdk.read_error = None  # 錄影程式每秒重試一次，這之前把問題「修好」
    sdk.framesets.extend(sdk.frameset(k, 1_000_000 + k * 33_333) for k in range(3, 6))
    _wait(lambda: rec.health.recorded >= 6)
    summary = rec.stop()

    events = (Path(summary["path"]) / "events.csv").read_text()
    assert "camera_error" in events and "camera_reopen" in events
    assert sdk.generation >= 2  # 真的重開了一條新的 pipeline
    assert summary["frames"] == 6
    # 錄影程式拿到的是重開後那一代的外參（每一段的 calib.json 在該段開始時就存了，之後的新段才會用到它）
    assert rec.calib.accel_to_color.translation == pytest.approx((0.001 * sdk.generation, 0.002, 0.003))
    assert rec.settings["imu"] == "ok"
