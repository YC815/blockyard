import configparser
import re
import shutil
import sqlite3
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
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
    assert p["core"]["Vis/MaxDepth"] == "6"  # 336L 可信深度 0.25–6 m，遠處噪聲大的點不拿來當特徵
    cam = p["live_camera"]
    assert cam["imgRate"] == "15"  # 限 15 fps：odometry 跟得上（慢於相機就丟幀）、無風扇筆電不易降頻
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
    assert cam["Images\\sync_stamps"] == "false"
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


def _dataset(root, name="seg", n=2):
    """scan convert 輸出的最小版本：calibration.yaml 加上 n 組同名的 rgb_sync／depth_sync 檔。"""
    d = root / name
    (d / "rgb_sync").mkdir(parents=True)
    (d / "depth_sync").mkdir()
    (d / "calibration.yaml").write_text("")
    for i in range(n):
        (d / "rgb_sync" / f"{100 + i}.000000.jpg").write_text("")
        (d / "depth_sync" / f"{100 + i}.000000.png").write_text("")
    return d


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
    assert cmd[cmd.index("--Rtabmap/CreateIntermediateNodes") + 1] == "true"  # scan fuse 要每一幀的位姿
    assert cmd[cmd.index("--Vis/MaxFeatures") + 1] == "2000"
    assert cmd[cmd.index("--Odom/ResetCountdown") + 1] == "1"
    assert envs[0]["QT_QPA_PLATFORM"] == "offscreen"


def test_reprocess_merge_without_odom_keeps_input_params(tmp_path, monkeypatch):
    calls, _ = _capture(monkeypatch)
    a, b = tmp_path / "a.db", tmp_path / "b.db"
    a.write_text("")
    b.write_text("")
    assert main(["rtab", "reprocess", str(a), str(b), "--out", str(tmp_path / "m.db")]) == 0
    cmd = calls[0]
    assert "-default" not in cmd and "-odom" not in cmd
    assert cmd[cmd.index("--Rtabmap/CreateIntermediateNodes") + 1] == "true"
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
    assert cmd[cmd.index("--max_polygons") + 1] == "300000"
    assert cmd[cmd.index("--texture_count") + 1] == "1"
    assert cmd[cmd.index("--texture_size") + 1] == "8192"
    assert cmd[cmd.index("--max_range") + 1] == "4.0"
    assert "--decimation" not in cmd and "--poisson_depth" not in cmd
    assert envs[0]["QT_QPA_PLATFORM"] == "offscreen"


def test_export_preview_flags(tmp_path, monkeypatch):
    calls, _ = _capture(monkeypatch)
    db = tmp_path / "office.db"
    db.write_text("")
    assert main(["rtab", "export", str(db), "--out", str(tmp_path / "exp"), "--decimation", "8", "--poisson-depth", "8"]) == 0
    cmd = calls[0]
    assert cmd[cmd.index("--decimation") + 1] == "8"
    assert cmd[cmd.index("--poisson_depth") + 1] == "8"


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
    ds = _dataset(tmp_path)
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


def _assert_record_images_rejected(tmp_path, monkeypatch, ds, message):
    """RTAB-Map 的 RGB-D Images 來源初始化失敗時，無視窗模式下 dataRecorder 會卡死在看不見的對話框，所以一律先擋。"""
    calls, _ = _capture(monkeypatch)
    monkeypatch.setattr(rtab, "DATA", tmp_path / "data")
    with pytest.raises(SystemExit, match=re.escape(message)):
        main(["rtab", "record-images", str(ds)])
    assert calls == []
    assert not (tmp_path / "data").exists()  # 檢查在寫 ini、建資料夾之前


def test_record_images_rejects_missing_calibration(tmp_path, monkeypatch):
    ds = _dataset(tmp_path)
    (ds / "calibration.yaml").unlink()
    _assert_record_images_rejected(tmp_path, monkeypatch, ds, "calibration.yaml")


def test_record_images_rejects_missing_depth_sync(tmp_path, monkeypatch):
    ds = _dataset(tmp_path)
    shutil.rmtree(ds / "depth_sync")
    _assert_record_images_rejected(tmp_path, monkeypatch, ds, "depth_sync/ 或裡面是空的")


def test_record_images_rejects_empty_rgb_sync(tmp_path, monkeypatch):
    ds = _dataset(tmp_path)
    for f in (ds / "rgb_sync").iterdir():
        f.unlink()
    _assert_record_images_rejected(tmp_path, monkeypatch, ds, "rgb_sync/ 或裡面是空的")


