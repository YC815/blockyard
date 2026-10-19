import { execFileSync } from 'node:child_process';
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterAll, afterEach, beforeEach, describe, expect, it } from 'vitest';
import { type Job, JobRunner, parseLog, validName } from '../jobs';
import { inspectZip, programFiles, zipEntries } from '../projects';

describe('parseLog', () => {
  it('reads total, current step, sub progress and tail', () => {
    const text = [
      '來源 /x（10 幀）→ 場景 a',
      '總步驟 5',
      '',
      '== 1 轉檔（30 fps 抽成 15 fps）（08:37 開始）',
      '-- 1 轉檔（30 fps 抽成 15 fps）：127 秒，記憶體高峰 430 MB',
      '',
      '== 4 匯出網格（08:45 開始）',
      '\x1b[0m[ INFO] something\x1b[0m\r',
      'Processed camera 1/3296: 17609 occluded\rProcessed camera 2/3296: 1 occluded\r',
      'Textured 120/3296',
    ].join('\n');
    const info = parseLog(text, 3);
    expect(info.total).toBe(5);
    expect(info.step).toBe(4);
    expect(info.stepName).toBe('匯出網格');
    expect(info.stepsDone).toBe(1);
    expect(info.sub).toEqual({ label: 'Textured', n: 120, of: 3296 });
    expect(info.done).toBe(false);
    expect(info.failure).toBeNull();
    expect(info.tail).toEqual(['Processed camera 1/3296: 17609 occluded', 'Processed camera 2/3296: 1 occluded', 'Textured 120/3296']);
  });

  it('keeps fullwidth parentheses that belong to the step name', () => {
    expect(parseLog('== 1 轉檔（30 fps 抽成 15 fps）（08:37 開始）').stepName).toBe('轉檔（30 fps 抽成 15 fps）');
  });

  it('resets sub progress when the next step starts', () => {
    expect(parseLog('== 4 匯出網格（08:45 開始）\nTextured 3/3\n-- 4 匯出網格：1 秒\n== 5 build（08:55 開始）').sub).toBeNull();
  });

  it('detects success only when the last line starts with 完成。', () => {
    expect(parseLog('完成：3296 幀\n').done).toBe(false);
    expect(parseLog('總步驟 1\n完成。看結果：…\n\n').done).toBe(true);
  });

  it('reads the failure line and the existing-output paths', () => {
    expect(parseLog('== 2 寫成 RTAB-Map 資料庫（08:39 開始）\n失敗：2 寫成 RTAB-Map 資料庫（結束碼 1）\n').failure).toBe(
      '2 寫成 RTAB-Map 資料庫（結束碼 1）',
    );
    const info = parseLog("場景 跨域 的輸出已經存在，要重做先刪掉：\n  rm -rf '/r/data/db/跨域.db' '/r/data/build/跨域'\n");
    expect(info.existing).toEqual(['/r/data/db/跨域.db', '/r/data/build/跨域']);
  });

  it('treats reused steps like finished steps', () => {
    const info = parseLog('總步驟 5\n== 1 轉檔（沿用）\n-- 1 轉檔：沿用 /r/data/db/a.db\n== 2 寫成 RTAB-Map 資料庫（沿用）\n');
    expect([info.step, info.stepName, info.stepsDone]).toEqual([2, '寫成 RTAB-Map 資料庫', 1]);
  });

  it('collects 警告 lines (once each) and info notes', () => {
    const info = parseLog(
      [
        '== 3 重算軌跡（08:43 開始）',
        '關鍵幀 412 個（錄影 219 秒，每秒 1.9 個）',
        '警告：第 105–154 秒（50 個關鍵幀）跟丟後沒有接回來，模型那一塊會缺，要補掃',
        '補了 12 條重力連線',
        '軌跡和 IMU 重力的偏差：平均 1.2°，最大 3.4°',
        '警告：第 105–154 秒（50 個關鍵幀）跟丟後沒有接回來，模型那一塊會缺，要補掃',
        '警告：軌跡轉歪了，第 0–31 秒',
        '完成。',
      ].join('\n'),
    );
    expect(info.warnings).toEqual(['第 105–154 秒（50 個關鍵幀）跟丟後沒有接回來，模型那一塊會缺，要補掃', '軌跡轉歪了，第 0–31 秒']);
    expect(info.notes).toEqual(['關鍵幀 412 個（錄影 219 秒，每秒 1.9 個）', '補了 12 條重力連線', '軌跡和 IMU 重力的偏差：平均 1.2°，最大 3.4°']);
    expect(info.done).toBe(true);
  });

  it('handles an old log without 總步驟', () => {
    const info = parseLog('== 1 轉檔（08:37 開始）\n');
    expect(info.total).toBeNull();
    expect(info.step).toBe(1);
  });
});

