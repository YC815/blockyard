import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import type { AddressInfo } from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { apiHandler, type State } from '../api-middleware';
import { JobRunner } from '../jobs';

// 暫存的 repo 根（scripts/、scan/ 接到真的）＋專案「學校」：段「教室-01」有正式模型、遊戲版「教室」只有 ref/、遊戲版「合併」有 modules。
const realRoot = path.resolve(__dirname, '../..');
const root = mkdtempSync(path.join(os.tmpdir(), 'ai-'));
const projects = path.join(root, 'data/projects');
const write = (rel: string, body = '') => {
  const f = path.join(projects, rel);
  mkdirSync(path.dirname(f), { recursive: true });
  writeFileSync(f, body);
};
const SEG1 = '20261101-100000_教室-01';
const SEG2 = '20261102-100000_教室-02';
const SEG3 = '20261103-100000_教室-03'; // 沒有正式模型
const hasVenv = existsSync(path.join(realRoot, 'scan/.venv/bin/scan'));

for (const s of [SEG1, SEG2]) {
  write(`學校/段/${s}/raw/meta.json`, JSON.stringify({ name: s.replace(/^\d+-\d+_/, '') }));
  write(`學校/段/${s}/raw/frames.csv`, 'h\n');
  write(`學校/段/${s}/模型/scene.json`, '{}');
  write(`學校/段/${s}/map.db`, 'x');
}
write(`學校/段/${SEG3}/raw/meta.json`, JSON.stringify({ name: '教室-03' }));
write(`學校/段/${SEG3}/raw/frames.csv`, 'h\n');
write('學校/project.json', '{}');
write('.current', '學校\n');
write('學校/遊戲版/教室/ref/layout.pkl', 'x'); // 讓 prep 跳過
write('學校/遊戲版/合併/instances.json', JSON.stringify({ modules: [{ name: 'a' }] }));
write('學校/場景/合併/場景.json', JSON.stringify({ segments: [SEG1] }));
write('學校/遊戲版/合併/回報/notes.json', JSON.stringify({ notes: [{ status: 'open' }, { status: 'open' }, { status: 'fixed' }, { status: 'done' }] }));
write('學校/遊戲版/合併/.ai/20261104-100000/summary.json', JSON.stringify({ mode: 'notes', started: 'a', finished: '2026-11-04T10:30:00', ok: false, tasks: [], build_ok: false, items: null, compare: null, error: null }));
write('學校/遊戲版/合併/.ai/20261105-100000/summary.json', JSON.stringify({ mode: 'new', started: 'b', finished: '2026-11-05T10:30:00', ok: true, tasks: [{ code: 'x' }], build_ok: true, items: 9, compare: '遊戲版/合併/.ai/20261105-100000/compare.jpg', error: null }));
write('學校/遊戲版/合併/.ai/20261105-100000/compare.jpg', 'jpg');
write('學校/遊戲版/合併/.ai/20261106-100000/plan.log', 'x'); // 進行中：沒有 summary
writeFileSync(path.join(root, 'secret.json'), '{"secret":1}');

mkdirSync(path.join(root, 'data'), { recursive: true });
symlinkSync(path.join(realRoot, 'scripts'), path.join(root, 'scripts'));
symlinkSync(path.join(realRoot, 'scan'), path.join(root, 'scan'));

// 假 agent：規劃寫 tasks.json（一份 walls、一份 props、一份會失敗）；其他角色寫 report 與 parts
const agent = path.join(root, 'agent.py');
writeFileSync(
  agent,
  `import json, sys
from pathlib import Path
task = json.loads(Path(sys.argv[1].split("任務檔：")[1]).read_text())
here = Path(task["report"]).parent
if task["role"] == "plan":
    Path(task["sp"], "instances.json").write_text('{"frame": {"yaw_deg": 0}}')
    (here / "tasks.json").write_text(json.dumps([
        {"role": "walls", "code": "walls", "brief": "牆"},
        {"role": "props", "code": "desk", "brief": "桌", "notes": [1]},
        {"role": "props", "code": "bad", "brief": "壞"}]))
else:
    if task["code"] == "bad":
        sys.exit(5)
    Path(task["report"]).write_text("# r\\n\\n" + task["code"] + " 做好了\\n")
`,
);
chmodSync(agent, 0o755);

const runner = new JobRunner({ root, caffeinate: false, pollMs: 100 });
const server = createServer(apiHandler({ runner, watchQuietMs: 300 }));
let base = '';
beforeAll(async () => {
  await new Promise<void>((r) => server.listen(0, '127.0.0.1', r));
  base = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
});
afterAll(() => {
  runner.stop();
  server.close();
  rmSync(root, { recursive: true, force: true });
});