def test_record_images_rejects_empty_depth_sync(tmp_path, monkeypatch):
    ds = _dataset(tmp_path)
    for f in (ds / "depth_sync").iterdir():
        f.unlink()
    _assert_record_images_rejected(tmp_path, monkeypatch, ds, "depth_sync/ 或裡面是空的")


def test_record_images_counts_only_visible_files(tmp_path, monkeypatch):
    ds = _dataset(tmp_path)
    for f in (ds / "rgb_sync").iterdir():
        f.unlink()
    (ds / "rgb_sync" / ".DS_Store").write_text("")  # Finder 偷放的檔不算影像
    (ds / "rgb_sync" / "old").mkdir()  # 子資料夾也不算
    _assert_record_images_rejected(tmp_path, monkeypatch, ds, "rgb_sync/ 或裡面是空的")


def test_record_images_rejects_unequal_counts(tmp_path, monkeypatch):
    ds = _dataset(tmp_path, n=3)
    next(iter((ds / "depth_sync").iterdir())).unlink()
    _assert_record_images_rejected(tmp_path, monkeypatch, ds, "數量要一樣")


@pytest.mark.parametrize("name", ["a,b", "a;b"])
def test_record_images_rejects_comma_or_semicolon_in_path(tmp_path, monkeypatch, name):
    ds = _dataset(tmp_path, name=name)  # 其他都正常，只有路徑有逗號／分號
    _assert_record_images_rejected(tmp_path, monkeypatch, ds, "逗號或分號")


def test_recovery_command(tmp_path, monkeypatch):
    calls, envs = _capture(monkeypatch)
    db = tmp_path / "rtabmap.tmp.db"
    db.write_text("")
    assert main(["rtab", "recovery", str(db)]) == 0
    assert calls[0] == ["/bin/rtabmap-recovery", str(db)]
    assert envs[0]["QT_QPA_PLATFORM"] == "offscreen"


def test_recovery_missing_db_runs_nothing(tmp_path, monkeypatch):
    calls, _ = _capture(monkeypatch)
    with pytest.raises(SystemExit, match="找不到"):
        main(["rtab", "recovery", str(tmp_path / "rtabmap.tmp.db")])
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


def test_missing_tool_is_one_chinese_line_not_a_traceback(tmp_path, monkeypatch):
    def missing(name, dirs=rtab.TOOL_DIRS):
        raise rtab.ToolMissing(f"找不到 {name}：安裝 RTAB-Map 0.23.8（見 rtabmap/README.md）")

    monkeypatch.setattr(rtab, "find_tool", missing)
    db = tmp_path / "2F.db"
    db.write_text("")
    with pytest.raises(SystemExit) as e:
        main(["rtab", "view", str(db)])
    assert str(e.value.code) == "找不到 rtabmap-databaseViewer：安裝 RTAB-Map 0.23.8（見 rtabmap/README.md）"


def test_ate_without_time_overlap_is_one_chinese_line(tmp_path):
    est, gt = tmp_path / "est.txt", tmp_path / "gt.txt"
    est.write_text("".join(f"{t}.0 {t} 0 0 0 0 0 1\n" for t in (1, 2, 3)))
    gt.write_text("".join(f"{t}.0 {t} 0 0 0 0 0 1\n" for t in (101, 102, 103)))
    with pytest.raises(SystemExit) as e:
        main(["rtab", "ate", str(est), str(gt)])
    assert "無法比較" in str(e.value.code)


def test_ate_missing_file_is_one_chinese_line(tmp_path):
    gt = tmp_path / "gt.txt"
    gt.write_text("1.0 0 0 0 0 0 0 1\n")
    with pytest.raises(SystemExit) as e:
        main(["rtab", "ate", str(tmp_path / "nope.txt"), str(gt)])
    assert "找不到" in str(e.value.code) and "nope.txt" in str(e.value.code)


def test_ate_malformed_trajectory_names_file_and_line(tmp_path):
    est, gt = tmp_path / "est.txt", tmp_path / "gt.txt"
    est.write_text("1.0 0 0 0 0 0 0 1\n2.0 oops 0 0 0 0 0 1\n")
    gt.write_text("1.0 0 0 0 0 0 0 1\n")
    with pytest.raises(SystemExit) as e:
        main(["rtab", "ate", str(est), str(gt)])
    assert "est.txt" in str(e.value.code) and "第 2 行" in str(e.value.code)


