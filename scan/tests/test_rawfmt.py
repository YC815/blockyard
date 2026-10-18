import json
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import pytest

from scan.frames import ImuSample
from scan.rawfmt import FrameRow, SegmentReader, SegmentWriter, segment_dirname


def test_segment_dirname_sanitizes():
    assert segment_dirname("2F 東側/走廊", datetime(2026, 10, 19, 9, 5, 7)) == "20261019-090507_2F-東側-走廊"
    assert segment_dirname("  ", datetime(2026, 10, 19, 9, 5, 7)) == "20261019-090507_seg"


def test_writer_reader_roundtrip(tmp_path, small_calib):
    w = SegmentWriter(tmp_path, "test", small_calib, {"device": "fake"}, now=datetime(2026, 10, 19, 9, 0, 0))
    rng = np.random.default_rng(0)
    depths = []
    for i in range(3):
        ok, jpg = cv2.imencode(".jpg", rng.integers(0, 255, (48, 64, 3), dtype=np.uint8))
        assert ok
        depth = rng.integers(0, 6000, (48, 64), dtype=np.uint16)
        depths.append(depth)
        n = w.write_frame(FrameRow(i, 1000 * i, 1000 * i + 5, 2000 * i, 2000 * i + 5, 3000 * i), jpg.tobytes(), depth)
        assert n > 0
    w.write_imu("accel", [ImuSample(10, 20, 0.1, 9.8, 0.2), ImuSample(5, 15, 0.0, 9.7, 0.1)])
    w.event(123, "begin", "test")
    w.close({"frames": 3})

    r = SegmentReader(w.path)
    assert w.path.name == "20261019-090000_test"
    assert [f.idx for f in r.frames] == [0, 1, 2]
    assert r.frames[1] == FrameRow(1, 1000, 1005, 2000, 2005, 3000)
    np.testing.assert_array_equal(r.depth(2), depths[2])
    assert r.color(0).shape == (48, 64, 3)
    accel = r.imu("accel")
    assert accel.shape == (2, 5)
    assert accel[0, 0] == 5  # 依 t_dev_us 排序
    assert r.imu("gyro").shape == (0, 5)
    assert r.meta["summary"] == {"frames": 3}
    assert r.meta["device"] == "fake"
    assert r.meta["name"] == "test"
    assert r.calib == small_calib


def test_frame_row_visible_before_close(tmp_path, small_calib):
    w = SegmentWriter(tmp_path, "live", small_calib, {})
    ok, jpg = cv2.imencode(".jpg", np.zeros((48, 64, 3), np.uint8))
    w.write_frame(FrameRow(0, 1, 2, 3, 4, 5), jpg.tobytes(), np.zeros((48, 64), np.uint16))
    lines = (w.path / "frames.csv").read_text().splitlines()
    assert lines == [
        "idx,color_dev_us,depth_dev_us,color_global_us,depth_global_us,color_sys_us",
        "0,1,2,3,4,5",
    ]


def test_write_frame_rejects_wrong_depth_type(tmp_path, small_calib):
    w = SegmentWriter(tmp_path, "badtype", small_calib, {})
    ok, jpg = cv2.imencode(".jpg", np.zeros((48, 64, 3), np.uint8))
    assert ok
    bad_depths = (
        np.zeros((48, 64), np.int64),
        np.zeros((48, 64), np.float32),
        np.zeros((48, 64, 1), np.uint16),
    )
    for bad in bad_depths:
        with pytest.raises(ValueError, match="2 維 uint16"):
            w.write_frame(FrameRow(0, 1, 2, 3, 4, 5), jpg.tobytes(), bad)
        assert not (w.path / "color" / "000000.jpg").exists()
        assert not (w.path / "depth" / "000000.png").exists()
        assert (w.path / "frames.csv").read_text().splitlines() == [
            "idx,color_dev_us,depth_dev_us,color_global_us,depth_global_us,color_sys_us",
        ]
    w.close({})


def _closed_segment(root: Path, calib) -> Path:
    w = SegmentWriter(root, "torn", calib, {"device": "fake"}, now=datetime(2026, 10, 19, 9, 0, 0))
    for i in range(3):
        ok, jpg = cv2.imencode(".jpg", np.zeros((48, 64, 3), np.uint8))
        assert ok
        w.write_frame(FrameRow(i, 1000 * i, 1000 * i, 2000 * i, 2000 * i, 3000 * i), jpg.tobytes(), np.zeros((48, 64), np.uint16))
    w.close({"frames": 3})
    return w.path


def test_reader_skips_torn_rows(tmp_path, small_calib):
    path = _closed_segment(tmp_path, small_calib)
    with (path / "frames.csv").open("a") as fh:
        fh.write("7,123")  # 斷電：最後一行只寫了一半，沒有換行
    with (path / "accel.csv").open("a") as fh:
        fh.write("1000,2000,0.1,9.8,0.2\n")  # 完整的一筆
        fh.write("1.0,2")  # 另一筆寫了一半
    r = SegmentReader(path)
    assert [f.idx for f in r.frames] == [0, 1, 2]
    assert r.skipped == 1
    assert r.imu("accel").shape == (1, 5)


def test_reader_survives_empty_meta(tmp_path, small_calib):
    path = _closed_segment(tmp_path, small_calib)
    (path / "meta.json").write_text("")  # 磁碟滿時可能被截成空檔
    r = SegmentReader(path)
    assert [f.idx for f in r.frames] == [0, 1, 2]
    assert r.meta == {}


def test_meta_write_failure_keeps_old_meta(tmp_path, small_calib, monkeypatch):
    w = SegmentWriter(tmp_path, "full", small_calib, {"device": "fake"})
    before = (w.path / "meta.json").read_text()
    real_write_text = Path.write_text

    def disk_full(self, *args, **kwargs):
        if self.name == "meta.json.tmp":
            raise OSError(28, "No space left on device")
        return real_write_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", disk_full)
    with pytest.raises(OSError):
        w.close({"frames": 0})
    assert all(a._f.closed for a in (w.frames, w.accel, w.gyro, w.events))  # 收尾失敗也要把 CSV 關掉
    after = (w.path / "meta.json").read_text()
    assert after == before
    assert json.loads(after)["device"] == "fake"


def test_reader_missing_meta_is_empty(tmp_path, small_calib):
    path = _closed_segment(tmp_path, small_calib)
    (path / "meta.json").unlink()
    r = SegmentReader(path)
    assert [f.idx for f in r.frames] == [0, 1, 2]
    assert r.meta == {}


def test_reader_missing_segment_folder_says_not_a_segment(tmp_path):
    with pytest.raises(FileNotFoundError, match="不是錄影段：缺 calib.json"):
        SegmentReader(tmp_path / "nope")


def test_reader_missing_frames_csv_names_the_file(tmp_path, small_calib):
    path = _closed_segment(tmp_path, small_calib)
    (path / "frames.csv").unlink()
    with pytest.raises(FileNotFoundError, match="不是錄影段：缺 frames.csv"):
        SegmentReader(path)


def test_reader_calib_missing_field_names_file_and_field(tmp_path, small_calib):
    path = _closed_segment(tmp_path, small_calib)
    p = path / "calib.json"
    d = json.loads(p.read_text())
    del d["depth_to_color"]
    p.write_text(json.dumps(d))
    with pytest.raises(ValueError, match="calib.json 格式錯誤：缺欄位 depth_to_color"):
        SegmentReader(path)
