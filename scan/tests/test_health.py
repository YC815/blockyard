import cv2
import numpy as np
import pytest

from scan.frames import ImuSample
from scan.health import (
    Health,
    HealthConfig,
    RateCounter,
    SystemPoller,
    Warn,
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
    h.on_imu(1.0, [], [ImuSample(i, i, 0.0, 0.0, 2.0) for i in range(100)])  # 2 rad/s ≈ 115°/s
    h.blur = 10.0
    h.depth_ratio = 0.1
    h.backlog = 80
    h.disk_free_gb = 5.0
    h.thermal = "降頻 70%"
    h.on_drop(0.0)
    keys = {w.key for w in h.warnings(1.0)}
    assert keys == {"fast", "blur", "depth", "backlog", "disk", "thermal", "drop"}
    assert "drop" not in {w.key for w in h.warnings(10.0)}  # 5 秒內沒有新掉幀就不再警告


def test_fast_warning_expires():
    h = Health()
    h.on_imu(0.0, [], [ImuSample(i, i, 0.0, 0.0, 2.0) for i in range(100)])  # 2 rad/s ≈ 115°/s
    assert "fast" in {w.key for w in h.warnings(0.1)}
    assert "fast" not in {w.key for w in h.warnings(1.0)}  # 0.5 秒窗已過
    h.on_imu(2.0, [], [ImuSample(i, i, 0.0, 0.0, 0.1) for i in range(100)])  # 0.1 rad/s ≈ 6°/s
    assert "fast" not in {w.key for w in h.warnings(2.0)}


def test_status_lines_mentions_rates():
    h = Health()
    h.on_frame(0.0, 0)
    lines = h.status_lines(0.5)
    assert "影像 1 Hz" in lines[0]
    assert any("溫度 正常" in line for line in lines)
    h.thermal = "降頻：CPU 速度上限 70%"
    assert any("溫度 降頻：CPU 速度上限 70%" in line for line in h.status_lines(0.5))


def test_status_lines_values():
    h = Health()
    h.on_written(1.0, 20_000_000)  # 2 秒窗內 20 MB → 10 MB/s
    h.disk_free_gb = 60.0
    lines = h.status_lines(1.5)
    assert any("寫入 10.0 MB/s" in line for line in lines)
    assert any("磁碟 60 GB（約可錄 100 分鐘）" in line for line in lines)


def test_status_lines_unknown_values():
    lines = Health().status_lines(0.0)
    assert any("磁碟 ?（約可錄 ?）" in line for line in lines)


def test_on_preview_sets_blur_and_depth_ratio():
    rng = np.random.default_rng(2)
    bgr = rng.integers(0, 255, (360, 640, 3), dtype=np.uint8)
    depth = np.zeros((48, 64), np.uint16)
    depth[:24] = 1000  # 上半有效，下半為 0
    h = Health()
    h.on_preview(bgr, depth)
    assert h.blur is not None and h.blur > 0
    assert h.depth_ratio == pytest.approx(0.5)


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


BATT_TEXT = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t87%; discharging; 5:12 remaining present: true\n"
THERM_TEXT = "CPU_Scheduler_Limit \t= 100\nCPU_Available_CPUs \t= 8\nCPU_Speed_Limit \t= 70\n"


@pytest.fixture
def fake_pmset(monkeypatch):
    fixtures = {"batt": BATT_TEXT, "therm": THERM_TEXT}
    monkeypatch.setattr("scan.health._run", lambda cmd: fixtures[cmd[-1]])


def test_system_poller_poll_once(tmp_path, fake_pmset):
    h = Health()
    SystemPoller(h, tmp_path / "missing" / "dir").poll_once()  # 目錄不存在，會往上找到 tmp_path
    assert h.disk_free_gb > 0
    assert h.battery == "87%（用電池）"
    assert h.thermal == "降頻：CPU 速度上限 70%"


def test_system_poller_disk_failure_keeps_pmset(tmp_path, fake_pmset, monkeypatch):
    def broken_disk_usage(path):
        raise OSError("磁碟讀不到")

    monkeypatch.setattr("scan.health.shutil.disk_usage", broken_disk_usage)
    h = Health()
    SystemPoller(h, tmp_path / "missing" / "dir").poll_once()  # 不應拋例外
    assert h.disk_free_gb is None
    assert h.battery == "87%（用電池）"
    assert h.thermal == "降頻：CPU 速度上限 70%"


class _FakeStop:
    """依序回傳 wait() 的結果，取代 threading.Event，讓 _loop 不靠真的 thread 也能跑完。"""

    def __init__(self, answers):
        self._answers = iter(answers)

    def wait(self, timeout):
        return next(self._answers)


def test_system_poller_loop_survives_exception(tmp_path, caplog):
    p = SystemPoller(Health(), tmp_path)
    p._stop = _FakeStop([False, False, True])  # 跑兩輪，第一輪的 poll_once 會拋例外
    calls = []

    def poll_once():
        calls.append(None)
        if len(calls) == 1:
            raise RuntimeError("第一次失敗")

    p.poll_once = poll_once
    p._loop()  # 不應拋例外
    assert len(calls) == 2
    assert "系統狀態查詢失敗" in caplog.text


def test_gyro_window_stays_bounded_without_reads():
    h = Health()
    for k in range(2000):  # 10 秒、200 Hz，中間沒有呼叫 warnings／status_lines
        h.on_imu(k * 0.005, [], [ImuSample(k, k, 0.0, 0.0, 0.1)])
    assert len(h._gyro_window) <= 101


# ---- 收不到影像：超過 2 秒沒有新的一幀就警告；預覽停在最後一幀，舊的清晰度與深度不能還顯示成正常 ----


def _stale_image_health() -> Health:
    """開了相機、收過一幀，那一幀又糊、深度又全無效。"""
    rng = np.random.default_rng(3)
    h = Health()
    h.on_open(0.0)
    h.on_frame(1.0, 0)
    h.on_preview(cv2.GaussianBlur(rng.integers(0, 255, (360, 640, 3), dtype=np.uint8), (31, 31), 10), np.zeros((48, 64), np.uint16))
    return h


def test_no_frame_warning_after_two_seconds():
    h = Health()
    h.on_open(0.0)
    assert h.warnings(2.0) == []  # 剛好 2 秒不算「超過」
    assert h.warnings(3.4) == [Warn("noframe", "3 秒沒收到影像")]  # 捨去到秒
    h.on_frame(3.5, 0)
    assert h.warnings(4.0) == []
    assert h.warnings(5.6) == [Warn("noframe", "2 秒沒收到影像")]  # 從最後一幀算起，不是從開相機算起


def test_no_frame_warning_is_first_and_carries_note():
    h = Health()
    h.on_open(0.0)
    h.on_imu(2.9, [], [ImuSample(i, i, 0.0, 0.0, 2.0) for i in range(100)])  # 同時轉太快
    warns = h.warnings(3.0, no_frame_note="color 格式是 RGB，不是 MJPG")
    assert [w.key for w in warns] == ["noframe", "fast"]  # 沒影像最要緊，排在其他警告前面
    assert warns[0].text == "3 秒沒收到影像：color 格式是 RGB，不是 MJPG"
    fresh = Health()
    fresh.on_open(0.0)
    assert fresh.warnings(1.0, no_frame_note="x") == []  # 還沒超過 2 秒：備註不會單獨冒出來


def test_no_frame_warning_needs_a_baseline():
    h = Health()
    assert h.warnings(100.0) == []  # 沒開相機、也沒收過影像：沒有「該有影像」的基準，不亂叫
    h.on_frame(1.0, 0)  # 只收過影像、沒有 on_open 也算有基準
    assert [w.key for w in h.warnings(5.0)] == ["noframe"]


def test_no_frame_clears_stale_blur_and_depth():
    h = _stale_image_health()
    assert {"blur", "depth"} <= {w.key for w in h.warnings(1.5)}
    assert "清晰度 ?" not in h.status_lines(1.5)[2]
    keys = {w.key for w in h.warnings(4.0)}  # 斷流 3 秒
    assert "noframe" in keys and not keys & {"blur", "depth"}
    assert h.blur is None and h.depth_ratio is None
    assert "清晰度 ?　有效深度 ?" in h.status_lines(4.0)[2]


def test_status_lines_clear_stale_blur_and_depth_on_their_own():
    h = _stale_image_health()  # 狀態列不靠先呼叫過 warnings()
    assert "清晰度 ?　有效深度 ?" in h.status_lines(4.0)[2]


def test_blur_and_depth_come_back_with_the_next_frame():
    h = _stale_image_health()
    h.warnings(4.0)
    h.on_frame(4.1, 1)
    h.on_preview(np.zeros((360, 640, 3), np.uint8), np.full((48, 64), 1000, np.uint16))
    keys = {w.key for w in h.warnings(4.2)}
    assert "noframe" not in keys and "blur" in keys  # 全黑的圖 = 糊；深度 100% 有效所以沒有 depth 警告
    assert h.depth_ratio == pytest.approx(1.0)
