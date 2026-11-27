"""scan game ai：一輪 AI 重建。準備 → 規劃（1 個 agent）→ 分工（N 個 agent 同時）→ 建模 → 對照圖 → 回報標記 → summary.json。
任務契約見 agent/*.md。agent 指令範本由呼叫的人給（--cmd，{prompt} 換成 shell 跳脫過的一句話），不綁特定廠牌。
輸出格式照 scripts/*.sh：「總步驟 N」、「== i 名稱（HH:MM 開始）」、「-- i 名稱：N 秒」、「失敗：」、最後一行「完成。」。"""

from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
TOOLS = REPO / "scan" / "tools" / "game"
TIMEOUT = 45 * 60  # 單一 agent 逾時（秒）
ROLE_DOC = {"props": "家具", "walls": "牆線"}
CODE_RULE = re.compile(r"^[a-z0-9]+$")


def say(msg: str = "") -> None:
    print(msg, flush=True)


def prefix_of(name: str) -> str:
    """空間代號：名字裡的小寫英數；全是中文就用名字的雜湊前 4 碼（固定、不會撞前綴）。"""
    p = re.sub(r"[^a-z0-9]", "", name.lower())
    return p[:12] or "s" + hashlib.md5(name.encode()).hexdigest()[:4]


def project_of(path: Path) -> Path:
    for p in [path, *path.parents]:
        if (p / "project.json").exists():
            return p
    return path.parent.parent  # 專案/{段,場景,遊戲版}/<名> 的慣例


def render_cmd(template: str, prompt: str) -> str:
    q = shlex.quote(prompt)
    return template.replace("{prompt}", q) if "{prompt}" in template else f"{template} {q}"


