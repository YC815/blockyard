import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import type { AddressInfo } from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { apiHandler, collectState, type State } from '../api-middleware';
import { type Job, JobRunner } from '../jobs';
import { listScenes, scenesHandler } from '../scenes-middleware';

// 照 docs/資料結構.md 擺一份 data/projects/：專案「學校」四段（做好的、沒做的、錄壞的、只有模型的）與一個合併場景，
// 另一個空專案「其他」。不開排程，不會真的跑腳本。
const root = mkdtempSync(path.join(os.tmpdir(), 'api-'));
const projects = path.join(root, 'data/projects');
const downloads = path.join(root, 'Downloads');
const write = (rel: string, body = '') => {
  const f = path.join(projects, rel);
  mkdirSync(path.dirname(f), { recursive: true });
  writeFileSync(f, body);
};
const K = '20261019-083015_跨域-01';
const C = '20261019-090000_教室-01';
const BAD = '20261019-100000_壞掉-01';
const H = '20261019-110000_走廊-01';
const meta = (name: string, frames: number, seconds: number) =>
  JSON.stringify({
    name,
    started: '2026-10-19T08:30:15',
    device: { name: 'Orbbec Gemini 336L' },
    settings: { color: '1280x720 MJPG @30' },
    summary: { frames, seconds, error: null },
  });

write('學校/project.json', JSON.stringify({ name: '學校', created: '2026-10-19T08:00:00', note: '校園' }));
write(`學校/段/${K}/raw/meta.json`, meta('跨域-01', 6591, 219.95));
write(`學校/段/${K}/raw/frames.csv`, 'h\n');
write(`學校/段/${K}/預覽/scene.json`, '{"name":"預覽"}');
write(`學校/段/${K}/預覽/scene.glb`, 'glb');
write(`學校/段/${K}/模型/scene.json`, '{"name":"模型"}');
write(`學校/段/${K}/map.db`, 'x'.repeat(2048));
write(`學校/段/${K}/段.json`, JSON.stringify({ preview: { finished: '2026-10-19T11:14:00', seconds: 318, warnings: ['第 105–155 秒跟丟'] }, model: { finished: '2026-10-19T11:30:00', seconds: 512, warnings: [] } }));
write(`學校/段/${C}/raw/meta.json`, meta('教室-01', 3000, 100));
write(`學校/段/${C}/raw/frames.csv`, 'h\n');
write(`學校/段/${BAD}/raw/meta.json`, meta('壞掉-01', 10, 1)); // 錄到一半當掉：沒有 frames.csv
write(`學校/段/${H}/raw/meta.json`, meta('走廊-01', 4000, 130));
write(`學校/段/${H}/raw/frames.csv`, 'h\n');
write(`學校/段/${H}/模型/scene.json`, '{}');
write(`學校/段/${H}/map.db`, 'x'.repeat(1024));
write('學校/場景/跨域合併/場景.json', JSON.stringify({ segments: [K, H], created: '2026-10-19T12:00:00', model: { finished: '2026-10-19T12:10:00', seconds: 600, warnings: ['接縫有點歪'] } }));
write('學校/場景/跨域合併/模型/scene.json', '{}');
write('其他/project.json', JSON.stringify({ name: '其他', created: '2026-10-19T09:00:00', note: '' }));
write('.current', '學校\n');
mkdirSync(downloads);
writeFileSync(path.join(downloads, 'a.zip'), 'zip');
writeFileSync(path.join(downloads, 'notes.txt'), 'no');

const runner = new JobRunner({ root, caffeinate: false });
const launched: string[] = [];
const revealed: string[] = [];
const server = createServer(
  apiHandler({
    runner,
    downloadsDir: downloads,
    launch: async (f) => {
      launched.push(f);
    },
    reveal: async (f) => {
      revealed.push(f);
    },
  }),
);
const scenesServer = createServer(scenesHandler(projects));
let base = '';
let scenesBase = '';

beforeAll(async () => {
  await new Promise<void>((r) => server.listen(0, '127.0.0.1', r));
  await new Promise<void>((r) => scenesServer.listen(0, '127.0.0.1', r));
  base = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  scenesBase = `http://127.0.0.1:${(scenesServer.address() as AddressInfo).port}`;
});
afterAll(async () => {
  await new Promise((r) => server.close(r));
  await new Promise((r) => scenesServer.close(r));
  rmSync(root, { recursive: true, force: true });
});

const post = (url: string, body?: unknown) =>
  fetch(base + url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}) });
const state = async (): Promise<State> => (await fetch(`${base}/state`)).json() as Promise<State>;
const cancelAll = () => {
  for (const j of runner.list()) if (j.status === 'queued') runner.cancel(j.id);
};