def test_run_echoes_command_before_tool_output():
    # stdout 被管線接走（寫日誌、tee）時 print 是緩衝的：沒 flush 的話「$ 指令」會排到工具輸出之後
    code = "import sys; from scan import rtab; sys.exit(rtab._run([sys.executable, '-c', 'print(\"TOOL-OUTPUT\")']))"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0
    assert r.stdout.index("$ ") < r.stdout.index("TOOL-OUTPUT")


def test_shell_scripts_brace_variables_before_fullwidth_text():
    # bash 3.2（macOS 內建）在 UTF-8 環境會把 "$DB_DIR；" 裡全形字的第一個位元組算進變數名稱，
    # set -u 下直接 "unbound variable" 結束，現場啟動就死在開 RTAB-Map 之前；bash -n 和 shellcheck 都抓不到
    unbraced = re.compile(r"\$[A-Za-z_][A-Za-z0-9_]*(?=[^\x00-\x7f])")
    for script in (*rtab.REPO.glob("scripts/*.sh"), *rtab.REPO.glob("*.command")):
        for n, line in enumerate(script.read_text().splitlines(), 1):
            if not line.lstrip().startswith("#"):
                assert not unbraced.search(line), f"{script.name}:{n} 變數後面直接接全形字，要寫成 ${{名稱}}：{line.strip()}"


def _rtab_db(path, nodes, links):
    """最小的 RTAB-Map schema：nodes＝[(id, map_id, stamp[, weight])]，links＝[(from, to, type)]。weight 預設 0（關鍵幀）。"""
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE Node (id INTEGER, map_id INTEGER, stamp FLOAT, weight INTEGER DEFAULT 0, pose BLOB)")
    nodes = [tuple(n) + (0,) * (4 - len(n)) for n in nodes]
    con.execute("CREATE TABLE Link (from_id INTEGER, to_id INTEGER, type INTEGER, information_matrix BLOB, transform BLOB, user_data BLOB)")
    con.executemany("INSERT INTO Node (id, map_id, stamp, weight) VALUES (?, ?, ?, ?)", nodes)
    con.executemany("INSERT INTO Link (from_id, to_id, type) VALUES (?, ?, ?)", links)
    con.commit()
    con.close()


def test_disconnected_segments(tmp_path):
    db = tmp_path / "m.db"
    # map 0：0–2 秒；map 1：3–4 秒接回 map 0；map 2：5–7 秒沒接回；map 3：8 秒只接到 map 2
    # 7.5 是 map 2 的中間幀（weight −1），不算進關鍵幀數
    nodes = [(1, 0, 100), (2, 0, 101), (3, 0, 102), (4, 1, 103), (5, 1, 104), (6, 2, 105), (7, 2, 106), (8, 2, 107), (9, 3, 108), (10, 2, 106.5, -1)]
    links = [(1, 2, 0), (2, 3, 0), (4, 5, 0), (5, 2, 1), (6, 7, 0), (7, 8, 0), (9, 7, 1)]
    _rtab_db(db, nodes, links)
    assert rtab.disconnected_segments(db) == [(5.0, 8.0, 4)]


def test_add_gravity_links(tmp_path):
    from types import SimpleNamespace

    db = tmp_path / "m.db"
    # 第 4 個是中間幀（weight −1），不加
    _rtab_db(db, [(1, 0, 1.0), (2, 0, 2.0), (3, 0, 50.0), (4, 0, 1.5, -1)], [(1, 2, 0), (1, 1, rtab.GRAVITY_LINK)])
    t = np.arange(0, 5, 0.005)
    acc = np.column_stack([t * 1e6, t * 1e6, np.tile([0, -9.8, 0], (len(t), 1))])
    seg = SimpleNamespace(imu=lambda kind: acc, calib=SimpleNamespace(accel_to_color=None))
    assert rtab.add_gravity_links(db, seg) == 2  # 第 3 個節點附近沒有 IMU
    con = sqlite3.connect(db)
    rows = con.execute("SELECT from_id, to_id, information_matrix, transform FROM Link WHERE type = ?", (rtab.GRAVITY_LINK,)).fetchall()
    assert [(a, b) for a, b, _, _ in rows] == [(1, 1), (2, 2)]  # 舊的那條被換掉
    T = np.frombuffer(rows[0][3], np.float32).reshape(3, 4)
    assert T[2, :3] == pytest.approx([0, 0, 1])  # 相機水平：世界 z 就是 base z
    assert len(rows[0][2]) == 36 * 8
    assert con.execute("SELECT COUNT(*) FROM Link WHERE type = 0").fetchone()[0] == 1


