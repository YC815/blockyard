import json
import os
import time

import cv2
import numpy as np

from scan.cli import main
from scan.preview import FileWindow, write_done


def _img():
    return np.full((60, 80, 3), 120, np.uint8)


def test_show_writes_jpeg_and_throttles(tmp_path):
    w = FileWindow(tmp_path, image_interval=10)
    w.show(_img())
    jpg = tmp_path / "preview.jpg"
    assert jpg.read_bytes()[:2] == b"\xff\xd8"
    assert cv2.imread(str(jpg)).shape == (60, 80, 3)
    assert not (tmp_path / "preview.jpg.tmp").exists()
    jpg.unlink()
    w.show(_img())  # 10 秒內不重寫
    assert not jpg.exists()


def test_poll_key_reads_and_deletes_control(tmp_path):
    w = FileWindow(tmp_path)
    assert w.poll_key() is None
    for cmd in ("toggle", "quit"):
        (tmp_path / "control").write_text(cmd + "\n")
        assert w.poll_key() == cmd
        assert not (tmp_path / "control").exists()
    (tmp_path / "control").write_text("garbage")
    assert w.poll_key() is None
    assert not (tmp_path / "control").exists()


def test_stale_control_is_dropped_on_open(tmp_path):
    (tmp_path / "control").write_text("quit")
    assert FileWindow(tmp_path).poll_key() is None


def test_status_json(tmp_path):
    w = FileWindow(tmp_path, lambda: {"recording": "a-01", "frames": 7, "warns": ["暗"]}, status_interval=10)
    w.show(_img())
    st = json.loads((tmp_path / "status.json").read_text())
    assert st["pid"] == os.getpid() and st["recording"] == "a-01" and st["frames"] == 7
    assert st["warns"] == ["暗"] and st["drops"] == 0 and st["error"] is None
    assert abs(st["updated"] - time.time()) < 5
    assert (tmp_path / "status.json").stat().st_mode & 0o777 == 0o644
    write_done(tmp_path, "完成", 0)
    assert json.loads((tmp_path / "status.json").read_text())["done"] is True


def test_record_with_ui_dir(tiny_tum, tmp_path):
    ui, proj = tmp_path / "ui", tmp_path / "proj"
    proj.mkdir()
    (proj / "project.json").write_text("{}")
    rc = main(["record", "--fake", str(tiny_tum), "--speed", "0.1", "--project", str(proj), "--name", "x",
               "--auto-start", "--seconds", "3", "--ui-dir", str(ui)])
    assert rc == 0
    assert cv2.imread(str(ui / "preview.jpg")) is not None
    st = json.loads((ui / "status.json").read_text())
    assert st["done"] is True and st["exit_code"] == 0 and "完成" in st["summary"]
    assert len(list((proj / "段").glob("*_x-01"))) == 1


def test_record_ui_dir_early_failure_writes_done(tiny_tum, tmp_path):
    ui = tmp_path / "ui"
    rc = main(["record", "--fake", str(tiny_tum), "--project", str(tmp_path / "nope"), "--ui-dir", str(ui)])
    assert rc == 2
    st = json.loads((ui / "status.json").read_text())
    assert st["done"] and st["exit_code"] == 2 and "不是專案資料夾" in st["summary"]