def run_agent(template: str, prompt: str, repo: Path, log: Path, timeout: float) -> int:
    """跑一個 agent：/bin/bash -lc、cwd=repo，輸出存 log。逾時砍整個行程群組，結束碼 124。"""
    with log.open("wb") as out:
        p = subprocess.Popen(["/bin/bash", "-lc", render_cmd(template, prompt)], cwd=repo, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            return p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            out.write(f"\n（逾時 {int(timeout)} 秒，已砍掉）\n".encode())
            return 124


def check_tasks(path: Path) -> tuple[list[dict] | None, str | None]:
    """規劃交回的 tasks.json：回傳 (任務, 不合格原因)。"""
    if not path.exists():
        return None, "規劃沒有寫 tasks.json"
    try:
        tasks = json.loads(path.read_text())
    except ValueError as e:
        return None, f"tasks.json 不是 JSON：{e}"
    if not isinstance(tasks, list) or not tasks:
        return None, "tasks.json 要是非空的 list"
    seen: set[str] = set()
    for i, t in enumerate(tasks, 1):
        if not isinstance(t, dict):
            return None, f"tasks.json 第 {i} 份不是物件"
        for k in ("role", "code", "brief"):
            if not isinstance(t.get(k), str) or not t[k].strip():
                return None, f"tasks.json 第 {i} 份缺 {k}"
        if t["role"] not in ROLE_DOC:
            return None, f"tasks.json 第 {i} 份 role「{t['role']}」不認得（只有 {', '.join(ROLE_DOC)}）"
        if not CODE_RULE.match(t["code"]) or t["code"] == "plan":
            return None, f"tasks.json 第 {i} 份 code「{t['code']}」要是小寫英數字（且不能叫 plan）"
        if t["code"] in seen:
            return None, f"tasks.json 的 code「{t['code']}」重複"
        seen.add(t["code"])
    return tasks, None


def first_paragraph(report: Path) -> str:
    try:
        text = report.read_text()
    except OSError:
        return ""
    for para in re.split(r"\n\s*\n", text):
        body = "\n".join(l for l in para.strip().splitlines() if not l.startswith("#")).strip()
        if body:
            return body
    return ""


def py(script: str, *args) -> list[str]:
    return [sys.executable, str(TOOLS / script), *map(str, args)]


def build_cmd(source: Path, sp: Path) -> list[str]:
    return [sys.executable, "-c", "import sys; from scan.cli import main; sys.exit(main(sys.argv[1:]))", "game", "build", str(source), "--instances", str(sp / "instances.json"), "--out", str(sp / "模型")]


def items_of(sp: Path) -> int | None:
    for f, pick in ((sp / "instances.fit.json", lambda d: len(d["items"])), (sp / "模型" / "scene.json", lambda d: d["stats"]["items"])):
        try:
            return int(pick(json.loads(f.read_text())))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


class Steps:
    def __init__(self, total: int):
        self.t0 = self.t = time.time()
        say(f"總步驟 {total}")

    def start(self, i: int, name: str) -> None:
        self.i, self.name, self.t = i, name, time.time()
        say(f"\n== {i} {name}（{datetime.now():%H:%M} 開始）")

    def end(self, note: str = "") -> None:
        say(f"-- {self.i} {self.name}：{int(time.time() - self.t)} 秒" + (f"（{note}）" if note else ""))


def run(args) -> int:
    sp, source = args.sp.resolve(), args.source.resolve()
    mode, template, parallel = args.mode, args.cmd, max(1, args.parallel)
    timeout = getattr(args, "timeout", None) or TIMEOUT
    proj = project_of(source)
    props = proj / "家具"
    props.mkdir(parents=True, exist_ok=True)
    started = datetime.now()
    rd = sp / ".ai" / f"{started:%Y%m%d-%H%M%S}"
    rd.mkdir(parents=True, exist_ok=True)
    prefix = prefix_of(sp.name)
    summary: dict = {"mode": mode, "started": started.isoformat(timespec="seconds"), "finished": None, "ok": False, "tasks": [], "build_ok": None, "items": None, "compare": None, "error": None}

    def finish(error: str | None = None) -> int:
        summary["finished"] = datetime.now().isoformat(timespec="seconds")
        summary["error"] = error
        summary["ok"] = error is None and bool(summary["build_ok"]) and all(t["ok"] for t in summary["tasks"])
        (rd / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
        if error is None and not summary["ok"]:
            error = "有任務或建模失敗，看 summary.json"
        if error:
            say(f"失敗：{error}")
            return 1
        say(f"\n完成。回報：{rd.relative_to(sp)}/summary.json")
        return 0

    steps = Steps(6 if mode == "notes" else 5)
    say(f"AI 重建（{'新空間' if mode == 'new' else '處理回報'}）：{sp.name}，參考 {source.name}，同時 {parallel} 個 agent")

    steps.start(1, "準備")
    if mode == "new" and not (sp / "ref" / "layout.pkl").exists():
        sp.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(py("prep.py", source, sp))
        if r.returncode:
            return finish(f"準備 ref/ 失敗（結束碼 {r.returncode}）")
        steps.end()
    else:
        steps.end("沿用")

    steps.start(2, "規劃")
    common = {"repo": str(REPO), "seg": str(source), "sp": str(sp), "props": str(props), "prefix": prefix}
    brief = (
        f"新空間「{sp.name}」：{sp}/instances.json 還不存在，從掃描重建。"
        if mode == "new"
        else f"處理回報：使用者在遊戲版「{sp.name}」插了旗，用 notes.py 列出來，照規劃.md 的「處理回報」做。"
    )
    plan_task = rd / "plan.task.json"
    plan_task.write_text(json.dumps({**common, "role": "plan", "code": "plan", "brief": brief, "report": str(rd / "plan.md")}, ensure_ascii=False, indent=2))
    code = run_agent(template, f"讀 agent/規劃.md 照做，任務檔：{plan_task}", REPO, rd / "plan.log", timeout)
    if code:
        return finish(f"規劃 agent 失敗（結束碼 {code}），看 {rd.name}/plan.log")
    tasks, why = check_tasks(rd / "tasks.json")
    if tasks is None:
        return finish(why)
    steps.end(f"{len(tasks)} 份任務")

    steps.start(3, "分工")
    n = len(tasks)
    say(f"分工 0/{n}")

    def work(t: dict) -> dict:
        tf = rd / f"{t['code']}.task.json"
        report = rd / f"{t['code']}.md"
        tf.write_text(json.dumps({**t, **common, "report": str(report)}, ensure_ascii=False, indent=2))
        rc = run_agent(template, f"讀 agent/{ROLE_DOC[t['role']]}.md 照做，任務檔：{tf}", REPO, rd / f"{t['code']}.log", timeout)
        return {"code": t["code"], "role": t["role"], "brief": t["brief"], "ok": rc == 0, "exit_code": rc, "report": str(report.relative_to(sp)), "log": str((rd / f"{t['code']}.log").relative_to(sp)), "notes": t.get("notes") or []}

    results: dict[str, dict] = {}
    with cf.ThreadPoolExecutor(max_workers=min(parallel, n)) as ex:
        futs = [ex.submit(work, t) for t in tasks]
        for k, f in enumerate(cf.as_completed(futs), 1):
            r = f.result()
            results[r["code"]] = r
            say(f"分工 {k}/{n}" + ("" if r["ok"] else f"（{r['code']} 失敗，結束碼 {r['exit_code']}）"))
    ordered = [results[t["code"]] for t in tasks]
    summary["tasks"] = [{k: v for k, v in r.items() if k != "notes"} for r in ordered]
    bad = [r["code"] for r in ordered if not r["ok"]]
    steps.end(f"{n - len(bad)}/{n} 成功" + (f"，失敗：{', '.join(bad)}" if bad else ""))

    steps.start(4, "建模")
    r = subprocess.run(build_cmd(source, sp), cwd=REPO)
    summary["build_ok"] = r.returncode == 0
    summary["items"] = items_of(sp) if summary["build_ok"] else None
    if r.returncode:
        say(f"警告：建模失敗（結束碼 {r.returncode}）")
    steps.end()

    steps.start(5, "對照圖")
    if summary["build_ok"]:
        out = rd / "compare.jpg"
        cmd = py("compare.py", source, sp / "模型", out)
        if (source / "場景.json").exists():  # 合併場景要指定拿哪一段的錄影
            cmd += ["--seg", json.loads((source / "場景.json").read_text())["segments"][0]]
        r = subprocess.run(cmd, cwd=REPO)
        if r.returncode == 0 and out.exists():
            summary["compare"] = str(out.relative_to(sp))
        else:
            say(f"警告：對照圖失敗（結束碼 {r.returncode}）")
        steps.end()
    else:
        steps.end("建模失敗，略過")

    if mode == "notes":
        steps.start(6, "回報標記")
        marked = 0
        for r in ordered:
            for nid in r["notes"] if r["ok"] and isinstance(r["notes"], list) else []:
                text = first_paragraph(rd / f"{r['code']}.md") or f"（{r['code']} 沒有寫回報）"
                rc = subprocess.run(py("notes.py", sp, "fixed", nid, text), cwd=REPO).returncode
                if rc:
                    say(f"警告：回報 #{nid} 標記失敗（結束碼 {rc}）")
                else:
                    marked += 1
        steps.end(f"標了 {marked} 則")
    return finish()


def add_parser(sub) -> None:
    a = sub.add_parser("ai", help="一輪 AI 重建：規劃 → 分工 → 建模 → 對照圖（agent 指令由 --cmd 給）")
    a.add_argument("sp", type=Path, help="遊戲版空間資料夾")
    a.add_argument("--source", type=Path, required=True, help="段或場景資料夾（掃描當參考）")
    a.add_argument("--mode", choices=["new", "notes"], default="new")
    a.add_argument("--cmd", required=True, help="agent 指令範本，{prompt} 換成一句話")
    a.add_argument("--parallel", type=int, default=3)
    a.add_argument("--timeout", type=float, default=None, help="單一 agent 逾時秒數（預設 2700）")
    a.set_defaults(run=run)

