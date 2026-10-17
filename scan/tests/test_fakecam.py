import cv2
import numpy as np

from scan.fakecam import FakeCamera


def _play_all(cam):
    out = []
    while not cam.finished:
        b = cam.read(100)
        if b is not None:
            out.append(b)
    return out


def test_fake_camera_plays_sequence(tiny_tum):
    cam = FakeCamera(tiny_tum, speed=100.0)
    calib, info, settings = cam.open()
    assert calib.color.intrinsics.width == 64
    assert info.name == "FakeCamera(TUM)"
    assert settings["source"] == "tum"
    bundles = _play_all(cam)
    assert [b.index for b in bundles] == [0, 1, 2]
    assert bundles[0].depth_mm.dtype == np.uint16
    assert int(bundles[0].depth_mm[0, 0]) == 2000
    img = cv2.imdecode(np.frombuffer(bundles[1].color_jpeg, np.uint8), cv2.IMREAD_COLOR)
    assert img.shape == (48, 64, 3)
    assert bundles[2].color.dev_us == 100_066_000
    assert bundles[2].color.global_us == bundles[2].color.dev_us
    accel, gyro = cam.drain_imu()
    assert len(accel) == 7  # 只吐出播放進度（100.066 s）以前的樣本
    assert gyro == []
    assert cam.read(10) is None


def test_fake_camera_respects_timing(tiny_tum):
    cam = FakeCamera(tiny_tum, speed=1.0)
    cam.open()
    assert cam.read(500) is not None  # 第 0 幀立刻到
    assert cam.read(1) is None  # 第 1 幀 33 ms 後才到，1 ms 內等不到
