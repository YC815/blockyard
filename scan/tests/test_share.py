import zipfile
from types import SimpleNamespace

from scan import share


def test_run_packs_segments_and_scenes(tmp_path, monkeypatch):
    proj = tmp_path / "學校"
    for d in ("段/a/模型", "段/b", "場景/s/模型"):
        (proj / d).mkdir(parents=True)
    (proj / "段/a/模型/scene.glb").write_bytes(b"glb")
    (proj / "場景/s/模型/scene.glb").write_bytes(b"glb")
    calls = []

    def fake_segment(seg_dir, out, progress=print, frames_only=False):
        calls.append(seg_dir.name)
        (out / "images").mkdir(parents=True)
        (out / "images" / "1.jpg").write_bytes(b"jpg")
        (out / "frames.json").write_text("{}")
        return 1

    def fake_scene(scene_dir, seg_root, out):
        calls.append(scene_dir.name)
        out.mkdir(parents=True)
        (out / "segments.json").write_text("{}")

    monkeypatch.setattr(share, "share_segment", fake_segment)
    monkeypatch.setattr(share, "share_scene", fake_scene)
    out = tmp_path / "包.zip"
    assert share.run(SimpleNamespace(project=proj, segments=None, scenes=None, out=out)) == 0
    assert calls == ["a", "s"]  # 沒有正式模型的段 b 不打包
    with zipfile.ZipFile(out) as z:
        info = {i.filename: i.compress_type for i in z.infolist()}
    assert info == {
        "包/README.txt": zipfile.ZIP_DEFLATED,
        "包/段/a/frames.json": zipfile.ZIP_DEFLATED,
        "包/段/a/images/1.jpg": zipfile.ZIP_STORED,  # 已壓縮的不再壓
        "包/場景/s/segments.json": zipfile.ZIP_DEFLATED,
    }
    assert sorted(p.name for p in tmp_path.iterdir()) == ["包.zip", "學校"]  # 暫存資料夾清掉了


def test_frames_only_takes_every_recorded_segment_and_no_scenes(tmp_path, monkeypatch):
    proj = tmp_path / "學校"
    (proj / "段/a/raw").mkdir(parents=True)
    (proj / "段/a/raw/frames.csv").write_text("")
    (proj / "段/b").mkdir(parents=True)  # 沒有錄影
    (proj / "場景/s/模型").mkdir(parents=True)
    (proj / "場景/s/模型/scene.glb").write_bytes(b"glb")
    seen = []
    monkeypatch.setattr(share, "share_segment", lambda seg_dir, out, progress=print, frames_only=False: (seen.append((seg_dir.name, frames_only)), out.mkdir(parents=True), 0)[2])
    monkeypatch.setattr(share, "share_scene", lambda *a: seen.append("scene"))
    share.run(SimpleNamespace(project=proj, segments=None, scenes=None, out=tmp_path / "f.zip", frames_only=True))
    assert seen == [("a", True)]
    with zipfile.ZipFile(tmp_path / "f.zip") as z:
        assert "沒有模型與相機位姿" in z.read("f/README.txt").decode()
