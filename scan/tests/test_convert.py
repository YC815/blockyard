from datetime import datetime

import cv2
import numpy as np
import pytest

from scan.calib import Intrinsics
from scan.cli import main
from scan.convert import calibration_yaml, convert, stamp_name
from scan.rawfmt import FrameRow, SegmentWriter


@pytest.fixture
def raw_segment(tmp_path, small_calib):
    w = SegmentWriter(tmp_path / "raw", "conv", small_calib, {}, now=datetime(2026, 10, 19, 9, 0, 0))
    for i in range(3):
        ok, jpg = cv2.imencode(".jpg", np.full((48, 64, 3), 100 + i, np.uint8))
        depth = np.full((48, 64), 2000, np.uint16)
        w.write_frame(FrameRow(i, 5_000_000 + i * 33_000, 5_000_000 + i * 33_000, 1_700_000_000_000_000 + i * 33_333, 0, 0), jpg.tobytes(), depth)
    w.write_imu("accel", [])
    w.close({"frames": 3})
    return w.path


def test_stamp_name_prefers_global():
    assert stamp_name(FrameRow(0, 5_000_001, 0, 1_700_000_000_123_456, 0, 0)) == "1700000000.123456"
    assert stamp_name(FrameRow(0, 5_000_001, 0, 0, 0, 0)) == "5.000001"


def test_calibration_yaml_contents():
    y = calibration_yaml(Intrinsics(640, 360, 345.0, 346.0, 319.5, 179.5))
    assert y.startswith("%YAML:1.0\n---\n")
    assert "image_width: 640\n" in y and "image_height: 360\n" in y
    assert "data: [ 345, 0, 319.5, 0, 346, 179.5, 0, 0, 1 ]" in y
    assert "distortion_model: plumb_bob" in y
    assert "local_transform:" in y


def test_convert_outputs_pairs(raw_segment, tmp_path):
    out = tmp_path / "rtabmap_in"
    n = convert(raw_segment, out, size=(32, 24), progress=lambda *_: None)
    assert n == 3
    rgb = sorted(p.name for p in (out / "rgb_sync").iterdir())
    depth = sorted(p.name for p in (out / "depth_sync").iterdir())
    assert rgb == ["1700000000.000000.jpg", "1700000000.033333.jpg", "1700000000.066666.jpg"]
    assert [d.replace(".png", ".jpg") for d in depth] == rgb
    d = cv2.imread(str(out / "depth_sync" / depth[0]), cv2.IMREAD_UNCHANGED)
    assert d.dtype == np.uint16 and d.shape == (24, 32)
    assert np.count_nonzero(d) / d.size > 0.9
    assert abs(int(np.median(d[d > 0])) - 2000) <= 1
    assert cv2.imread(str(out / "rgb_sync" / rgb[0])).shape == (24, 32, 3)
    assert "image_width: 32" in (out / "calibration.yaml").read_text()
    assert (out / "raw_accel.csv").exists() and (out / "raw_calib.json").exists()


def test_convert_refuses_non_empty_output(raw_segment, tmp_path):
    out = tmp_path / "busy"
    out.mkdir()
    (out / "x").write_text("x")
    with pytest.raises(FileExistsError):
        convert(raw_segment, out, size=(32, 24))


def test_cli_convert(raw_segment, tmp_path):
    out = tmp_path / "cli_out"
    assert main(["convert", str(raw_segment), "--out", str(out), "--size", "32x24", "--every", "2"]) == 0
    assert len(list((out / "rgb_sync").iterdir())) == 2


def test_convert_reports_skipped_frame_rows(raw_segment, tmp_path):
    with (raw_segment / "frames.csv").open("a") as fh:
        fh.write("7,123")  # 斷電留下的半行，沒有換行
    msgs = []
    assert convert(raw_segment, tmp_path / "out", size=(32, 24), progress=msgs.append) == 3
    assert "frames.csv 有 1 行壞掉，已略過" in msgs


def _frame_names(out):
    rgb = sorted(p.name for p in (out / "rgb_sync").iterdir())
    depth = sorted(p.name.replace(".png", ".jpg") for p in (out / "depth_sync").iterdir())
    return rgb, depth


def test_convert_skips_frame_with_empty_color(raw_segment, tmp_path):
    (raw_segment / "color" / "000001.jpg").write_bytes(b"")  # 斷電：frames.csv 那一列寫進去了，影像是空的
    msgs = []
    out = tmp_path / "out"
    assert convert(raw_segment, out, size=(32, 24), progress=msgs.append) == 2
    rgb, depth = _frame_names(out)
    assert rgb == depth == ["1700000000.000000.jpg", "1700000000.066666.jpg"]
    assert any("略過 1 幀" in m for m in msgs)


def test_convert_skips_frame_with_empty_depth(raw_segment, tmp_path):
    (raw_segment / "depth" / "000001.png").write_bytes(b"")
    msgs = []
    out = tmp_path / "out"
    assert convert(raw_segment, out, size=(32, 24), progress=msgs.append) == 2
    rgb, depth = _frame_names(out)
    assert rgb == depth == ["1700000000.000000.jpg", "1700000000.066666.jpg"]  # 壞的那幀兩邊都不留，成對
    assert any("略過 1 幀" in m for m in msgs)


def test_convert_all_unreadable_raises_and_leaves_nothing(raw_segment, tmp_path):
    for i in range(3):
        (raw_segment / "color" / f"{i:06d}.jpg").write_bytes(b"")
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="的影像都讀不到"):
        convert(raw_segment, out, size=(32, 24), progress=lambda *_: None)
    assert not out.exists()
    assert not (tmp_path / "out.partial").exists()


def test_failed_convert_leaves_no_partial_output(raw_segment, tmp_path, monkeypatch):
    real_imwrite = cv2.imwrite
    calls = []

    def disk_full_on_third(path, img, *args):
        calls.append(path)
        if len(calls) == 3:
            raise OSError(28, "No space left on device")
        return real_imwrite(path, img, *args)

    monkeypatch.setattr("scan.convert.cv2.imwrite", disk_full_on_third)
    out = tmp_path / "out"
    with pytest.raises(OSError):
        convert(raw_segment, out, size=(32, 24), progress=lambda *_: None)
    assert not out.exists()
    assert not list(tmp_path.glob("*.partial"))


def test_convert_replaces_stale_partial(raw_segment, tmp_path):
    stale = tmp_path / "out.partial"  # 上一次轉到一半當機留下的
    (stale / "rgb_sync").mkdir(parents=True)
    (stale / "rgb_sync" / "junk.jpg").write_text("x")
    out = tmp_path / "out"
    assert convert(raw_segment, out, size=(32, 24), progress=lambda *_: None) == 3
    assert not stale.exists()
    assert len(list((out / "rgb_sync").iterdir())) == 3


def test_convert_into_empty_existing_dir(raw_segment, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    assert convert(raw_segment, out, size=(32, 24), progress=lambda *_: None) == 3
    assert (out / "calibration.yaml").exists()
    assert not (tmp_path / "out.partial").exists()
