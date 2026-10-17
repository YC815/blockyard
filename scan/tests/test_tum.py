import pytest

from scan.tum import FR3, TumSequence, associate, read_list


def test_read_list_skips_comments(tmp_path):
    p = tmp_path / "rgb.txt"
    p.write_text("# comment\n1.0 rgb/1.png\n\n2.5 rgb/2.png\n")
    assert read_list(p) == [(1.0, "rgb/1.png"), (2.5, "rgb/2.png")]


def test_associate_pairs_nearest_and_each_once():
    a = [(1.00, "a1"), (1.10, "a2"), (1.50, "a3")]
    b = [(1.005, "b1"), (1.20, "b2"), (1.104, "b3")]
    assert associate(a, b) == [(1.00, "a1", 1.005, "b1"), (1.10, "a2", 1.104, "b3")]


def test_sequence_scales_intrinsics_to_image_size(tiny_tum):
    seq = TumSequence(tiny_tum)
    assert len(seq.frames) == 3
    assert seq.intrinsics == FR3.scaled(64, 48)
    assert len(seq.accel) == 10
    assert seq.frames[0].rgb.exists() and seq.frames[0].depth.exists()


def test_sequence_without_pairs_raises(tmp_path):
    (tmp_path / "rgb.txt").write_text("1.0 rgb/1.png\n")
    (tmp_path / "depth.txt").write_text("5.0 depth/5.png\n")
    with pytest.raises(ValueError):
        TumSequence(tmp_path)
