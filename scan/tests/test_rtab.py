import configparser
import re
from types import SimpleNamespace

import pytest

from scan import rtab
from scan.cli import main

ENV_KEYS = ("DYLD_LIBRARY_PATH", "DYLD_FRAMEWORK_PATH", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """開發者 shell 裡剛好設了 DYLD_*／QT_* 時，測試結果不能跟著變。"""
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def _bundle_tool(root):
    tool = root / "X.app" / "Contents" / "bin" / "rtabmap-export"
    tool.parent.mkdir(parents=True)
    tool.write_text("")
    return tool


def test_find_tool_search_order(tmp_path, monkeypatch):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    (b / "rtabmap-export").write_text("")
    assert rtab.find_tool("rtabmap-export", dirs=(a, b)) == b / "rtabmap-export"
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    with pytest.raises(rtab.ToolMissing):
        rtab.find_tool("rtabmap-nothing", dirs=(a,))


def test_params_file_has_required_settings():
    p = rtab.load_params()
    assert p["core"]["Rtabmap/CreateIntermediateNodes"] == "true"
    assert p["core"]["Mem/IntermediateNodeDataKept"] == "true"
    cam = p["live_camera"]
    assert cam["rgbd\\driver"] == "12"
    assert int(cam["IMU\\strategy"]) >= 1
    assert cam["OrbbecSDK\\enable_imu"] == "true"
    assert cam["localTransform"] == "0 0 0 0 0 0"  # RTAB-Map 的 Camera 基底類別已自己乘上光學旋轉，這裡再放會轉兩次


def test_core_args():
    args = rtab.core_args({"core": {"A/B": "1", "C/D": "true"}}, extra={"E/F": "x"})
    assert args == ["--A/B", "1", "--C/D", "true", "--E/F", "x"]


def test_write_ini_merges_and_preserves(tmp_path):
    ini = tmp_path / ".rtabmap" / "rtabmap.ini"
    ini.parent.mkdir()
    ini.write_text("[General]\nfoo=bar\n\n[Camera]\nimgRate=15\nkeep\\me=1\n")
    rtab.write_ini(ini, {"Camera": {"imgRate": "0", "rgbd\\driver": "12"}, "Core": {"Rtabmap\\X": "1"}})
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    cp.read(ini)
    assert cp["General"]["foo"] == "bar"
    assert cp["Camera"]["imgRate"] == "0"
    assert cp["Camera"]["keep\\me"] == "1"
    assert cp["Camera"]["rgbd\\driver"] == "12"
    assert cp["Core"]["Rtabmap\\X"] == "1"
    assert "imgRate=0" in ini.read_text()  # QSettings 格式：等號兩邊不留空白


def test_images_camera(tmp_path):
    cam = rtab.images_camera(tmp_path)
    d = tmp_path.resolve()
    assert cam["type"] == "0"  # RGB-D
    assert cam["rgbd\\driver"] == str(rtab.KSRC_RGBD_IMAGES)
    assert cam["RGBDImages\\path_rgb"] == str(d / "rgb_sync")
    assert cam["RGBDImages\\path_depth"] == str(d / "depth_sync")
    assert cam["RGBDImages\\scale"] == "1"  # scan convert 輸出的 depth 是 16-bit 毫米 PNG，不是 TUM 的 5000 = 1 公尺
    assert cam["Images\\filenames_as_stamps"] == "true"
    assert cam["calibrationName"] == str(d / "calibration.yaml")


def test_tool_env_for_app_bundle(tmp_path, monkeypatch):
    monkeypatch.setenv("SCAN_TEST_MARK", "kept")
    tool = _bundle_tool(tmp_path)
    contents = tmp_path.resolve() / "X.app" / "Contents"
    env = rtab.tool_env(tool)
    assert env["DYLD_LIBRARY_PATH"] == str(contents / "Frameworks")
    assert env["DYLD_FRAMEWORK_PATH"] == str(contents / "Frameworks")
    assert env["QT_PLUGIN_PATH"] == str(contents / "PlugIns")
    assert env["QT_QPA_PLATFORM"] == "offscreen"
    assert env["SCAN_TEST_MARK"] == "kept"  # 其餘環境變數（PATH、HOME…）要原樣帶過去


def test_tool_env_follows_symlink_into_bundle(tmp_path):
    tool = _bundle_tool(tmp_path)
    link = tmp_path / "links" / "rtabmap-export"
    link.parent.mkdir()
    link.symlink_to(tool)
    env = rtab.tool_env(link)
    assert env["DYLD_LIBRARY_PATH"] == str(tmp_path.resolve() / "X.app" / "Contents" / "Frameworks")


def test_tool_env_outside_bundle_leaves_library_paths_alone(tmp_path):
    tool = tmp_path / "bin" / "rtabmap-export"
    tool.parent.mkdir()
    tool.write_text("")
    env = rtab.tool_env(tool)
    for key in ("DYLD_LIBRARY_PATH", "DYLD_FRAMEWORK_PATH", "QT_PLUGIN_PATH"):
        assert key not in env
    assert env["QT_QPA_PLATFORM"] == "offscreen"


def test_tool_env_not_headless_for_gui_tools(tmp_path):
    env = rtab.tool_env(_bundle_tool(tmp_path), headless=False)
    assert "QT_QPA_PLATFORM" not in env
    assert env["DYLD_LIBRARY_PATH"].endswith("X.app/Contents/Frameworks")  # 函式庫路徑照樣要設


def _capture(monkeypatch):
    """換掉找工具與 subprocess.run：回傳 (指令清單, 環境變數清單)，不真的執行 RTAB-Map。"""
    calls, envs = [], []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        envs.append(kw["env"])
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(rtab, "find_tool", lambda name, dirs=rtab.TOOL_DIRS: f"/bin/{name}")
    monkeypatch.setattr(rtab.subprocess, "run", fake_run)
    return calls, envs


def test_reprocess_command(tmp_path, monkeypatch):
    calls, envs = _capture(monkeypatch)
    a, b = tmp_path / "a.db", tmp_path / "b.db"
    a.write_text("")
    b.write_text("")
    assert main(["rtab", "reprocess", str(a), str(b), "--out", str(tmp_path / "m.db"), "--odom"]) == 0
    cmd = calls[0]
    assert cmd[0] == "/bin/rtabmap-reprocess"
    assert "-default" in cmd and "-odom" in cmd
    assert cmd.index("-default") < cmd.index("-odom")
    assert cmd[-2] == f"{a};{b}" and cmd[-1] == str(tmp_path / "m.db")
    assert "--Rtabmap/CreateIntermediateNodes" in cmd
    assert envs[0]["QT_QPA_PLATFORM"] == "offscreen"


def test_reprocess_merge_without_odom_keeps_input_params(tmp_path, monkeypatch):
    calls, _ = _capture(monkeypatch)
    a, b = tmp_path / "a.db", tmp_path / "b.db"
    a.write_text("")
    b.write_text("")
    assert main(["rtab", "reprocess", str(a), str(b), "--out", str(tmp_path / "m.db")]) == 0
    cmd = calls[0]
    assert "-default" not in cmd and "-odom" not in cmd
    assert cmd[-2] == f"{a};{b}" and cmd[-1] == str(tmp_path / "m.db")


def test_reprocess_missing_input_runs_nothing(tmp_path, monkeypatch):
    calls, _ = _capture(monkeypatch)
    with pytest.raises(SystemExit):
        main(["rtab", "reprocess", str(tmp_path / "nope.db"), "--out", str(tmp_path / "m.db")])
    assert calls == []


def test_export_command(tmp_path, monkeypatch):
    calls, envs = _capture(monkeypatch)
    db = tmp_path / "office.db"
    db.write_text("")
    assert main(["rtab", "export", str(db), "--out", str(tmp_path / "exp")]) == 0
    cmd = calls[0]
    assert cmd[0] == "/bin/rtabmap-export" and cmd[-1] == str(db)
    for flag in ("--mesh", "--texture", "--poses"):
        assert flag in cmd
    assert cmd[cmd.index("--output") + 1] == "office"
    assert cmd[cmd.index("--output_dir") + 1] == str(tmp_path / "exp")
    assert cmd[cmd.index("--max_polygons") + 1] == "1000000"
    assert cmd[cmd.index("--texture_count") + 1] == "4"
    assert cmd[cmd.index("--texture_size") + 1] == "8192"
    assert cmd[cmd.index("--max_range") + 1] == "4.0"
    assert envs[0]["QT_QPA_PLATFORM"] == "offscreen"


def test_export_defaults_to_data_export_folder(tmp_path, monkeypatch):
    calls, _ = _capture(monkeypatch)
    monkeypatch.setattr(rtab, "DATA", tmp_path / "data")
    db = tmp_path / "2F.db"
    db.write_text("")
    assert main(["rtab", "export", str(db)]) == 0
    out = tmp_path / "data" / "export" / "2F"
    assert calls[0][calls[0].index("--output_dir") + 1] == str(out)
    assert out.is_dir()


def test_record_images_writes_ini(tmp_path, monkeypatch):
    calls, envs = _capture(monkeypatch)
    monkeypatch.setattr(rtab, "DATA", tmp_path / "data")
    ds = tmp_path / "seg"
    (ds / "rgb_sync").mkdir(parents=True)
    out = tmp_path / "raw.db"
    assert main(["rtab", "record-images", str(ds), "--out", str(out)]) == 0
    cmd = calls[0]
    assert cmd[:2] == ["/bin/rtabmap-dataRecorder", "-hide"] and cmd[-1] == str(out)
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    cp.read(cmd[-2])
    assert cp["Camera"]["rgbd\\driver"] == "7"
    assert envs[0]["QT_QPA_PLATFORM"] == "offscreen"


def test_record_images_needs_converted_dataset(tmp_path, monkeypatch):
    calls, _ = _capture(monkeypatch)
    monkeypatch.setattr(rtab, "DATA", tmp_path / "data")
    with pytest.raises(SystemExit):
        main(["rtab", "record-images", str(tmp_path)])  # 沒有 rgb_sync/：還沒跑 scan convert
    assert calls == []


def test_view_opens_gui_viewer_not_headless(tmp_path, monkeypatch):
    calls, envs = _capture(monkeypatch)
    db = tmp_path / "2F.db"
    db.write_text("")
    assert main(["rtab", "view", str(db)]) == 0
    assert calls[0] == ["/bin/rtabmap-databaseViewer", str(db)]
    assert "QT_QPA_PLATFORM" not in envs[0]  # offscreen 會讓 databaseViewer 不開視窗


def test_core_args_cli(capsys):
    assert main(["rtab", "core-args", "--working-dir", "/tmp/wd"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[:2] == ["--Rtabmap/CreateIntermediateNodes", "true"]
    assert lines[-2:] == ["--Rtabmap/WorkingDirectory", "/tmp/wd"]


def test_live_ini_writes_live_camera_section(tmp_path, monkeypatch):
    monkeypatch.setattr(rtab, "LIVE_HOME", tmp_path / "home")
    assert main(["rtab", "live-ini"]) == 0
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    cp.read(tmp_path / "home" / ".rtabmap" / "rtabmap.ini")
    assert dict(cp["Camera"]) == rtab.load_params()["live_camera"]


def test_ate_command_reports_rmse_in_cm_and_pair_count(tmp_path, capsys):
    corners = [(1, 1, 0), (1, -1, 0), (-1, -1, 0), (-1, 1, 0)]
    gt, est = tmp_path / "gt.txt", tmp_path / "est.txt"
    gt.write_text("".join(f"{100 + i * 0.1:.6f} {x} {y} {z} 0 0 0 1\n" for i, (x, y, z) in enumerate(corners)))
    # 整個放大 1.1 倍：最佳剛體對齊就是不動，每個角誤差 0.1 × √2 m = 14.1 cm
    est.write_text(
        "".join(f"{100.004 + i * 0.1:.6f} {1.1 * x} {1.1 * y} {z} 0 0 0 1 {i}\n" for i, (x, y, z) in enumerate(corners))
    )
    assert main(["rtab", "ate", str(est), str(gt)]) == 0
    out = capsys.readouterr().out
    assert "14.1 cm" in out and "4 個配對點" in out


def test_shell_scripts_brace_variables_before_fullwidth_text():
    # bash 3.2（macOS 內建）在 UTF-8 環境會把 "$DB_DIR；" 裡全形字的第一個位元組算進變數名稱，
    # set -u 下直接 "unbound variable" 結束，現場啟動就死在開 RTAB-Map 之前；bash -n 和 shellcheck 都抓不到
    unbraced = re.compile(r"\$[A-Za-z_][A-Za-z0-9_]*(?=[^\x00-\x7f])")
    for script in (rtab.REPO / "scripts" / "start.sh", *rtab.REPO.glob("*.command")):
        for n, line in enumerate(script.read_text().splitlines(), 1):
            if not line.lstrip().startswith("#"):
                assert not unbraced.search(line), f"{script.name}:{n} 變數後面直接接全形字，要寫成 ${{名稱}}：{line.strip()}"