def test_bridge_resets(tmp_path):
    from scipy.spatial.transform import Rotation

    db = tmp_path / "m.db"
    # 3 跟丟（另開 map 1）；5、6 連續跟丟（map 2、3），7 接著追到；8 跟丟前停了 2.4 秒，超過 BRIDGE_MAX_S 不補
    nodes = [(1, 0, 0.0), (2, 0, 0.1), (3, 1, 0.2), (4, 1, 0.3), (5, 2, 0.4), (6, 3, 0.5), (7, 3, 0.6), (8, 4, 3.0), (9, 4, 3.1)]
    _rtab_db(db, nodes, [(1, 2, 0), (3, 4, 0), (6, 7, 0), (8, 9, 0)])
    t = np.arange(0, 5, 0.005)
    gyro = np.column_stack([t * 1e6, t * 1e6, np.tile([0, 0, 1.0], (len(t), 1))])  # 光學 z 每秒 1 弧度 = base x
    seg = SimpleNamespace(imu=lambda kind: gyro, calib=SimpleNamespace(gyro_to_color=None))
    assert rtab.bridge_resets(db, [seg]) == 3
    assert rtab.bridge_resets(db, [seg]) == 0  # 已經連上的不重複加
    con = sqlite3.connect(db)
    rows = con.execute("SELECT from_id, to_id, transform, information_matrix FROM Link WHERE rowid > 4 ORDER BY rowid").fetchall()
    assert [(a, b) for a, b, _, _ in rows] == [(2, 3), (3, 2), (4, 5), (5, 4), (5, 6), (6, 5)]
    T = np.frombuffer(rows[2][2], np.float32).reshape(3, 4)
    assert Rotation.from_matrix(T[:, :3]).as_rotvec() == pytest.approx([0.1, 0, 0], abs=1e-3)
    assert T[:, 3] == pytest.approx([0, 0, 0])
    assert len(rows[0][3]) == 36 * 8
    assert rtab.disconnected_segments(db) == [(3.0, 3.1, 2)]


def test_bridge_resets_without_gyro_uses_identity(tmp_path):
    db = tmp_path / "m.db"
    _rtab_db(db, [(1, 0, 0.0), (2, 1, 0.1)], [])
    seg = SimpleNamespace(imu=lambda kind: np.zeros((0, 5)), calib=SimpleNamespace(gyro_to_color=None))
    assert rtab.bridge_resets(db, [seg]) == 1
    T = np.frombuffer(sqlite3.connect(db).execute("SELECT transform FROM Link").fetchone()[0], np.float32).reshape(3, 4)
    assert T[:, :3] == pytest.approx(np.eye(3))


def test_add_more_loops_copies_new_links_back(tmp_path, monkeypatch):
    db = tmp_path / "m.db"
    _rtab_db(db, [(1, 0, 0.0), (2, 0, 1.0), (3, 0, 2.0)], [(1, 2, 0), (2, 1, 0), (1, 3, 1), (3, 1, 1)])
    monkeypatch.setattr(rtab, "find_tool", lambda name: tmp_path / name)
    calls = []

    def fake_run(cmd, env=None, capture_output=False):
        calls.append(cmd)
        con = sqlite3.connect(cmd[-1])  # 在副本上加閉環，結束碼不是 0（存字典時 FATAL）
        con.executemany("INSERT INTO Link (from_id, to_id, type) VALUES (?, ?, 4)", [(2, 3), (3, 2)])
        con.commit()
        return subprocess.CompletedProcess(cmd, 1)

    monkeypatch.setattr(rtab.subprocess, "run", fake_run)
    assert rtab.add_more_loops(db) == 1
    assert calls[0][1:7] == list(rtab.MORE_LOOPS_ARGS) and calls[0][-1] != str(db)  # 跑在副本上
    assert rtab.add_more_loops(db) == 0  # 已經有的不重複加
    links = sqlite3.connect(db).execute("SELECT from_id, to_id, type FROM Link ORDER BY rowid").fetchall()
    assert links[4:] == [(2, 3, 4), (3, 2, 4)]
    assert list(tmp_path.iterdir()) == [db]  # 副本刪掉了


