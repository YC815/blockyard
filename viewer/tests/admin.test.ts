import { describe, expect, it } from 'vitest';
import type { GameView, SceneView, SegmentView } from '../api-middleware';
import { fmtApprox, fmtClock, fmtDuration, fmtTime, gameFileUrl, gameSummary, groupProject, jobKey, mainTake, sortGames, spaceOf, suggestMergeName } from '../src/admin';

describe('admin formatting', () => {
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
    expect(fmtApprox(43)).toBe('45 秒');
    expect(fmtApprox(274)).toBe('4 分 30 秒');
    expect(fmtApprox(1290)).toBe('22 分');
  });
  it('shows the date only when it is not today', () => {
    const now = new Date(2026, 9, 19, 9, 0).getTime();
    expect(fmtClock(new Date(2026, 9, 19, 10, 52).getTime(), now)).toBe('10:52');
    expect(fmtClock(new Date(2026, 9, 20, 0, 5).getTime(), now)).toBe('10/20 00:05');
  });
});

describe('admin game versions', () => {
  it('summarises faces, furniture, guessed and removed counts, leaving out what is unknown', () => {
    expect(gameSummary({ faces: 9948, items: 40, unsure: 8, removed: 1 })).toBe(`${(9948).toLocaleString()} 面・40 件家具（推測 8 件）・拿掉 1 件`);
    expect(gameSummary({ faces: null, items: 3, unsure: 0, removed: 0 })).toBe('3 件家具');
    expect(gameSummary({ faces: null, items: null, unsure: 0, removed: 0 })).toBe('');
  });
  it('puts openable ones first and modules last', () => {
    const list = [
      { name: '跨域', module: true },
      { name: '自主教室', module: false },
      { name: '跨域合併', module: false },
    ];
    expect(sortGames(list).map((g) => g.name)).toEqual(['自主教室', '跨域合併', '跨域']);
  });
  it('links model files under /scenes, cache-busted by the build time', () => {
    expect(gameFileUrl('學校/遊戲版/跨域 合併/模型', 'scene.glb', '2026-10-20T05:08:00.000Z')).toBe(
      `/scenes/${encodeURIComponent('學校')}/${encodeURIComponent('遊戲版')}/${encodeURIComponent('跨域 合併')}/${encodeURIComponent('模型')}/scene.glb?v=2026-10-20T05%3A08%3A00.000Z`,
    );
    expect(gameFileUrl('a/b', 'collision.glb', null)).toBe('/scenes/a/b/collision.glb');
  });
});

describe('admin spaces', () => {
  const out = (exists: boolean) => ({ exists, dir: exists, id: '', finished: null, seconds: null, warnings: [] });
  const seg = (folder: string, name: string, model = true) =>
    ({ folder, name, valid: true, mergeable: model, preview: out(false), model: out(model) }) as unknown as SegmentView;
  const game = (name: string, source: string | null, extra: Partial<GameView> = {}) =>
    ({ name, source, module: false, usedBy: [], modules: [], model: out(true), ...extra }) as unknown as GameView;
  const project = {
    segments: [
      seg('20261019-120407_自主教室-01', '自主教室-01'),
      seg('20261020-090000_自主教室-02', '自主教室-02', false),
      seg('20261019-121327_小舞台-01', '小舞台-01'),
      seg('20261019-122335_走廊-01', '走廊-01'),
    ],
    scenes: [{ name: '自主教室-小舞台-走廊', segments: ['20261019-121327_小舞台-01', '20261019-122335_走廊-01', '20261019-120407_自主教室-01'], created: '2026-10-20T05:25:06', model: out(true), labels: [] }] as unknown as SceneView[],
    games: [
      game('自主教室', '段/20261019-120407_自主教室-01'),
      game('小舞台', null, { module: true, usedBy: ['自主教室-小舞台-走廊'], model: out(false) }),
      game('自主教室-小舞台-走廊', '場景/自主教室-小舞台-走廊'),
      game('ref', null),
    ],
  };

  it('strips the take number to get the space name', () => {
    expect(spaceOf('自主教室-01')).toBe('自主教室');
    expect(spaceOf('跨域小空間-12')).toBe('跨域小空間');
    expect(spaceOf('tum-office')).toBe('tum-office');
    expect(spaceOf('-01')).toBe('-01');
  });

  it('groups takes, games and areas by space', () => {
    const g = groupProject(project);
    expect(g.spaces.map((s) => s.name)).toEqual(['自主教室', '走廊', '小舞台']);
    const room = g.spaces[0];
    expect(room.takes.map((t) => t.name)).toEqual(['自主教室-02', '自主教室-01']);
    expect(mainTake(room).name).toBe('自主教室-01');
    expect(room.game?.name).toBe('自主教室');
    expect(room.areas).toEqual(['自主教室-小舞台-走廊']);
    expect(g.spaces[2].game?.name).toBe('小舞台');
    expect(g.spaces[1].game).toBeNull();
    expect(g.areas[0].spaces).toEqual(['小舞台', '走廊', '自主教室']);
    expect(g.areas[0].game?.name).toBe('自主教室-小舞台-走廊');
    expect(g.loose.map((x) => x.name)).toEqual(['ref']);
  });

  it('files jobs under their space or area', () => {
    const g = groupProject(project);
    expect(jobKey({ kind: 'build', segment: '20261020-090000_自主教室-02', name: undefined }, g)).toBe('空間/自主教室');
    expect(jobKey({ kind: 'merge', segment: undefined, name: '新區域' }, g)).toBe('區域/新區域');
    expect(jobKey({ kind: 'tour', segment: undefined, name: '自主教室-小舞台-走廊' }, g)).toBe('區域/自主教室-小舞台-走廊');
    expect(jobKey({ kind: 'tour', segment: undefined, name: '自主教室' }, g)).toBe('空間/自主教室');
    expect(jobKey({ kind: 'pack', segment: undefined, name: undefined }, g)).toBeNull();
  });

  it('suggests an area name from the space names', () => {
    expect(suggestMergeName(['自主教室', '小舞台'])).toBe('自主教室-小舞台');
    expect(suggestMergeName(['a b', 'c'])).toBe('a_b-c');
  });
});