describe('validName', () => {
  it('accepts the names used so far', () => {
    for (const n of ['跨域', '跨域-hq2', 'tum-office', 'a_b.c', '學校']) expect(validName(n)).toBe(true);
  });
  it('rejects anything that could escape a path, a quote or look like an option', () => {
    for (const n of ['', '.x', '-x', '../x', 'a..b', 'a/b', 'a\\b', "a'b", 'a b', 'a"b', 'a,b', 'a;b', 'x'.repeat(65)]) expect(validName(n)).toBe(false);
  });
});

// 假的 build-raw.sh／merge-scenes.sh：照合約（docs/資料結構.md）印輸出，幾秒內跑完，不碰真的資料。
// 段資料夾名決定行為：bad-* 失敗、slow-* 睡很久（測排隊、停止、重啟）、warn-* 印警告，其他成功並做出 預覽/ 或 模型/。
const FAKE_BUILD = `#!/usr/bin/env bash
set -euo pipefail
PREVIEW=0
if [[ "$1" == "--preview" ]]; then PREVIEW=1; shift; fi
SEG="$(cd "$1" && pwd)"
NAME="$(basename "$SEG")"
OUT="$SEG/模型"
if [[ $PREVIEW -eq 1 ]]; then OUT="$SEG/預覽"; fi
echo "args $* preview=$PREVIEW"
if [[ -e "$OUT" ]]; then
  echo "段 \${NAME} 的輸出已經存在，要重做先刪掉：" >&2
  echo "  rm -rf '$OUT'" >&2
  exit 1
fi
echo "總步驟 2"
if [[ -e "$SEG/map.db" ]]; then
  echo "== 1 轉檔（沿用）"
  echo "-- 1 轉檔：沿用 $SEG/map.db"
else
echo "== 1 轉檔（12:00 開始）"
case "$NAME" in
  bad-*) echo "失敗：1 轉檔（結束碼 3）" >&2; exit 3 ;;
  slow-*) sleep 30 ;;
esac
echo "-- 1 轉檔：0 秒"
if [[ $PREVIEW -eq 0 ]]; then touch "$SEG/map.db"; fi
fi
echo "== 2 融合網格（12:00 開始）"
printf 'Textured 5/10\\r'
mkdir -p "$OUT" && echo '{}' > "$OUT/scene.json"
case "$NAME" in
  warn-*) echo "關鍵幀 40 個（錄影 20 秒）"; echo "警告：第 5–9 秒（4 個關鍵幀）跟丟後沒有接回來，模型那一塊會缺，要補掃" ;;
esac
echo "-- 2 融合網格：0 秒"
echo "完成。"
`;
const FAKE_MERGE = `#!/usr/bin/env bash
set -euo pipefail
PROJ="$(cd "$1" && pwd)"
NAME="$2"
shift 2
echo "合併 $* → 場景 \${NAME}（\${PROJ}）"
echo "總步驟 1"
echo "== 1 對齊並融合（12:00 開始）"
mkdir -p "$PROJ/場景/$NAME/模型" && echo '{}' > "$PROJ/場景/$NAME/模型/scene.json"
echo "-- 1 對齊並融合：0 秒"
echo "完成。"
`;

