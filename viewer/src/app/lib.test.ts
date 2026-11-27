import { describe, expect, it } from 'vitest';
import type { GameView, JobView, SceneView, SegmentView } from '../../api-middleware';
import { buildTodo, fmtApprox, fmtClock, fmtDuration, fmtTime, gameFileUrl, gameSummary, groupProject, jobsOfSpace, mainTake, mergeReadiness, needsSetup, primaryAction, type Space, spaceBadge, spaceOf, spaceSteps, spaceWarnings, suggestMergeName } from './lib';

describe('formatting', () => {
  it('formats durations in Chinese', () => {
    expect(fmtDuration(43.59)).toBe('44 秒');
    expect(fmtDuration(219.95)).toBe('3 分 40 秒');
    expect(fmtDuration(3 * 3600 + 120)).toBe('3 小時 2 分');
  });
  it('formats local times as M/D HH:MM', () => {
    expect(fmtTime('2026-10-19T08:30:15')).toBe('10/19 08:30');
    expect(fmtTime(null)).toBe('');
  });
  it('rounds estimates', () => {
    expect(fmtApprox(2)).toBe('5 秒');
    expect(fmtApprox(274)).toBe('4 分 30 秒');
    expect(fmtApprox(1290)).toBe('22 分');
  });
  it('shows the date only when it is not today', () => {
    const now = new Date(2026, 9, 19, 9, 0).getTime();
    expect(fmtClock(new Date(2026, 9, 19, 10, 52).getTime(), now)).toBe('10:52');
    expect(fmtClock(new Date(2026, 9, 20, 0, 5).getTime(), now)).toBe('10/20 00:05');
  });
  it('summarises game versions', () => {
    expect(gameSummary({ faces: null, items: 3, unsure: 0, removed: 0 })).toBe('3 件家具');
    expect(gameSummary({ faces: null, items: null, unsure: 0, removed: 0 })).toBe('');
  });
  it('links model files under /scenes', () => {
    expect(gameFileUrl('a/b', 'collision.glb', null)).toBe('/scenes/a/b/collision.glb');
  });
  it('suggests a scene name', () => {
    expect(suggestMergeName(['自主教室', '小舞台'])).toBe('自主教室-小舞台');
    expect(suggestMergeName(['a b', 'c'])).toBe('a_b-c');
  });
});

const out = (exists: boolean) => ({ exists, dir: exists, id: 'x/模型', finished: null, seconds: null, warnings: [] as string[] });
const seg = (folder: string, name: string, model = true, valid = true) =>
  ({ folder, name, valid, mergeable: model, seconds: 220, preview: out(false), model: out(model), estimate: { preview: 1, build: 60 } }) as unknown as SegmentView;
const game = (name: string, source: string | null, extra: Record<string, unknown> = {}) =>
  ({ name, source, module: false, usedBy: [], modules: [], model: out(true), items: 40, hasDrawing: false, ...extra }) as unknown as GameView;
const job = (kind: string, extra: Record<string, unknown> = {}, status = 'running') =>
  ({ id: kind, kind, status, project: 'p', eta: { frac: 0.4 }, ...extra }) as unknown as JobView;

describe('spaces', () => {
  const project = {
    segments: [seg('20261019-120407_自主教室-01', '自主教室-01'), seg('20261020-090000_自主教室-02', '自主教室-02', false), seg('20261019-121327_小舞台-01', '小舞台-01'), seg('20261019-122335_走廊-01', '走廊-01')],
    scenes: [{ name: '合併', segments: ['20261019-121327_小舞台-01', '20261019-122335_走廊-01', '20261019-120407_自主教室-01'], created: '2026-10-20T05:25:06', model: out(true), labels: [] }] as unknown as SceneView[],
    games: [game('自主教室', '段/20261019-120407_自主教室-01'), game('小舞台', null, { module: true, usedBy: ['合併'], model: out(false) }), game('合併', '場景/合併'), game('ref', null)],
  };
  it('strips the take number', () => {
    expect(spaceOf('自主教室-01')).toBe('自主教室');
    expect(spaceOf('-01')).toBe('-01');
  });
  it('groups takes, games and scenes; unmatched games become their own space', () => {
    const g = groupProject(project);
    expect(g.spaces.map((s) => s.name)).toEqual(['自主教室', '走廊', '小舞台', 'ref']);
    expect(mainTake(g.spaces[0])?.name).toBe('自主教室-01');
    expect(g.spaces[0].game?.name).toBe('自主教室');
    expect(g.spaces[0].areas).toEqual(['合併']);
    expect(g.spaces[3].takes).toEqual([]);
    expect(g.areas[0].game?.name).toBe('合併');
  });
  it('files jobs under their space', () => {
    const sp = groupProject(project).spaces[0];
    const jobs = [job('build', { segment: '20261020-090000_自主教室-02' }), job('ai', { name: '自主教室' }), job('merge', { name: '自主教室' }), job('pack')];
    expect(jobsOfSpace(sp, jobs).map((j) => j.kind)).toEqual(['build', 'ai']);
  });
  it('lists recordings still without measurement', () => {
    expect(buildTodo(project, [job('build', { segment: '20261020-090000_自主教室-02' })])).toEqual([]);
    expect(buildTodo({ segments: [seg('a', 'a', false), seg('b', 'b', false, false)] }, []).map((s) => s.folder)).toEqual(['a']);
  });
});

const space = (takes: SegmentView[], g: GameView | null): Space => ({ name: 's', takes, game: g as Space['game'], areas: [] });
const states = (sp: Space, jobs: JobView[] = []) => spaceSteps(sp, jobs).map((s) => s.state);