def test_bridge_resets_rechains_initial_poses(tmp_path):
    from scipy.spatial.transform import Rotation

    db = tmp_path / "m.db"
    # map 0：1、2；2 之後跟丟，3 起另開 map 1，odometry 照原樣接著（3 的位姿 = 2 的位姿），4 在 3 前方 1 m
    _rtab_db(db, [(1, 0, 0.0), (2, 0, 0.1), (3, 1, 0.2), (4, 1, 0.3)], [(1, 2, 0), (3, 4, 0)])
    con = sqlite3.connect(db)
    for nid, x in ((1, 0.0), (2, 1.0), (3, 1.0), (4, 2.0)):
        T = np.hstack([np.eye(3), [[x], [0], [0]]]).astype(np.float32)
        con.execute("UPDATE Node SET pose = ? WHERE id = ?", (T.tobytes(), nid))
    con.commit()
    con.close()
    t = np.arange(0, 1, 0.005)
    gyro = np.column_stack([t * 1e6, t * 1e6, np.tile([0, -10.0, 0], (len(t), 1))])  # 光學 −y = base z：0.1 秒左轉 1 弧度
    seg = SimpleNamespace(imu=lambda kind: gyro, calib=SimpleNamespace(gyro_to_color=None))
    assert rtab.bridge_resets(db, [seg]) == 1
    poses = {i: np.frombuffer(p, np.float32).reshape(3, 4) for i, p in sqlite3.connect(db).execute("SELECT id, pose FROM Node")}
    assert poses[2][:, 3] == pytest.approx([1, 0, 0])  # 跟丟前不動
    assert Rotation.from_matrix(poses[3][:, :3]).as_rotvec() == pytest.approx([0, 0, 1.0], abs=1e-3)
    assert poses[4][:, 3] == pytest.approx([1 + np.cos(1.0), np.sin(1.0), 0], abs=1e-3)  # 整張地圖跟著轉
    before = sqlite3.connect(db).execute("SELECT pose FROM Node WHERE id = 4").fetchone()
    rtab.bridge_resets(db, [seg])  # 再跑一次不會再轉
    assert sqlite3.connect(db).execute("SELECT pose FROM Node WHERE id = 4").fetchone() == before


def test_add_gravity_links_levels_odometry_frame(tmp_path):
    from types import SimpleNamespace

    db = tmp_path / "m.db"
    _rtab_db(db, [(1, 0, 1.0), (2, 0, 2.0)], [(1, 2, 0)])
    # odometry 座標 = 第一幀機體座標，相機往下俯 30°（繞 base y 轉）：IMU 量到的上方在 base 裡是傾斜的
    a = np.radians(30)
    Ry = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    con = sqlite3.connect(db)
    for nid, x in ((1, 0.0), (2, 1.0)):
        con.execute("UPDATE Node SET pose = ? WHERE id = ?", (np.hstack([np.eye(3), [[x], [0], [0]]]).astype(np.float32).tobytes(), nid))
    con.commit()
    con.close()
    up_base = Ry.T @ np.array([0, 0, 1.0])  # 世界的上方在（俯 30° 的）base 座標
    up_optical = np.array([-up_base[1], -up_base[2], up_base[0]])  # optical_to_base 的反運算
    t = np.arange(0, 5, 0.005)
    acc = np.column_stack([t * 1e6, t * 1e6, np.tile(up_optical * 9.8, (len(t), 1))])
    seg = SimpleNamespace(imu=lambda kind: acc, calib=SimpleNamespace(accel_to_color=None))
    rtab.add_gravity_links(db, seg)
    P = {i: np.frombuffer(p, np.float32).reshape(3, 4) for i, p in sqlite3.connect(db).execute("SELECT id, pose FROM Node")}
    assert (P[1][:, :3] @ up_base) == pytest.approx([0, 0, 1], abs=1e-3)  # 轉正後第一幀的上方是 z
    assert np.linalg.norm(P[2][:, 3]) == pytest.approx(1.0, abs=1e-5)  # 整張剛體轉，距離不變
    before = P[2].tobytes()
    rtab.add_gravity_links(db, seg)  # 再跑一次不會再轉
    assert sqlite3.connect(db).execute("SELECT pose FROM Node WHERE id = 2").fetchone()[0] == before


def test_runs():
    t = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]
    m = [0, 1, 1, 1, 1, 0, 1, 0, 1, 1]
    assert rtab._runs(t, m, min_len_s=3) == [(1, 4)]
    assert rtab._runs(t, m, min_len_s=1) == [(1, 4), (8, 9)]


def test_export_uses_gravity_sigma(tmp_path, monkeypatch):
    calls, _ = _capture(monkeypatch)
    db = tmp_path / "office.db"
    db.write_text("")
    assert main(["rtab", "export", str(db), "--out", str(tmp_path / "exp")]) == 0
    cmd = calls[0]
    assert cmd[cmd.index("--Optimizer/GravitySigma") + 1] == str(rtab.GRAVITY_SIGMA)
