import { describe, expect, it } from 'vitest';
import { distanceTo, fitText, nearbyItems, gameOf, itemLabel, itemText, nearestItem, parseFit, scanSourceId, summarizeFit, toRoom, toWorld } from '../src/game';

// 照 data/projects/學校/遊戲版/自主教室/instances.fit.json 的樣子縮小
const fit = {
  segment: '20261019-120407_自主教室-01',
  types: {
    table: { kind: 'DiningTable', width: 0.72, depth: 0.86, height: 0.74 },
    chair: { kind: 'ShellChair' },
    carrel: { kind: 'Carrel', length: 2.8, depth: 0.5 },
  },
  items: [
    { type: 'table', u: 0, v: 0, rot: 0, from: '水平面 8', fit: { before_cm: 3, after_cm: 2.5, shift_cm: 0.9, turn_deg: -2.6, presence_cm: 3.2 } },
    { type: 'chair', u: 1, v: 0, rot: 90, sure: false, from: '平面圖 7 號桌下方' },
    { type: 'carrel', u: 0, v: 3, rot: 90, length: 3.2 },
    { type: 'chair', u: 2, v: 2 },
    { type: 'table', v: 1 }, // 缺 u：略過
    'junk',
  ],
  removed: [{ type: 'chair', u: 5, v: 5, rot: 0, sure: false, from: '座面群 13' }],
  frame: { yaw_deg: 53.625, floor_y: -1.407 },
};

describe('parseFit', () => {
  it('keeps valid items, merges type sizes with per-item overrides, and reads frame and segment', () => {
    const f = parseFit(fit);
    expect(f.items.map((it) => [it.type, it.kind, it.sure, it.sizeX, it.sizeZ])).toEqual([
      ['table', 'DiningTable', true, 0.72, 0.86],
      ['chair', 'ShellChair', false, null, null],
      ['carrel', 'Carrel', true, 3.2, 0.5],
      ['chair', 'ShellChair', true, null, null],
    ]);
    expect(f.items[3].rot).toBe(0);
    expect(f.removed).toHaveLength(1);
    expect([f.yawDeg, f.floorY, f.segment]).toEqual([53.625, -1.407, '20261019-120407_自主教室-01']);
  });

  it('does not throw on missing or broken files (a build may be half-written)', () => {
    for (const bad of [null, undefined, 'x', [], { items: 'no' }]) {
      expect(parseFit(bad)).toEqual({ items: [], removed: [], yawDeg: null, floorY: null, segment: null });
    }
  });
});

describe('summarizeFit', () => {
  it('counts items per type in first-seen order, guessed ones and removed ones', () => {
    expect(summarizeFit(parseFit(fit))).toEqual({
      items: 4,
      unsure: 1,
      removed: 1,
      types: [
        { type: 'table', label: '桌子（table）', count: 1, unsure: 0 },
        { type: 'chair', label: '椅子（chair）', count: 2, unsure: 1 },
        { type: 'carrel', label: '隔板桌（carrel）', count: 1, unsure: 0 },
      ],
    });
  });
});

describe('itemLabel', () => {
  it('prefers the label written by the build, then the kind table, then the bare type', () => {
    const lasers = parseFit({ types: { 'kua/laser': { kind: 'KuaLaserBig', label: '大型雷射切割機' } }, items: [{ type: 'kua/laser', u: 0, v: 0 }] });
    expect(itemLabel(lasers.items[0])).toBe('大型雷射切割機（kua/laser）');
    expect(itemLabel({ type: 'table', kind: 'DiningTable' })).toBe('桌子（table）');
    expect(itemLabel({ type: 'x', kind: 'Unknown' })).toBe('x');
  });
});