describe('collectState', () => {
  it('lists projects and the current one', () => {
    const s = collectState(runner);
    expect(s.projects.map((p) => [p.name, p.segments, p.scenes, p.note])).toEqual([
      ['其他', 0, 0, ''],
      ['學校', 4, 1, '校園'],
    ]);
    expect(s.current).toBe('學校');
    expect(s.project?.name).toBe('學校');
  });

  it('lists segments with their preview / model status, warnings and whether they can be merged', () => {
    const segs = collectState(runner).project!.segments;
    expect(segs.map((x) => [x.folder, x.name, x.valid, x.preview.exists, x.model.exists, x.hasMap, x.mergeable])).toEqual([
      [K, '跨域-01', true, true, true, true, true],
      [C, '教室-01', true, false, false, false, false],
      [BAD, '壞掉-01', false, false, false, false, false],
      [H, '走廊-01', true, false, true, true, true],
    ]);
    const k = segs[0];
    expect([k.frames, k.seconds, k.fps, k.device, k.started]).toEqual([6591, 219.95, 30, 'Orbbec Gemini 336L', '2026-10-19T08:30:15']);
    expect(k.preview).toMatchObject({ id: `學校/段/${K}/預覽`, finished: '2026-10-19T11:14:00', seconds: 318, warnings: ['第 105–155 秒跟丟'] });
    expect(k.model).toMatchObject({ id: `學校/段/${K}/模型`, warnings: [] });
    expect(k.estimate.build).toBeGreaterThan(0);
    expect(k.estimate.preview).toBeLessThan(k.estimate.build);
  });

  it('lists merged scenes with segment names (first is the origin) and warnings', () => {
    const [x] = collectState(runner).project!.scenes;
    expect([x.name, x.segments, x.labels, x.model.exists, x.model.id, x.model.warnings]).toEqual([
      '跨域合併',
      [K, H],
      ['跨域-01', '走廊-01'],
      true,
      '學校/場景/跨域合併/模型',
      ['接縫有點歪'],
    ]);
  });
});

describe('網頁漫遊的巢狀場景 ID', () => {
  it('lists nested scene IDs under data/projects', () => {
    expect(listScenes(projects)).toEqual([`學校/場景/跨域合併/模型`, `學校/段/${K}/模型`, `學校/段/${K}/預覽`, `學校/段/${H}/模型`]);
  });
  it('serves /scenes/<nested id>/scene.json, with the slashes plain or URL-encoded', async () => {
    const id = `學校/段/${K}/預覽`;
    const plain = await fetch(`${scenesBase}/${id.split('/').map(encodeURIComponent).join('/')}/scene.json`);
    expect(plain.status).toBe(200);
    expect(await plain.json()).toEqual({ name: '預覽' });
    const encoded = await fetch(`${scenesBase}/${encodeURIComponent(id)}/scene.glb`);
    expect(encoded.status).toBe(200);
    expect((await fetch(`${scenesBase}/${encodeURIComponent('學校/../../x')}/scene.json`)).status).toBe(404);
  });
});

describe('projects over http', () => {
  it('GET /state', async () => {
    const res = await fetch(`${base}/state`);
    expect(res.status).toBe(200);
    expect((await res.json()).project.segments).toHaveLength(4);
  });

  it('creates a project (validating the name), switches to it, and switches back', async () => {
    for (const name of ['', '../x', 'a/b', 'a\\b', 'a,b', 'a;b', 'a..b', '.x', '學校']) {
      const res = await post('/projects', { name });
      expect(res.status, name).toBe(400);
    }
    expect((await post('/projects', { name: 'TUM 測試' })).status).toBe(201); // 中間可以有空白
    expect((await post('/projects', { name: '新專案', note: '測試' })).status).toBe(201);
    const pj = JSON.parse(readFileSync(path.join(projects, '新專案/project.json'), 'utf8'));
    expect([pj.name, pj.note, typeof pj.created]).toEqual(['新專案', '測試', 'string']);
    expect(existsSync(path.join(projects, '新專案/段'))).toBe(true);
    expect(readFileSync(path.join(projects, '.current'), 'utf8').trim()).toBe('新專案');
    expect((await state()).project?.segments).toEqual([]);
    expect((await post('/current', { name: '沒有' })).status).toBe(400);
    expect((await post('/current', { name: '學校' })).status).toBe(200);
    expect((await state()).current).toBe('學校');
  });

  it('reports pack sizes per mode', async () => {
    const res = await fetch(`${base}/projects/${encodeURIComponent('學校')}/size`);
    expect(res.status).toBe(200);
    const s = await res.json();
    expect(s.models).toBeGreaterThan(0);
    expect(s.all).toBeGreaterThan(s.models); // 多了 raw/、map.db
    expect((await fetch(`${base}/projects/${encodeURIComponent('../x')}/size`)).status).toBe(400);
  });
});