const HELPERS = path.resolve(import.meta.dirname, '../scripts');
const tmps: string[] = [];
afterAll(() => {
  for (const t of tmps) rmSync(t, { recursive: true, force: true });
});

function put(file: string, body = ''): void {
  mkdirSync(path.dirname(file), { recursive: true });
  writeFileSync(file, body);
}

/** 假的 repo：scripts/、一點程式（含不該被打包的 .venv、node_modules…），與專案 P 的幾段錄影 */
function makeRoot(segments = ['rec', 'bad-1', 'slow-1', 'slow-2', 'warn-1', 'after', 'dup', 'q', 'a', 'b'], name = 'repo'): string {
  const root = path.join(mkdtempSync(path.join(os.tmpdir(), 'jobs-')), name);
  tmps.push(path.dirname(root));
  put(path.join(root, 'scripts/build-raw.sh'), FAKE_BUILD);
  put(path.join(root, 'scripts/merge-scenes.sh'), FAKE_MERGE);
  chmodSync(path.join(root, 'scripts/build-raw.sh'), 0o755);
  for (const f of ['README.md', '開始.command', 'scan/src/scan/cli.py', 'viewer/src/main.ts', 'viewer/package.json']) put(path.join(root, f), `// ${f}\n`);
  for (const f of ['scan/.venv/lib/x.py', 'viewer/node_modules/pkg/index.js', 'viewer/dist/a.js', 'scan/src/scan/__pycache__/cli.pyc', '.git/HEAD', 'data/raw/old/x', 'Log/a.log', '.DS_Store']) {
    put(path.join(root, f), 'x');
  }
  const proj = path.join(root, 'data/projects/P');
  put(path.join(proj, 'project.json'), JSON.stringify({ name: 'P', created: '2026-10-19T12:00:00', note: '' }));
  for (const s of segments) {
    put(path.join(proj, '段', s, 'raw/frames.csv'), 'header\n');
    put(path.join(proj, '段', s, 'raw/meta.json'), JSON.stringify({ name: `${s}-01`, summary: { frames: 10, seconds: 120 } }));
  }
  return root;
}

const runnerFor = (root: string, pollMs?: number) => new JobRunner({ root, caffeinate: false, helperDir: HELPERS, pollMs });

async function waitFor<T>(fn: () => T | null | undefined | false, ms = 8000): Promise<T> {
  const end = Date.now() + ms;
  for (;;) {
    const v = fn();
    if (v) return v;
    if (Date.now() > end) throw new Error('等太久');
    await new Promise((r) => setTimeout(r, 50));
  }
}

