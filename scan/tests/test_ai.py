"""scan game ai：用假 agent 腳本跑規劃＋分工＋summary（建模、對照圖、回報標記換成假的）。"""

import json
import stat
import types

import pytest

from scan.game import ai

FAKE = r"""#!/usr/bin/env python3
import json, sys
from pathlib import Path
prompt = sys.argv[1]
task = json.loads(Path(prompt.split("任務檔：")[1]).read_text())
here = Path(task["report"]).parent
if task["role"] == "plan":
    (here / "tasks.json").write_text(json.dumps(PLAN))
    Path(task["report"]).write_text("# plan\n\n判斷。\n")
else:
    if task["code"] == "bad":
        sys.exit(3)
    Path(task["report"]).write_text("# r\n\n" + task["code"] + " 修好了。\n\n第二段\n")
    parts = Path(task["sp"]) / "parts"
    parts.mkdir(exist_ok=True)
    (parts / (task["code"] + ".json")).write_text("{}")
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    seg = proj / "段" / "seg1"
    sp = proj / "遊戲版" / "教室"
    (sp / "ref").mkdir(parents=True)
    (sp / "ref" / "layout.pkl").write_bytes(b"x")
    seg.mkdir(parents=True)
    (proj / "project.json").write_text("{}")
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "notes.py").write_text("import sys, pathlib\npathlib.Path(sys.argv[1], 'notes.called').write_text(' '.join(sys.argv[2:]))\n")
    (tools / "compare.py").write_text("import sys, pathlib\npathlib.Path(sys.argv[3]).write_bytes(b'jpg')\n")
    monkeypatch.setattr(ai, "TOOLS", tools)
    monkeypatch.setattr(ai, "build_cmd", lambda source, sp: ["/bin/sh", "-c", f"echo '{{\"items\": [1,2,3]}}' > '{sp}/instances.fit.json'"])
    return types.SimpleNamespace(proj=proj, seg=seg, sp=sp, tmp=tmp_path)


def agent(env, plan):
    f = env.tmp / "agent.py"
    f.write_text(FAKE.replace("PLAN", repr(plan)))
    f.chmod(f.stat().st_mode | stat.S_IEXEC)
    return f"python3 {f} {{prompt}}"


def args(env, cmd, mode="new", parallel=2):
    return types.SimpleNamespace(sp=env.sp, source=env.seg, mode=mode, cmd=cmd, parallel=parallel)


def summary(env):
    (run,) = (env.sp / ".ai").iterdir()
    return run, json.loads((run / "summary.json").read_text())


def test_prefix():
    assert ai.prefix_of("Lab-1") == "lab1"
    assert ai.prefix_of("教室") == ai.prefix_of("教室") and ai.prefix_of("教室").startswith("s")


def test_new_with_failed_agent(env, capsys):
    plan = [{"role": "walls", "code": "walls", "brief": "牆"}, {"role": "props", "code": "bad", "brief": "壞"}, {"role": "props", "code": "desk", "brief": "桌"}]
    assert ai.run(args(env, agent(env, plan))) == 1  # 有任務失敗 → 整輪標失敗，但每件都跑完了
    out = capsys.readouterr().out
    assert "總步驟 5" in out and "分工 3/3" in out and "失敗：" in out
    run, s = summary(env)
    assert [t["code"] for t in s["tasks"]] == ["walls", "bad", "desk"]
    assert [t["ok"] for t in s["tasks"]] == [True, False, True]
    assert s["tasks"][1]["exit_code"] == 3 and s["tasks"][0]["report"].endswith("walls.md")
    assert s["build_ok"] is True and s["items"] == 3 and s["compare"].endswith("compare.jpg") and not s["ok"]
    task = json.loads((run / "desk.task.json").read_text())
    assert task["report"] == str(run / "desk.md") and task["props"] == str(env.proj / "家具") and task["seg"] == str(env.seg)
    assert (env.sp / "parts" / "desk.json").exists() and (run / "desk.log").exists()


def test_notes_mark_fixed(env, capsys):
    plan = [{"role": "props", "code": "a", "brief": "x", "notes": [3, 5]}, {"role": "props", "code": "bad", "brief": "y", "notes": [4]}]
    ai.run(args(env, agent(env, plan), mode="notes"))
    assert "總步驟 6" in capsys.readouterr().out
    assert (env.sp / "notes.called").read_text() == "fixed 5 a 修好了。"  # 最後一次呼叫；失敗的任務（#4）不標


def test_bad_tasks_json(env, capsys):
    for plan in ([], {"a": 1}, [{"role": "props", "code": "x"}], [{"role": "props", "code": "x", "brief": "b"}] * 2):
        assert ai.run(args(env, agent(env, plan))) == 1
        assert "失敗：" in capsys.readouterr().out
    assert len(list((env.sp / ".ai").iterdir())) >= 1


def test_plan_agent_fails(env, capsys):
    assert ai.run(args(env, "exit 7 #{prompt}")) == 1
    _, s = summary(env)
    assert s["ok"] is False and "規劃 agent 失敗" in s["error"]


def test_timeout(env, tmp_path):
    code = ai.run_agent("sleep 30 #{prompt}", "x", tmp_path, tmp_path / "l.log", 0.3)
    assert code == 124


def test_render_cmd_quotes():
    assert ai.render_cmd("a {prompt}", "it's") == "a 'it'\"'\"'s'"
    assert ai.render_cmd("a", "p") == "a p"
