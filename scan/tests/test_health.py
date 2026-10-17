import cv2
import numpy as np
import pytest

from scan.frames import ImuSample
from scan.health import (
    Health,
    HealthConfig,
    RateCounter,
    SystemPoller,
    blur_score,
    depth_valid_ratio,
    gyro_dps,
    parse_pmset_batt,
    parse_pmset_therm,
)


def test_rate_counter_window():
    r = RateCounter(1.0)
    for k in range(30):
        r.add(10.0 + k / 30)
    assert r.rate(10.99) == pytest.approx(30, abs=1)
    assert r.rate(12.5) == 0


def test_rate_counter_weights():
    r = RateCounter(2.0)
    r.add(1.0, 4e6)
    r.add(2.0, 2e6)
    assert r.rate(2.5) == pytest.approx(3e6)


def test_blur_score_sharp_vs_blurred():
    rng = np.random.default_rng(1)
    sharp = rng.integers(0, 255, (360, 640, 3), dtype=np.uint8)
    blurred = cv2.GaussianBlur(sharp, (31, 31), 10)
    assert blur_score(sharp) > 10 * blur_score(blurred)


def test_depth_valid_ratio():
    d = np.zeros((10, 10), np.uint16)
    d[:5] = 1000
    d[5, :5] = 9000  # 太遠不算
    assert depth_valid_ratio(d) == pytest.approx(0.5)


def test_gyro_dps():
    samples = [ImuSample(i, i, 0.0, 1.0, 0.0) for i in range(10)]
    assert gyro_dps(samples) == pytest.approx(57.2958, rel=1e-3)
    assert gyro_dps([]) == 0.0


def test_frame_gap_counting():
    h = Health()
    for t, idx in [(0.0, 10), (0.03, 11), (0.06, 14)]:
        h.on_frame(t, idx)
    assert h.sdk_gaps == 2


def test_warnings():
    h = Health(HealthConfig(), capacity=100)
    assert h.warnings(0.0) == []
    h.on_imu(0.0, [], [ImuSample(i, i, 0.0, 0.0, 2.0) for i in range(100)])  # 2 rad/s ≈ 115°/s
    h.blur = 10.0
    h.depth_ratio = 0.1
    h.backlog = 80
    h.disk_free_gb = 5.0
    h.thermal = "降頻 70%"
    h.on_drop(0.0)
    keys = {w.key for w in h.warnings(1.0)}
    assert keys == {"fast", "blur", "depth", "backlog", "disk", "thermal", "drop"}
    assert "drop" not in {w.key for w in h.warnings(10.0)}  # 5 秒內沒有新掉幀就不再警告


def test_status_lines_mentions_rates():
    h = Health()
    h.on_frame(0.0, 0)
    lines = h.status_lines(0.5)
    assert any("color" in line for line in lines)


def test_parse_pmset_batt():
    text = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t87%; discharging; 5:12 remaining present: true\n"
    assert parse_pmset_batt(text) == "87%（用電池）"
    ac = "Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t100%; charged; 0:00 remaining present: true\n"
    assert parse_pmset_batt(ac) == "100%（接電源）"
    assert parse_pmset_batt("") is None


def test_parse_pmset_therm():
    normal = "Note: No thermal warning level has been recorded\nNote: No performance warning level has been recorded\n"
    assert parse_pmset_therm(normal) is None
    hot = "CPU_Scheduler_Limit \t= 100\nCPU_Available_CPUs \t= 8\nCPU_Speed_Limit \t= 70\n"
    assert parse_pmset_therm(hot) == "降頻：CPU 速度上限 70%"
    warn = "Thermal warning level set to 2.\n"
    assert parse_pmset_therm(warn) == "溫度警告（level 2）"


def test_system_poller_poll_once(tmp_path, monkeypatch):
    batt = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t87%; discharging; 5:12 remaining present: true\n"
    therm = "CPU_Scheduler_Limit \t= 100\nCPU_Available_CPUs \t= 8\nCPU_Speed_Limit \t= 70\n"
    fixtures = {"batt": batt, "therm": therm}
    monkeypatch.setattr("scan.health._run", lambda cmd: fixtures[cmd[-1]])
    h = Health()
    SystemPoller(h, tmp_path / "missing" / "dir").poll_once()  # 目錄不存在，會往上找到 tmp_path
    assert h.disk_free_gb > 0
    assert h.battery == "87%（用電池）"
    assert h.thermal == "降頻：CPU 速度上限 70%"