describe('five-step progress', () => {
  it('nothing recorded', () => {
    expect(states(space([], null))).toEqual(['skipped', 'skipped', 'todo', 'todo', 'todo']);
  });
  it('recorded only', () => {
    expect(states(space([seg('a', 'a', false)], null))).toEqual(['done', 'todo', 'todo', 'todo', 'todo']);
  });
  it('measuring shows percent and is active', () => {
    const steps = spaceSteps(space([seg('a', 'a', false)], null), [job('build')]);
    expect(steps[1]).toMatchObject({ state: 'active', detail: '40%' });
  });
  it('rebuilt with open flags: walk step is active with the count', () => {
    const steps = spaceSteps(space([seg('a', 'a')], game('s', null, { notes: { open: 3, fixed: 0 } })), []);
    expect(steps.map((s) => s.state)).toEqual(['done', 'done', 'done', 'active', 'todo']);
    expect(steps[2].detail).toBe('40 件');
    expect(steps[3].detail).toBe('3 支旗');
  });
  it('flags cleared turns walk green; roblox export turns output green', () => {
    const g = game('s', null, { notes: { open: 0, fixed: 2 }, roblox: 'x' });
    expect(states(space([seg('a', 'a')], g))).toEqual(['done', 'done', 'done', 'done', 'done']);
  });
  it('sidebar badge: done, busy, n/5', () => {
    expect(spaceBadge(spaceSteps(space([seg('a', 'a')], game('s', null)), []))).toEqual({ kind: 'done' });
    expect(spaceBadge(spaceSteps(space([seg('a', 'a', false)], null), [job('build')]))).toEqual({ kind: 'busy' });
    expect(spaceBadge(spaceSteps(space([seg('a', 'a', false)], null), []))).toEqual({ kind: 'missing', n: 1 });
  });
});

describe('primary button', () => {
  const kind = (sp: Space, jobs: JobView[] = []) => primaryAction(sp, jobs).primary.kind;
  it('picks exactly one action by state', () => {
    expect(kind(space([], null))).toBe('record');
    expect(kind(space([seg('a', 'a', false)], null))).toBe('build');
    expect(kind(space([seg('a', 'a')], null))).toBe('ai');
    expect(kind(space([seg('a', 'a')], game('s', null)))).toBe('walk');
    expect(kind(space([seg('a', 'a')], game('s', null, { notes: { open: 2, fixed: 0 } })))).toBe('fix');
  });
  it('labels the fix button with the flag count and keeps walking available', () => {
    const r = primaryAction(space([seg('a', 'a')], game('s', null, { notes: { open: 2, fixed: 0 } })), []);
    expect(r.primary.label).toBe('讓 AI 修 2 支旗');
    expect(r.walkable).toBe(true);
  });
  it('is disabled while a job runs', () => {
    expect(primaryAction(space([seg('a', 'a', false)], null), [job('build')]).primary).toMatchObject({ kind: 'busy', disabled: true });
    expect(primaryAction(space([seg('a', 'a')], game('s', null)), [job('ai')]).primary.kind).toBe('busy');
  });
  it('raw/ deleted after measuring: recording counts as done and AI rebuild is next', () => {
    const sp = space([seg('a', 'a', true, false)], null);
    expect(kind(sp)).toBe('ai');
    expect(spaceSteps(sp, [])[0].state).toBe('done');
    expect(spaceWarnings(sp)).toEqual([]);
  });
  it('hand-drawn space builds from its layout', () => {
    expect(kind(space([], game('s', null, { model: out(false), hasDrawing: true })))).toBe('gamebuild');
  });
});

describe('first-run notice', () => {
  const item = (need: string, ok: boolean) => ({ id: 'x', name: 'x', need, ok, detail: '', fix: '' });
  it('flags missing required items, then an unchosen AI', () => {
    expect(needsSetup([item('必要', false)], null)).toContain('必要');
    expect(needsSetup([item('必要', true)], { preset: 'none', command: '', parallel: 3 })).toContain('AI');
    expect(needsSetup([item('導覽影片', false)], { preset: 'claude', command: '', parallel: 3 })).toBeNull();
  });
});

describe('mergeReadiness', () => {
  const area = (g: GameView | null) => ({ scene: {} as SceneView, game: g, spaces: ['甲', '乙'] }) as unknown as Parameters<typeof mergeReadiness>[0];
  const sp = (name: string, ok: boolean) => ({ name, takes: [], game: ok ? game(name, null) : null, areas: [] }) as unknown as Space;
  it('is ready when every space has a built game', () => {
    expect(mergeReadiness(area(null), [sp('甲', true), sp('乙', true)])).toEqual({ needed: true, ready: true, missing: [] });
  });
  it('lists spaces without a built game', () => {
    expect(mergeReadiness(area(null), [sp('甲', true), sp('乙', false)])).toMatchObject({ ready: false, missing: ['乙'] });
    expect(mergeReadiness(area(null), [sp('甲', true)]).missing).toEqual(['乙']);
  });
  it('is not needed once the scene has a game or a module list', () => {
    expect(mergeReadiness(area(game('合併', '場景/合併')), []).needed).toBe(false);
    expect(mergeReadiness(area(game('合併', null, { model: out(false), modules: ['甲'] })), []).needed).toBe(false);
    expect(mergeReadiness(area(game('合併', null, { model: out(false) })), []).needed).toBe(true);
  });
  it('is not needed for a scene of a single space', () => {
    const one = { scene: {} as SceneView, game: null, spaces: ['甲'] } as unknown as Parameters<typeof mergeReadiness>[0];
    expect(mergeReadiness(one, [sp('甲', true)]).needed).toBe(false);
  });
});
