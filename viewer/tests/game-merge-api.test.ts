import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import type { AddressInfo } from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { apiHandler } from '../api-middleware';
import { JobRunner } from '../jobs';

const realRoot = path.resolve(__dirname, '../..');
const root = mkdtempSync(path.join(os.tmpdir(), 'gm-'));
const projects = path.join(root, 'data/projects');
const write = (rel: string, body = '') => {
  const f = path.join(projects, rel);
  mkdirSync(path.dirname(f), { recursive: true });
  writeFileSync(f, body);
};
const A = '20261101-100000_甲-01';
const B = '20261102-100000_乙-01';
const C = '20261103-100000_丙-01';
for (const s of [A, B, C]) {
  write(`學校/段/${s}/raw/meta.json`, '{}');
  write(`學校/段/${s}/raw/frames.csv`, 'h\n');
  write(`學校/段/${s}/模型/scene.json`, '{}');
  write(`學校/段/${s}/map.db`, 'x');
}
write('學校/project.json', '{}');
write('.current', '學校\n');
// 甲有 fit、乙只有 instances.json；丙還沒建好
write('學校/遊戲版/甲/instances.json', '{}');
write('學校/遊戲版/甲/instances.fit.json', JSON.stringify({ segment: A }));
write('學校/遊戲版/甲/模型/scene.json', JSON.stringify({ source: `段/${A}` }));
write('學校/遊戲版/乙/instances.json', '{}');
write('學校/遊戲版/乙/模型/scene.json', JSON.stringify({ source: `段/${B}` }));
write('學校/遊戲版/丙/instances.json', '{}');
for (const [n, segs] of [['好', [A, B]], ['缺', [A, B, C]], ['有了', [A]]] as const) {
  write(`學校/場景/${n}/場景.json`, JSON.stringify({ segments: segs }));
  write(`學校/場景/${n}/模型/scene.json`, '{}');
}
write('學校/場景/沒接好/場景.json', JSON.stringify({ segments: [A] }));
write('學校/遊戲版/有了/instances.json', '{}');
mkdirSync(path.join(root, 'data'), { recursive: true });
symlinkSync(path.join(realRoot, 'scripts'), path.join(root, 'scripts'));
symlinkSync(path.join(realRoot, 'scan'), path.join(root, 'scan'));

const runner = new JobRunner({ root, caffeinate: false, pollMs: 100 });
const server = createServer(apiHandler({ runner }));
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
const post = (body: unknown) => fetch(`${base}/game-merge`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

describe('POST /game-merge', () => {
  it('缺模組回 400 並列出空間名，不寫清單', async () => {
    const r = await post({ project: '學校', scene: '缺' });
    expect(r.status).toBe(400);
    expect((await r.json()).error).toBe('還沒重建好：丙。先在空間頁按 AI 重建');
    expect(existsSync(path.join(projects, '學校/遊戲版/缺/instances.json'))).toBe(false);
  });

  it('成功：寫清單（fit 優先）並排入 gamebuild', async () => {
    const r = await post({ project: '學校', scene: '好' });
    expect(r.status).toBe(201);
    expect(await r.json()).toMatchObject({ kind: 'gamebuild', name: '好', source: '場景/好' });
    expect(JSON.parse(readFileSync(path.join(projects, '學校/遊戲版/好/instances.json'), 'utf8'))).toEqual({
      name: '好',
      modules: [
        { name: '甲', segment: A, spec: '../甲/instances.fit.json' },
        { name: '乙', segment: B, spec: '../乙/instances.json' },
      ],
      types: {},
      items: [],
    });
  });

  it('已經有遊戲版 409', async () => {
    const r = await post({ project: '學校', scene: '好' });
    expect([r.status, (await r.json()).error]).toEqual([409, '已經有遊戲版「好」']);
  });

  it('場景沒接好、不存在、路徑穿越都擋', async () => {
    for (const scene of ['沒接好', '不存在', '../x', '..', 'a/b']) expect((await post({ project: '學校', scene })).status).toBe(400);
    expect((await post({ project: '../x', scene: '好' })).status).toBe(400);
  });
});