function pidAlive(pid: number): boolean {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

const zipList = (zip: string) => zipEntries(zip).map((e) => e.normalize('NFC'));

describe('JobRunner', () => {
  let root: string;
  let proj: string;
  let runner: JobRunner;
  const extra: JobRunner[] = [];
  const statusOf = (r: JobRunner, id: string) => r.get(id)?.status;
  const finished = (r: JobRunner, id: string) => {
    const j = r.get(id);
    return j && j.status !== 'queued' && j.status !== 'running' ? j : null;
  };
  const seg = (s: string, ...rest: string[]) => path.join(proj, '段', s, ...rest);

  beforeEach(() => {
    root = makeRoot();
    proj = path.join(root, 'data/projects/P');
    runner = runnerFor(root, 50);
    runner.start();
  });
  afterEach(() => {
    // 留下來的 slow 工作要砍掉，不然會在背景睡 30 秒
    for (const j of runner.list()) if (j.status === 'running') runner.cancel(j.id);
    runner.stop();
    for (const r of extra.splice(0)) r.stop();
  });

  it('runs a build job on a segment folder and keeps its record in <專案>/工作紀錄', async () => {
    const job = runner.enqueue({ kind: 'build', project: 'P', segment: 'rec' });
    const done = await waitFor(() => finished(runner, job.id));
    expect([done.status, done.exitCode]).toEqual(['done', 0]);
    expect(runner.readLog(done)).toContain('args data/projects/P/段/rec preview=0');
    const log = runner.logInfo(done)!;
    expect([log.total, log.stepsDone, log.done]).toEqual([2, 2, true]);
    expect(existsSync(seg('rec', '模型/scene.json'))).toBe(true);
    expect(existsSync(path.join(proj, '工作紀錄', `${job.id}.json`))).toBe(true);
    expect(readFileSync(path.join(proj, '工作紀錄', `${job.id}.log`), 'utf8')).toContain('完成。');
    expect(existsSync(path.join(root, 'data/build-sources.json'))).toBe(false);
  });

  it('runs a preview with --preview; preview and model of the same segment are different outputs', async () => {
    const pre = runner.enqueue({ kind: 'preview', project: 'P', segment: 'rec' });
    expect((await waitFor(() => finished(runner, pre.id))).status).toBe('done');
    expect(runner.readLog(pre)).toContain('args data/projects/P/段/rec preview=1');
    expect(existsSync(seg('rec', '預覽/scene.json'))).toBe(true);
    runner.stop();
    const r = runnerFor(root);
    r.enqueue({ kind: 'preview', project: 'P', segment: 'a' });
    expect(() => r.enqueue({ kind: 'build', project: 'P', segment: 'a' })).not.toThrow();
    expect(() => r.enqueue({ kind: 'preview', project: 'P', segment: 'a' })).toThrow('P/段/a/預覽 已經有工作');
  });

  it('redo of a preview deletes that segment’s 預覽/ only', async () => {
    put(seg('q', '預覽/old'), 'old');
    put(seg('q', '模型/scene.json'), 'formal');
    const job = runner.enqueue({ kind: 'preview', project: 'P', segment: 'q' });
    const failed = await waitFor(() => finished(runner, job.id));
    expect(runner.logInfo(failed)!.existing).toEqual([seg('q', '預覽')]);
    const again = runner.redo(job.id);
    expect((await waitFor(() => finished(runner, again.id))).status).toBe('done');
    expect(readFileSync(seg('q', '模型/scene.json'), 'utf8')).toBe('formal');
    expect(existsSync(seg('q', '預覽/old'))).toBe(false);
  });

  it('runs a merge with the project folder, scene name and segments in order', async () => {
    const job = runner.enqueue({ kind: 'merge', project: 'P', name: 'm', segments: ['b', 'a'] });
    const done = await waitFor(() => finished(runner, job.id));
    expect(done.status).toBe('done');
    expect(runner.readLog(done)).toContain('合併 b a → 場景 m');
    expect(existsSync(path.join(proj, '場景/m/模型/scene.json'))).toBe(true);
  });

  it('runs one job at a time across projects and starts the next after cancel', async () => {
    const other = path.join(root, 'data/projects/Q/段/x/raw');
    put(path.join(other, 'frames.csv'), 'h\n');
    const slow = runner.enqueue({ kind: 'build', project: 'P', segment: 'slow-1' });
    const next = runner.enqueue({ kind: 'build', project: 'Q', segment: 'x' });
    await waitFor(() => statusOf(runner, slow.id) === 'running');
    await new Promise((r) => setTimeout(r, 200));
    expect(statusOf(runner, next.id)).toBe('queued');
    const pid = runner.get(slow.id)!.pid!;
    runner.cancel(slow.id);
    expect(statusOf(runner, slow.id)).toBe('canceled');
    await waitFor(() => !pidAlive(pid)); // 整個行程群組都砍掉了
    expect((await waitFor(() => finished(runner, next.id))).status).toBe('done');
    expect(existsSync(path.join(root, 'data/projects/Q/工作紀錄', `${next.id}.json`))).toBe(true);
  });

  it('a job that prints 警告 still succeeds and keeps the warnings', async () => {
    const job = runner.enqueue({ kind: 'build', project: 'P', segment: 'warn-1' });
    const done = await waitFor(() => finished(runner, job.id));
    expect(done.status).toBe('done');
    const log = runner.logInfo(done)!;
    expect(log.warnings).toEqual(['第 5–9 秒（4 個關鍵幀）跟丟後沒有接回來，模型那一塊會缺，要補掃']);
    expect(log.notes).toEqual(['關鍵幀 40 個（錄影 20 秒）']);
  });

  it('marks a failing job as failed with the reason', async () => {
    const job = runner.enqueue({ kind: 'build', project: 'P', segment: 'bad-1' });
    const done = await waitFor(() => finished(runner, job.id));
    expect([done.status, done.exitCode]).toEqual(['failed', 3]);
    expect(runner.logInfo(done)!.failure).toBe('1 轉檔（結束碼 3）');
  });

  it('refuses redo when the log names a path that is not this job’s output', async () => {
    const job = runner.enqueue({ kind: 'build', project: 'P', segment: 'bad-1' });
    const done = await waitFor(() => finished(runner, job.id));
    expect(() => runner.redo(job.id)).toThrow('不是因為輸出已經存在');
    writeFileSync(path.join(proj, '工作紀錄', `${done.id}.log`), `輸出已經存在，要重做先刪掉：\n  rm -rf '${seg('rec', 'raw')}'\n`);
    expect(() => runner.redo(job.id)).toThrow('不認得的路徑');
    expect(existsSync(seg('rec', 'raw/frames.csv'))).toBe(true);
  });

  it('after a restart: reads every project’s 工作紀錄; dead process = interrupted, exit file = finished', () => {
    runner.stop();
    const jobsDir = path.join(proj, '工作紀錄');
    mkdirSync(jobsDir, { recursive: true });
    const base: Job = { id: '', kind: 'build', project: 'P', segment: 'rec', status: 'running', created: '', pid: 2 ** 22 + 7 };
    writeFileSync(path.join(jobsDir, 'a.json'), JSON.stringify({ ...base, id: 'a' }));
    writeFileSync(path.join(jobsDir, 'b.json'), JSON.stringify({ ...base, id: 'b' }));
    writeFileSync(path.join(jobsDir, 'b.exit'), '0\n');
    const fresh = runnerFor(root);
    expect(fresh.get('a')!.status).toBe('interrupted');
    expect(fresh.get('b')!.status).toBe('done');
  });

  it('keeps a running job when the server restarts (job runs detached)', async () => {
    const job = runner.enqueue({ kind: 'build', project: 'P', segment: 'slow-2' });
    await waitFor(() => statusOf(runner, job.id) === 'running');
    runner.stop();
    const fresh = runnerFor(root, 50);
    extra.push(fresh);
    expect(fresh.get(job.id)!.status).toBe('running');
    fresh.cancel(job.id);
  });
});

describe('pack and import', () => {
  /** 專案 P：rec 有預覽、模型、map.db、work/，還有一個合併場景 S 與一筆工作紀錄 */
  function builtRoot(name = 'repo'): string {
    const root = makeRoot(['rec', 'b'], name);
    const proj = path.join(root, 'data/projects/P');
    put(path.join(proj, '段/rec/預覽/scene.json'), 'remote-preview');
    put(path.join(proj, '段/rec/模型/scene.json'), 'remote-model');
    put(path.join(proj, '段/rec/map.db'), 'remote-db');
    put(path.join(proj, '段/rec/段.json'), '{}');
    put(path.join(proj, '段/rec/work/raw.db'), 'w');
    put(path.join(proj, '場景/S/場景.json'), JSON.stringify({ segments: ['rec', 'b'] }));
    put(path.join(proj, '場景/S/模型/scene.json'), 'remote-scene');
    put(path.join(proj, '工作紀錄/old.json'), JSON.stringify({ id: 'old', kind: 'build', project: 'P', segment: 'rec', status: 'queued', created: '' }));
    return root;
  }

  async function run(r: JobRunner, spec: Parameters<JobRunner['enqueue']>[0]): Promise<Job> {
    const job = r.enqueue(spec);
    r.tick();
    const end = await waitFor(() => {
      const j = r.get(job.id);
      return j && j.status !== 'queued' && j.status !== 'running' ? j : null;
    });
    return end;
  }

  /** 只跑指定的工作：把 builtRoot 裡排隊中的假紀錄先取消掉 */
  function quiet(root: string): JobRunner {
    const r = runnerFor(root);
    for (const j of r.list()) if (j.status === 'queued') r.cancel(j.id);
    return r;
  }

  it('packs models only: no raw, work, map.db or 工作紀錄; top folder is the project', async () => {
    const root = builtRoot();
    const r = quiet(root);
    const out = r.packOut('P', 'models');
    const job = await run(r, { kind: 'pack', project: 'P', pack: { mode: 'models', out, bytes: 1 } });
    expect(job.status).toBe('done');
    expect(r.logInfo(job)!.done).toBe(true);
    expect(path.basename(out)).toMatch(/^P-\d{8}-\d{4}\.zip$/);
    const names = zipList(out);
    expect(names).toContain('P/project.json');
    expect(names).toContain('P/段/rec/模型/scene.json');
    expect(names).toContain('P/段/rec/預覽/scene.json');
    expect(names).toContain('P/段/rec/段.json');
    expect(names).toContain('P/場景/S/模型/scene.json');
    expect(names.some((n) => n.includes('/raw/') || n.includes('/work/') || n.endsWith('map.db') || n.includes('工作紀錄'))).toBe(false);
    expect(names.every((n) => n.startsWith('P/'))).toBe(true);
    expect(existsSync(out.replace(/\.zip$/, '.partial.zip'))).toBe(false);
  });

  it('packs everything (raw included) except its own running record', async () => {
    const root = builtRoot();
    const r = quiet(root);
    const out = r.packOut('P', 'all');
    const job = await run(r, { kind: 'pack', project: 'P', pack: { mode: 'all', out, bytes: 1 } });
    expect(job.status).toBe('done');
    const names = zipList(out);
    for (const n of ['P/段/rec/raw/frames.csv', 'P/段/rec/map.db', 'P/段/rec/work/raw.db', 'P/工作紀錄/old.json']) expect(names).toContain(n);
    expect(names.some((n) => n.includes(job.id))).toBe(false);
  });

  it('packs for another Mac: program + raw + readme, no .venv / node_modules / dist / models', async () => {
    const root = builtRoot();
    const r = quiet(root);
    const out = r.packOut('P', 'remote');
    const job = await run(r, { kind: 'pack', project: 'P', pack: { mode: 'remote', out, bytes: 1 } });
    expect(job.status).toBe('done');
    const names = zipList(out);
    const top = 'repo-P/';
    expect(names.every((n) => n.startsWith(top))).toBe(true);
    for (const f of ['README.md', '開始.command', 'scan/src/scan/cli.py', 'viewer/src/main.ts', 'scripts/build-raw.sh', '給處理的人看.txt']) expect(names).toContain(top + f);
    for (const f of ['data/projects/.current', 'data/projects/P/project.json', 'data/projects/P/段/rec/raw/frames.csv', 'data/projects/P/段/b/raw/meta.json']) expect(names).toContain(top + f);
    const bad = ['.venv', 'node_modules', 'viewer/dist', '__pycache__', '.git/', 'Log/', 'data/raw', '模型', '預覽', 'map.db', '/work/', '工作紀錄', '場景', '.DS_Store', '段.json'];
    for (const b of bad) expect(names.filter((n) => n.includes(b))).toEqual([]);
    expect(programFiles(root)).not.toContain('scan/.venv/lib/x.py');
    // 說明檔與 .current 的內容
    const x = path.join(path.dirname(root), 'x');
    execFileSync('unzip', ['-q', out, '-d', x]);
    const readme = readFileSync(path.join(x, top, '給處理的人看.txt'), 'utf8');
    for (const s of ['brew install uv pnpm node', 'bash scripts/fetch-deps.sh --rtabmap-only', '開始.command', '全部生成', '傳回成品', '2.5 倍', '5.5 GB', '2 段']) expect(readme).toContain(s);
    expect(readFileSync(path.join(x, top, 'data/projects/.current'), 'utf8').trim()).toBe('P');
    expect(readFileSync(path.join(x, top, 'scan/src/scan/cli.py'), 'utf8')).toBe('// scan/src/scan/cli.py\n'); // 捷徑被跟過去，存的是真的檔案
    expect(existsSync(path.join(r.exportsDir, `.staging-${job.id}`))).toBe(false); // 暫存的捷徑資料夾刪掉了
    // 這種 zip 也認得出來（專案在 repo-P/data/projects/ 底下）
    const other = makeRoot([], 'home');
    const info = inspectZip(path.join(other, 'data/projects'), out);
    expect([info.project, info.prefix, info.kind, info.fresh, info.segments]).toEqual(['P', 'repo-P/data/projects/', 'all', false, ['b', 'rec']]); // home 也有 P
  });

  it('imports a project that does not exist yet (without the other machine’s 工作紀錄)', async () => {
    const src = builtRoot();
    const sr = quiet(src);
    const out = sr.packOut('P', 'all');
    expect((await run(sr, { kind: 'pack', project: 'P', pack: { mode: 'all', out, bytes: 1 } })).status).toBe('done');

    const home = makeRoot([], 'home');
    rmSync(path.join(home, 'data/projects/P'), { recursive: true });
    const r = runnerFor(home);
    const info = inspectZip(r.projectsDir, out);
    expect([info.project, info.prefix, info.kind, info.fresh]).toEqual(['P', '', 'all', true]);
    const job = await run(r, { kind: 'import', project: 'P', import: { ...info, overwrite: [] } });
    expect(job.status).toBe('done');
    expect(existsSync(path.join(r.globalJobsDir, `${job.id}.json`))).toBe(true);
    const p = path.join(home, 'data/projects/P');
    expect(readFileSync(path.join(p, '段/rec/模型/scene.json'), 'utf8')).toBe('remote-model');
    expect(existsSync(path.join(p, '段/rec/raw/frames.csv'))).toBe(true);
    expect(existsSync(path.join(p, '工作紀錄'))).toBe(false);
    expect(r.readLog(job)).toContain('搬入：段/rec');
    expect(readdirSync(path.join(home, 'data/projects')).filter((n) => n.startsWith('.import-'))).toEqual([]);
  });

  it('packs results: like models-only plus each segment map.db', async () => {
    const r = quiet(builtRoot());
    const out = r.packOut('P', 'results');
    expect((await run(r, { kind: 'pack', project: 'P', pack: { mode: 'results', out, bytes: 1 } })).status).toBe('done');
    const names = zipList(out);
    expect(names).toContain('P/段/rec/模型/scene.json');
    expect(names).toContain('P/段/rec/map.db');
    expect(names.some((n) => n.includes('/raw/') || n.includes('/work/') || n.includes('工作紀錄'))).toBe(false);
  });

  it('merges into an existing project: adds what is missing, asks about conflicts, keeps local raw', async () => {
    const src = builtRoot();
    put(path.join(src, 'data/projects/P/段/new/模型/scene.json'), 'new-model');
    put(path.join(src, 'data/projects/P/場景/T/模型/scene.json'), 'remote-T');
    const sr = quiet(src);
    const out = sr.packOut('P', 'models');
    expect((await run(sr, { kind: 'pack', project: 'P', pack: { mode: 'models', out, bytes: 1 } })).status).toBe('done');

    const home = makeRoot(['rec', 'b'], 'home');
    const p = path.join(home, 'data/projects/P');
    put(path.join(p, '段/rec/模型/scene.json'), 'local-model');
    put(path.join(p, '段/rec/map.db'), 'local-db'); // zip（只帶模型）裡沒有 map.db，不算衝突
    put(path.join(p, '場景/S/模型/scene.json'), 'local-scene');
    const r = runnerFor(home);
    const info = inspectZip(r.projectsDir, out);
    expect(info.fresh).toBe(false);
    expect(info.kind).toBe('models');
    expect(info.adds.sort()).toEqual(['場景/T', '段/new', '段/rec/段.json', '段/rec/預覽'].sort());
    expect(info.conflicts.sort()).toEqual(['場景/S', '段/rec/模型'].sort());
    expect(info.skips).toEqual([]);

    const job = await run(r, { kind: 'import', project: 'P', import: { ...info, overwrite: ['場景/S'] } });
    expect(job.status).toBe('done');
    expect(readFileSync(path.join(p, '段/rec/模型/scene.json'), 'utf8')).toBe('local-model'); // 保留本地
    expect(readFileSync(path.join(p, '場景/S/模型/scene.json'), 'utf8')).toBe('remote-scene'); // 用匯入的覆蓋
    expect(readFileSync(path.join(p, '段/rec/預覽/scene.json'), 'utf8')).toBe('remote-preview');
    expect(readFileSync(path.join(p, '段/new/模型/scene.json'), 'utf8')).toBe('new-model');
    expect(readFileSync(path.join(p, '場景/T/模型/scene.json'), 'utf8')).toBe('remote-T');
    expect(readFileSync(path.join(p, '段/rec/map.db'), 'utf8')).toBe('local-db');
    expect(existsSync(path.join(p, '段/rec/raw/frames.csv'))).toBe(true);
    const log = r.readLog(job)!;
    for (const s of ['搬入：段/new', '搬入：段/rec/預覽', '保留本地：段/rec/模型', '覆蓋：場景/S']) expect(log).toContain(s);
    expect(readdirSync(path.join(home, 'data/projects')).filter((n) => n.startsWith('.import-'))).toEqual([]);

    // 連原始錄影的 zip：本地已有的 raw/ 沿用本地，不問
    const out2 = sr.packOut('P', 'all');
    expect((await run(sr, { kind: 'pack', project: 'P', pack: { mode: 'all', out: out2, bytes: 1 } })).status).toBe('done');
    const info2 = inspectZip(r.projectsDir, out2);
    expect(info2.skips.sort()).toEqual(['段/b/raw', '段/rec/raw']);
    expect(info2.conflicts).toContain('段/rec/map.db');
  });

  it('a failed import changes nothing and leaves no temp folder', async () => {
    const home = makeRoot(['rec'], 'home');
    const r = runnerFor(home);
    const broken = path.join(path.dirname(home), 'broken.zip');
    writeFileSync(broken, 'not a zip');
    const plan = { zip: broken, bytes: 9, project: 'P', prefix: '', kind: 'models' as const, fresh: false, segments: ['rec'], scenes: [], adds: ['段/rec/模型'], conflicts: [], skips: [], overwrite: [] };
    const job = await run(r, { kind: 'import', project: 'P', import: plan });
    expect(job.status).toBe('failed');
    expect(r.logInfo(job)!.failure).toContain('解壓縮');
    expect(existsSync(path.join(home, 'data/projects/P/段/rec/模型'))).toBe(false);
    expect(readdirSync(path.join(home, 'data/projects')).filter((n) => n.startsWith('.import-'))).toEqual([]);
  });
});