describe('jobs over http', () => {
  it('rejects bad job requests with a reason', async () => {
    const cases: [unknown, string][] = [
      [{ kind: 'build', project: '沒有', segment: C }, '沒有這個專案'],
      [{ kind: 'build', project: '學校', segment: '../..' }, '沒有這一段'],
      [{ kind: 'build', project: '學校', segment: BAD }, 'frames.csv'],
      [{ kind: 'build', project: '學校', segment: K }, '刪掉重做'], // 已經有模型
      [{ kind: 'preview', project: '學校', segment: K }, '刪掉重做'],
      [{ kind: 'merge', project: '學校', name: 'm', segments: [K] }, '至少要選兩段'],
      [{ kind: 'merge', project: '學校', name: 'm', segments: [K, K] }, '同一段'],
      [{ kind: 'merge', project: '學校', name: 'm', segments: [K, C] }, '還沒有正式模型'],
      [{ kind: 'merge', project: '學校', name: '跨域合併', segments: [K, H] }, '已經有場景'],
      [{ kind: 'merge', project: '學校', name: 'a/b', segments: [K, H] }, '場景名'],
      [{ kind: 'pack', project: '學校', mode: 'nope' }, '打包方式'],
      [{ kind: 'import', zip: 'relative.zip' }, '完整路徑'],
      [{ kind: 'nope', project: '學校' }, '種類'],
    ];
    for (const [body, msg] of cases) {
      const res = await post('/jobs', body);
      expect(res.status, JSON.stringify(body)).toBe(400);
      expect((await res.json()).error).toContain(msg);
    }
  });

  it('queues a merge (scheduler is off here), refuses the same output twice, and cancels', async () => {
    const body = { kind: 'merge', project: '學校', name: '合併2', segments: [H, K] };
    const res = await post('/jobs', body);
    expect(res.status).toBe(201);
    const job = (await res.json()) as Job;
    expect([job.status, job.project, job.segments]).toEqual(['queued', '學校', [H, K]]);
    expect(existsSync(path.join(projects, '學校/工作紀錄', `${job.id}.json`))).toBe(true);
    expect((await post('/jobs', body)).status).toBe(409);
    const s = await state();
    expect([s.jobs[0].id, s.jobs[0].title, s.jobs[0].from]).toEqual([job.id, '合併「合併2」', '學校／走廊-01（原點） → 跨域-01']);
    expect((await post(`/jobs/${job.id}/cancel`)).status).toBe(200);
    expect((await post(`/jobs/${job.id}/cancel`)).status).toBe(409);
    expect((await fetch(`${base}/jobs/${job.id}/log`)).status).toBe(404); // 沒開始過就沒有 log
  });

  it('build-all queues every recorded segment without a model', async () => {
    const res = await post('/build-all', { project: '學校' });
    expect(res.status).toBe(201);
    expect((await res.json()).queued).toBe(1);
    const queued = runner.list().filter((j) => j.status === 'queued');
    expect(queued.map((j) => [j.kind, j.segment])).toEqual([['build', C]]);
    expect((await (await post('/build-all', { project: '學校' })).json()).queued).toBe(0); // 已經在排
    cancelAll();
  });

  it('rebuild deletes only that segment’s 預覽/ and queues it again', async () => {
    const res = await post('/rebuild', { project: '學校', segment: K, kind: 'preview' });
    expect(res.status).toBe(201);
    expect(existsSync(path.join(projects, `學校/段/${K}/預覽`))).toBe(false);
    expect(existsSync(path.join(projects, `學校/段/${K}/模型/scene.json`))).toBe(true);
    expect(existsSync(path.join(projects, `學校/段/${K}/map.db`))).toBe(true);
    expect((await post('/rebuild', { project: '學校', segment: K, kind: 'preview' })).status).toBe(409); // 已經在排
    cancelAll();
    write(`學校/段/${K}/預覽/scene.json`, '{"name":"預覽"}'); // 放回去，給後面的測試
  });

  it('rebuild of a merged scene deletes its 模型/ and queues the same segments', async () => {
    const res = await post('/rebuild', { project: '學校', scene: '跨域合併' });
    expect(res.status).toBe(201);
    const job = (await res.json()) as Job;
    expect([job.kind, job.name, job.segments]).toEqual(['merge', '跨域合併', [K, H]]);
    expect(existsSync(path.join(projects, '學校/場景/跨域合併/模型'))).toBe(false);
    expect(existsSync(path.join(projects, '學校/場景/跨域合併/場景.json'))).toBe(true);
    cancelAll();
  });

  it('queues a pack into data/exports/<專案>-<YYYYMMDD-HHMM>.zip; a finished one can be shown in Finder', async () => {
    const res = await post('/jobs', { kind: 'pack', project: '學校', mode: 'models' });
    expect(res.status).toBe(201);
    const job = (await res.json()) as Job;
    expect(path.dirname(job.pack!.out)).toBe(path.join(root, 'data/exports'));
    expect(path.basename(job.pack!.out)).toMatch(/^學校-\d{8}-\d{4}\.zip$/);
    expect(job.pack!.bytes).toBeGreaterThan(0);
    expect((await post('/jobs', { kind: 'pack', project: '學校', mode: 'all' })).status).toBe(409); // 同一個專案一次一個
    expect((await post(`/jobs/${job.id}/reveal`)).status).toBe(404); // 還沒做出來
    cancelAll();
    // 假裝做完了
    mkdirSync(path.dirname(job.pack!.out), { recursive: true });
    writeFileSync(job.pack!.out, 'zipdata');
    const doneFile = path.join(projects, '學校/工作紀錄', `${job.id}.json`);
    writeFileSync(doneFile, JSON.stringify({ ...job, status: 'done' }));
    const view = (await state()).jobs.find((j) => j.id === job.id)!;
    expect(view.output).toEqual({ path: job.pack!.out, bytes: 7 });
    expect((await post(`/jobs/${job.id}/reveal`)).status).toBe(200);
    expect(revealed).toEqual([job.pack!.out]);
  });

  it('lists import candidates from data/exports and Downloads, and rejects things that are not project zips', async () => {
    const list = (await (await fetch(`${base}/imports`)).json()) as { name: string; where: string }[];
    expect(list.map((c) => [c.where, c.name.replace(/\d{8}-\d{4}/, 'T')]).sort()).toEqual([
      ['data/exports', '學校-T.zip'],
      ['下載', 'a.zip'],
    ]);
    const res = await post('/imports/inspect', { zip: path.join(downloads, 'a.zip') });
    expect(res.status).toBe(400);
    expect((await res.json()).error).toContain('打不開');
    expect((await post('/imports/inspect', { zip: path.join(downloads, 'nope.zip') })).status).toBe(400);
  });

  it('inspects a real project zip and queues the import with only the chosen overwrites', async () => {
    write('學校/場景/新場景/模型/scene.json', '{}');
    const zip = path.join(downloads, '學校-包.zip');
    execFileSync('zip', ['-r', '-X', '-q', zip, '學校', '-x', '學校/段/*/raw/*', '學校/工作紀錄/*'], { cwd: projects });
    rmSync(path.join(projects, '學校/場景/新場景'), { recursive: true });
    const res = await post('/imports/inspect', { zip });
    expect(res.status).toBe(200);
    const info = await res.json();
    expect([info.project, info.kind, info.fresh, info.adds]).toEqual(['學校', 'models', false, ['場景/新場景']]);
    expect(info.conflicts).toContain(`段/${K}/模型`);
    const q = await post('/jobs', { kind: 'import', zip, overwrite: [`段/${K}/模型`, '段/亂寫/模型'] });
    expect(q.status).toBe(201);
    const job = (await q.json()) as Job;
    expect([job.kind, job.project, job.import!.overwrite]).toEqual(['import', '學校', [`段/${K}/模型`]]);
    expect(existsSync(path.join(runner.globalJobsDir, `${job.id}.json`))).toBe(true);
    expect((await state()).jobs.find((j) => j.id === job.id)!.title).toBe('匯入「學校」');
    cancelAll();
  });

  it('opens scripts/record.command and scripts/doctor.command in Terminal, nothing else; recording needs a project', async () => {
    expect((await post('/launch/record')).status).toBe(200);
    expect((await post('/launch/doctor')).status).toBe(200);
    expect((await post('/launch/start')).status).toBe(404); // 現場建圖不用了
    expect((await post('/launch/rm')).status).toBe(404);
    expect(launched).toEqual([path.join(root, 'scripts/record.command'), path.join(root, 'scripts/doctor.command')]);
    write('.current', '不存在\n');
    const res = await post('/launch/record');
    expect(res.status).toBe(400);
    expect((await res.json()).error).toContain('先在上面建立或選擇專案');
    expect((await state()).current).toBeNull();
    write('.current', '學校\n');
  });
});
