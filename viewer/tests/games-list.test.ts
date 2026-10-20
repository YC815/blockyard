import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterAll, describe, expect, it } from 'vitest';
import { collectState, jobSpec } from '../api-middleware';
import { JobRunner, outputKey } from '../jobs';
import { listGameVersions } from '../projects';

// 管理頁的遊戲版清單：做好的（新的有 source、舊的只有段名）、建置中（有 fit、還沒有 scene.json）、
// 合併用的模組（只有 instances.json）、參考的掃描不在了的。
const root = mkdtempSync(path.join(os.tmpdir(), 'games-'));
const projects = path.join(root, 'data/projects');
const write = (rel: string, body: unknown = '') => {
  const f = path.join(projects, rel);
  mkdirSync(path.dirname(f), { recursive: true });
  writeFileSync(f, typeof body === 'string' ? body : JSON.stringify(body));
};
const SEG = '20261019-120407_自主教室-01';
const scene = (extra: Record<string, unknown> = {}) => ({ version: 1, up: '+Y', shading: 'lit', stats: { renderFaces: 9948, items: 40 }, ...extra });

write('學校/project.json', { name: '學校' });
write('.current', '學校\n');
write(`學校/段/${SEG}/raw/meta.json`, { name: '自主教室-01' });
write(`學校/段/${SEG}/模型/scene.json`, '{}');
write('學校/場景/跨域合併/模型/scene.json', '{}');
// 舊的：scene.json 沒有 source，fit 記了段
write('學校/遊戲版/自主教室/instances.json', { segment: SEG, items: [] });
write('學校/遊戲版/自主教室/instances.fit.json', {
  segment: SEG,
  types: { chair: { kind: 'ShellChair' } },
  items: [
    { type: 'chair', u: 0, v: 0, rot: 0 },
    { type: 'chair', u: 1, v: 0, rot: 0, sure: false },
  ],
  removed: [{ type: 'chair', u: 2, v: 0, rot: 0, sure: false }],
});
write('學校/遊戲版/自主教室/模型/scene.json', scene());
write('學校/遊戲版/自主教室/導覽/tour.mp4', 'mp4');
// 新的：有 source；合併兩個模組
write('學校/遊戲版/新合併/instances.json', { modules: [{ name: '跨域', spec: '../跨域/instances.json' }, { name: '小空間' }] });
write('學校/遊戲版/新合併/instances.fit.json', { items: [{ type: 'x', u: 0, v: 0 }] });
write('學校/遊戲版/新合併/模型/scene.json', scene({ source: '場景/跨域合併' }));
// 建置中：fit 寫好了、模型還沒好
write('學校/遊戲版/建置中/instances.json', { segment: SEG, items: [] });
write('學校/遊戲版/建置中/instances.fit.json', { segment: SEG, items: [{ type: 'x', u: 0, v: 0 }] });
mkdirSync(path.join(projects, '學校/遊戲版/建置中/模型'), { recursive: true });
// 模組：只有 instances.json
write('學校/遊戲版/跨域/instances.json', { items: [] });
write('學校/遊戲版/小空間/instances.json', { items: [] });
// 合併清單還沒建：不是模組
write('學校/遊戲版/還沒建的合併/instances.json', { modules: [{ name: '跨域', spec: '../跨域/instances.json' }] });
// 參考的掃描不在
write('學校/遊戲版/孤兒/instances.fit.json', '壞掉的 JSON');
write('學校/遊戲版/孤兒/模型/scene.json', scene({ source: '段/不存在-01' }));
// 空資料夾不列
mkdirSync(path.join(projects, '學校/遊戲版/空的'), { recursive: true });

afterAll(() => rmSync(root, { recursive: true, force: true }));

describe('listGameVersions', () => {
  const games = new Map(listGameVersions(projects, '學校').map((g) => [g.name, g]));

  it('lists every game folder with instances.json or 模型/, skipping empty ones', () => {
    expect([...games.keys()].sort()).toEqual(['小空間', '建置中', '孤兒', '新合併', '自主教室', '跨域', '還沒建的合併'].sort());
  });

  it('a finished one: faces, furniture counts, and the scan it was made from (old ones fall back to the segment)', () => {
    const g = games.get('自主教室')!;
    expect([g.model.exists, g.model.id, g.module, g.faces, g.items, g.unsure, g.removed]).toEqual([true, '學校/遊戲版/自主教室/模型', false, 9948, 2, 1, 1]);
    expect([g.source, g.sourceId]).toEqual([`段/${SEG}`, `學校/段/${SEG}/模型`]);
    expect(g.updated).toMatch(/^\d{4}-\d\d-\d\dT/);
    expect(g.tour).toMatch(/^\d{4}-\d\d-\d\dT/);
    expect(games.get('新合併')!.tour).toBeNull();
  });

  it('uses scene.json source and lists merged modules; modules are marked and not openable', () => {
    const g = games.get('新合併')!;
    expect([g.source, g.sourceId, g.modules, g.module]).toEqual(['場景/跨域合併', '學校/場景/跨域合併/模型', ['跨域', '小空間'], false]);
    for (const m of ['跨域', '小空間']) {
      expect(games.get(m)).toMatchObject({ module: true, model: { exists: false }, faces: null, items: null });
    }
    expect(games.get('跨域')!.usedBy).toEqual(['新合併', '還沒建的合併']);
    expect(games.get('還沒建的合併')).toMatchObject({ module: false, modules: ['跨域'], model: { exists: false, dir: false } });
  });

  it('tolerates a build in progress and a missing scan', () => {
    expect(games.get('建置中')).toMatchObject({ module: false, model: { exists: false, dir: true }, faces: null, items: 1 });
    // fit 壞掉：件數用 scene.json 的 stats.items；參考的掃描不在就不給 sourceId
    expect(games.get('孤兒')).toMatchObject({ items: 40, unsure: 0, source: '段/不存在-01', sourceId: null });
  });

  it('is empty for a project without 遊戲版/', () => {
    expect(listGameVersions(projects, '沒有')).toEqual([]);
  });
});

describe('tour jobs', () => {
  const runner = new JobRunner({ root, caffeinate: false });
  it('queues only finished game versions, keyed by their 導覽/ folder', () => {
    const spec = jobSpec(runner, { kind: 'tour', project: '學校', name: '自主教室' });
    expect(spec).toEqual({ kind: 'tour', project: '學校', name: '自主教室' });
    expect(outputKey(spec)).toBe('學校/遊戲版/自主教室/導覽');
    expect(() => jobSpec(runner, { kind: 'tour', project: '學校', name: '建置中' })).toThrow('還沒建好');
    expect(() => jobSpec(runner, { kind: 'tour', project: '學校', name: '../段' })).toThrow('名不對');
  });
});

describe('collectState', () => {
  it('includes the game versions with a readable source label', () => {
    const runner = new JobRunner({ root, caffeinate: false });
    const games = new Map(collectState(runner).project!.games.map((g) => [g.name, g.sourceLabel]));
    expect(games.get('自主教室')).toBe('段「自主教室-01」');
    expect(games.get('新合併')).toBe('場景「跨域合併」');
    expect(games.get('跨域')).toBeNull();
  });
});