describe('scene IDs', () => {
  it('recognises game-version scene IDs only', () => {
    expect(gameOf('學校/遊戲版/自主教室/模型')).toEqual({ project: '學校', name: '自主教室' });
    expect(gameOf('TUM 測試/遊戲版/a/模型')).toEqual({ project: 'TUM 測試', name: 'a' });
    expect(gameOf('學校/段/20261019-120407_自主教室-01/模型')).toBeNull();
    expect(gameOf('學校/遊戲版/自主教室')).toBeNull();
  });

  it('maps source (or the old segment fallback) to the scan model scene ID', () => {
    expect(scanSourceId('學校', '段/20261019-120407_自主教室-01')).toBe('學校/段/20261019-120407_自主教室-01/模型');
    expect(scanSourceId('學校', '場景/跨域合併', 'ignored')).toBe('學校/場景/跨域合併/模型');
    expect(scanSourceId('學校', undefined, '20261019-120407_自主教室-01')).toBe('學校/段/20261019-120407_自主教室-01/模型');
    expect(scanSourceId('學校', null, null)).toBeNull();
    // 不能跳出專案資料夾、不認得的種類都不給
    expect(scanSourceId('學校', '段/..')).toBeNull();
    expect(scanSourceId('學校', '../段/x')).toBeNull();
    expect(scanSourceId('學校', '預覽/x')).toBeNull();
    expect(scanSourceId('學校', '段/a/b')).toBeNull();
    expect(scanSourceId('學校', undefined, '../x')).toBeNull();
  });
});

describe('room coordinates', () => {
  it('toRoom undoes toWorld (scan to_room / to_world)', () => {
    const [x, z] = toWorld(1.5, -2, 53.625);
    const [u, v] = toRoom(x, z, 53.625);
    expect(u).toBeCloseTo(1.5);
    expect(v).toBeCloseTo(-2);
    // 轉 90°：房間 u 軸是世界 +Z
    const [x1, z1] = toWorld(1, 0, 90);
    expect(x1).toBeCloseTo(0);
    expect(z1).toBeCloseTo(1);
  });

  it('measures distance to the rotated footprint, zero inside', () => {
    const [, , carrel] = parseFit(fit).items; // 長 3.2 沿本地 x，rot 90 → 沿 v
    expect(distanceTo(carrel, 0, 3 + 1.5)).toBe(0);
    expect(distanceTo(carrel, 0, 3 + 1.7)).toBeCloseTo(0.1);
    expect(distanceTo(carrel, 0.25 + 0.2, 3)).toBeCloseTo(0.2);
  });

  it('picks the closest item within reach, nothing when too far', () => {
    const items = parseFit(fit).items;
    expect(nearestItem(items, 0.1, 0.1)?.type).toBe('table');
    expect(nearestItem(items, 0, 4.4)?.type).toBe('carrel'); // 中心 1.4 m 外，但還在隔板桌上
    expect(nearestItem(items, 1.1, 0)?.from).toBe('平面圖 7 號桌下方');
    expect(nearestItem(items, 8, 8)).toBeNull();
  });
});

describe('text', () => {
  it('describes a picked item with its reason and fit', () => {
    const [table, chair] = parseFit(fit).items;
    expect(itemText(table)).toBe('桌子（table）｜確定\n依據：水平面 8\n擬合：跟掃描差 3→2.5 cm、移 0.9 cm、轉 -2.6°、表面離掃描 3.2 cm');
    expect(itemText(chair)).toBe('椅子（chair）｜推測的\n依據：平面圖 7 號桌下方');
    expect(fitText(null)).toBe('');
    expect(fitText({ before_cm: 3, after_cm: 3, shift_cm: 0, turn_deg: 0 })).toBe('跟掃描差 3→3 cm');
  });
});

describe('nearbyItems', () => {
  it('lists items within reach, nearest first, capped', () => {
    const f = parseFit(fit);
    expect(nearbyItems(f.items, 0.5, 0).map((x) => [x.item.type, +x.dist.toFixed(3)])).toEqual([
      ['table', 0.14],
      ['chair', 0.275],
    ]);
    expect(nearbyItems(f.items, 0.5, 0, 0.6, 1)).toHaveLength(1);
    expect(nearbyItems(f.items, 9, 9)).toEqual([]);
  });
});