const get = (p: string) => fetch(base + p);
const post = (p: string, body: unknown = {}) => fetch(base + p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

describe('設定', () => {
  it('沒有檔案是預設，存了就讀得回來；格式不對回 400', async () => {
    expect(await (await get('/settings')).json()).toMatchObject({ ai: { preset: 'none', command: '', parallel: 3 } });
    expect((await post('/settings', { ai: { preset: 'codex', parallel: 2 } })).status).toBe(200);
    expect(JSON.parse(readFileSync(path.join(root, 'data/settings.json'), 'utf8'))).toEqual({ ai: { preset: 'codex', command: '', parallel: 2 } });
    expect(await (await get('/settings')).json()).toMatchObject({ ai: { preset: 'codex', parallel: 2 }, presets: { claude: expect.stringContaining('{prompt}') } });
    for (const ai of [{ preset: 'gpt' }, { preset: 'custom', command: ' ' }, { parallel: 0 }, { parallel: 'x' }]) expect((await post('/settings', { ai })).status).toBe(400);
  });

  it('/setup 多一項 AI', async () => {
    await post('/settings', { ai: { preset: 'none' } });
    const checks = (await (await get('/setup')).json()) as { id: string; ok: boolean; need: string; detail: string }[];
    expect(checks.find((c) => c.id === 'ai')).toMatchObject({ ok: false, need: 'AI 重建', detail: '還沒選' });
  });
});

describe('工作種類', () => {
  it('ai：沒選 AI 回 400；source 取同名空間有正式模型的最新一段，合併的用場景', async () => {
    await post('/settings', { ai: { preset: 'none' } });
    const r = await post('/jobs', { kind: 'ai', project: '學校', name: '教室', mode: 'new' });
    expect([r.status, (await r.json()).error]).toEqual([400, '先在設定選一個 AI']);
    await post('/settings', { ai: { preset: 'custom', command: `python3 ${agent} {prompt}`, parallel: 2 } });
    const a = await (await post('/jobs', { kind: 'ai', project: '學校', name: '教室', mode: 'new' })).json();
    expect(a).toMatchObject({ kind: 'ai', mode: 'new', source: `段/${SEG2}`, status: 'queued' });
    runner.cancel(a.id);
    const b = await (await post('/jobs', { kind: 'gamebuild', project: '學校', name: '合併' })).json();
    expect(b).toMatchObject({ kind: 'gamebuild', source: '場景/合併' });
    runner.cancel(b.id);
    expect((await post('/jobs', { kind: 'ai', project: '學校', name: '教室', mode: 'x' })).status).toBe(400);
    expect((await post('/jobs', { kind: 'ai', project: '學校', name: '教室', mode: 'notes' })).status).toBe(400); // 還沒有 instances.json
    expect((await post('/jobs', { kind: 'ai', project: '學校', name: '../x', mode: 'new' })).status).toBe(400);
    expect((await post('/jobs', { kind: 'ai', project: '學校', name: '沒有的空間', mode: 'new' })).status).toBe(400);
    expect((await post('/jobs', { kind: 'gamebuild', project: '學校', name: '教室' })).status).toBe(400); // 沒有 instances.json
    expect((await post('/jobs', { kind: 'roblox', project: '學校', name: '合併' })).status).toBe(400); // 還沒建好
  });

  it('roblox：模型建好了才排', async () => {
    write('學校/遊戲版/合併/模型/scene.glb', 'glb');
    const j = await (await post('/jobs', { kind: 'roblox', project: '學校', name: '合併' })).json();
    expect(j).toMatchObject({ kind: 'roblox', name: '合併' });
    runner.cancel(j.id);
  });

  it.runIf(hasVenv)('ai 從 API 排進去跑完規劃＋分工，建模失敗照實記在 summary', async () => {
    const queued = await (await post('/jobs', { kind: 'ai', project: '學校', name: '教室', mode: 'new' })).json();
    runner.start();
    let job = queued;
    for (let i = 0; i < 300 && !['done', 'failed', 'interrupted'].includes(job.status); i++) {
      await sleep(200);
      job = runner.get(queued.id)!;
    }
    runner.stop();
    expect(job.status).toBe('failed'); // 有任務失敗＋建模失敗
    const log = runner.readLog(job)!;
    expect(log).toContain('總步驟 5');
    expect(log).toContain('分工 3/3');
    const runs = (await (await get('/ai/runs?project=學校&name=教室')).json()) as { id: string; dir: string; ok: boolean; tasks: { code: string; ok: boolean }[]; build_ok: boolean }[];
    expect(runs).toHaveLength(1);
    expect(runs[0]).toMatchObject({ ok: false, build_ok: false });
    expect(runs[0].tasks.map((t) => [t.code, t.ok])).toEqual([['walls', true], ['desk', true], ['bad', false]]);
    const rep = await get(`/file?project=學校&p=${encodeURIComponent(`${runs[0].dir}/desk.md`)}`);
    expect(await rep.text()).toContain('desk 做好了');
  });
});

describe('其他 API', () => {
  it('runs 新到舊（含進行中的）；遊戲版帶 notes、ai、watching', async () => {
    const runs = (await (await get('/ai/runs?project=學校&name=合併')).json()) as { id: string; incomplete: boolean; ok: boolean | null }[];
    expect(runs.map((r) => [r.id, r.incomplete, r.ok])).toEqual([['20261106-100000', true, null], ['20261105-100000', false, true], ['20261104-100000', false, false]]);
    const g = ((await (await get('/state')).json()) as State).project!.games.find((x) => x.name === '合併')!;
    expect(g).toMatchObject({ notes: { open: 2, fixed: 1 }, ai: { lastRun: '2026-11-05T10:30:00', ok: true }, watching: false });
  });

  it('file：只給白名單副檔名、擋 .. 與絕對路徑與專案外', async () => {
    const ok = await get('/file?project=學校&p=' + encodeURIComponent('遊戲版/合併/.ai/20261105-100000/compare.jpg'));
    expect([ok.status, ok.headers.get('content-type')]).toEqual([200, 'image/jpeg']);
    for (const p of ['../../../secret.json', '/etc/passwd', '遊戲版/合併/../../../../secret.json', 'project.json.bak', '段/x/raw/frames.csv', '']) {
      expect((await get(`/file?project=學校&p=${encodeURIComponent(p)}`)).status, p).toBeGreaterThanOrEqual(400);
    }
    symlinkSync(path.join(root, 'secret.json'), path.join(projects, '學校/leak.json'));
    expect((await get('/file?project=學校&p=leak.json')).status).toBe(404);
    expect((await get('/file?project=沒有&p=project.json')).status).toBe(400);
  });

  it('prompt：一段話，帶 repo、seg、sp、props、prefix', async () => {
    const { text } = (await (await get('/ai/prompt?project=學校&name=合併&mode=notes')).json()) as { text: string };
    for (const part of [`repo=${root}`, `seg=${path.join(projects, '學校/場景/合併')}`, `sp=${path.join(projects, '學校/遊戲版/合併')}`, `props=${path.join(projects, '學校/家具')}`, 'prefix=', '家具.md', '牆線.md', '規劃.md']) {
      expect(text).toContain(part);
    }
    expect(text).not.toContain('\n');
    expect((await get('/ai/prompt?project=學校&name=合併&mode=x')).status).toBe(400);
  });

  it('watch：檔案安靜後排一次 gamebuild，已經在排就不重複；關掉就停', async () => {
    const sp = path.join(projects, '學校/遊戲版/合併');
    expect(await (await post('/ai/watch', { project: '學校', name: '合併', on: true })).json()).toEqual({ watching: true });
    const g = ((await (await get('/state')).json()) as State).project!.games.find((x) => x.name === '合併')!;
    expect(g.watching).toBe(true);
    const queuedBuilds = () => runner.list().filter((j) => j.kind === 'gamebuild' && j.status === 'queued');
    writeFileSync(path.join(sp, 'instances.fit.json'), '{}'); // 建模的輸出：不算
    writeFileSync(path.join(sp, '模型', 'x'), 'x');
    await sleep(700);
    expect(queuedBuilds()).toHaveLength(0);
    mkdirSync(path.join(sp, 'parts'), { recursive: true });
    writeFileSync(path.join(sp, 'parts', 'a.json'), '{}');
    await sleep(120);
    writeFileSync(path.join(sp, 'parts', 'b.json'), '{}'); // 連續變動只排一次
    await sleep(900);
    expect(queuedBuilds()).toHaveLength(1);
    writeFileSync(path.join(projects, '學校/家具/chair.py'), '#');
    await sleep(900);
    expect(queuedBuilds()).toHaveLength(1); // 佇列裡已有
    for (const j of queuedBuilds()) runner.cancel(j.id);
    await post('/ai/watch', { project: '學校', name: '合併', on: false });
    writeFileSync(path.join(sp, 'parts', 'c.json'), '{}');
    await sleep(700);
    expect(queuedBuilds()).toHaveLength(0);
    expect((await post('/ai/watch', { project: '學校', name: '合併', on: 'yes' })).status).toBe(400);
  });
});

describe('POST /thumb', () => {
  const JPG = `data:image/jpeg;base64,${Buffer.from([0xff, 0xd8, 0xff, 0xd9]).toString('base64')}`;
  it('寫入 thumb.jpg、state 出現 thumb；路徑穿越與非 jpeg 回 400', async () => {
    expect((await post('/thumb', { project: '學校', game: '合併', image: JPG })).status).toBe(200);
    expect(existsSync(path.join(projects, '學校/遊戲版/合併/thumb.jpg'))).toBe(true);
    const st = (await (await get('/state')).json()) as { project: { games: { name: string; thumb: string | null; roblox: string | null }[] } };
    expect(st.project.games.find((g) => g.name === '合併')).toMatchObject({ thumb: expect.any(String), roblox: null });
    expect((await post('/thumb', { project: '學校', game: '../段', image: JPG })).status).toBe(400);
    expect((await post('/thumb', { project: '學校', game: '合併', image: 'data:image/png;base64,AAAA' })).status).toBe(400);
  });
});
