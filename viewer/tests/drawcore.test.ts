import { describe, expect, it } from 'vitest';
import {
  type Drawing,
  fitBox,
  findLoop,
  fromDrawing,
  History,
  lineToPlacement,
  niceScale,
  normalizeDrawing,
  placementToLine,
  type Pt,
  snapPoint,
  toDrawing,
  toScreen,
  toWorld,
  zoomAt,
} from '../src/drawcore';

const meta = { scene: '教師辦公室', yaw_deg: 12, colors: { wall: [1, 1, 1], floor: [0.5, 0.5, 0.5] } as Drawing['colors'] };

describe('view', () => {
  it('toScreen and toWorld are inverses', () => {
    const v = { ox: 3, oy: -2, scale: 40 };
    const p: Pt = [5.25, 1.5];
    expect(toWorld(v, toScreen(v, p))).toEqual(p);
  });
  it('zoomAt keeps the anchor point fixed and clamps', () => {
    const v = { ox: 0, oy: 0, scale: 50 };
    const w = toWorld(v, [200, 100]);
    const z = zoomAt(v, [200, 100], 2);
    expect(z.scale).toBe(100);
    expect(toWorld(z, [200, 100])[0]).toBeCloseTo(w[0]);
    expect(zoomAt(v, [0, 0], 1000).scale).toBe(400);
    expect(zoomAt(v, [0, 0], 0.0001).scale).toBe(8);
  });
  it('fitBox centers the box', () => {
    const v = fitBox({ u0: 0, v0: 0, u1: 10, v1: 5 }, 1000, 500);
    const c = toWorld(v, [500, 250]);
    expect(c[0]).toBeCloseTo(5);
    expect(c[1]).toBeCloseTo(2.5);
  });
  it('niceScale picks 1/2/5 meters', () => {
    expect([1, 2, 5, 10, 20].includes(niceScale(60).meters)).toBe(true);
    expect(niceScale(60).px).toBeCloseTo(niceScale(60).meters * 60);
  });
});

describe('snapPoint', () => {
  const verts: Pt[] = [[1.03, 2.04]];
  it('snaps to a nearby vertex first', () => {
    expect(snapPoint([1.1, 2.1], { vertices: verts, grid: 0.1 })).toEqual([1.03, 2.04]);
  });
  it('falls back to the 10 cm grid, or 1 cm when grid is off', () => {
    expect(snapPoint([3.14, 4.96], { vertices: verts, grid: 0.1 })).toEqual([3.1, 5]);
    expect(snapPoint([3.14159, 4.9611], { vertices: verts, grid: null })).toEqual([3.14, 4.96]);
  });
  it('shift locks the angle to 15 degrees from the start', () => {
    const p = snapPoint([5, 0.2], { vertices: [], from: [0, 0], lock15: true, grid: 0.1 });
    expect(p[0]).toBeCloseTo(5, 1);
    expect(p[1]).toBeCloseTo(0, 1);
    const q = snapPoint([3, 3.2], { vertices: [], from: [0, 0], lock15: true, grid: 0.1 });
    expect(q[0]).toBeCloseTo(q[1], 1);
  });
});

describe('line <-> placement', () => {
  it('a->b to center, rot and width', () => {
    expect(lineToPlacement([0, 0], [2, 0])).toEqual({ u: 1, v: 0, rot: 0, width: 2 });
    expect(lineToPlacement([1, 1], [1, 3])).toEqual({ u: 1, v: 2, rot: 90, width: 2 });
    expect(lineToPlacement([2, 0], [0, 0]).rot).toBe(180);
  });
  it('round-trips', () => {
    const [a, b] = placementToLine(1.5, 2, -90, 1.2);
    expect(a).toEqual([1.5, 2.6]);
    expect(b).toEqual([1.5, 1.4]);
    expect(lineToPlacement(a, b)).toEqual({ u: 1.5, v: 2, rot: -90, width: 1.2 });
  });
});

describe('toDrawing / fromDrawing', () => {
  const state = {
    room: [[0, 0], [4, 0], [4, 3], [0, 3]] as Pt[],
    items: [
      { type: 'wall', a: [0, 0], b: [4, 0] },
      { type: 'partition', a: [2, 0], b: [2, 2] },
      { type: 'door', a: [2.6, 3], b: [3.5, 3], style: 'glass', hinge: 'right', height: 2.1 },
      { type: 'line', kind: 'desk', a: [1, 1], b: [2.4, 1], depth: 0.7, height: 0.74 },
      { type: 'point', kind: 'chair', p: [1.7, 1.6], rot: 180, width: 0.47, depth: 0.5, height: 0.88 },
      { type: 'label', p: [2, 1.5], text: '王老師' },
    ],
  } as const;
  const d = toDrawing(JSON.parse(JSON.stringify(state)), meta);
  it('maps each type to the contract fields', () => {
    expect(d.version).toBe(1);
    expect(d.partitions.map((p) => [p.id, p.thickness])).toEqual([['wall1', 0.12], ['wall2', 0.05]]);
    expect(d.doors[0]).toMatchObject({ id: 'glassdoor1', u: 3.05, v: 3, rot: 0, width: 0.9, hinge: 'right', style: 'glass' });
    expect(d.items[0]).toMatchObject({ id: 'desk_1', kind: 'desk', u: 1.7, v: 1, rot: 0, width: 1.4, depth: 0.7 });
    expect(d.items[1]).toMatchObject({ id: 'chair_1', u: 1.7, v: 1.6, rot: 180 });
    expect(d.labels).toEqual([{ p: [2, 1.5], text: '王老師' }]);
    expect(d.scene).toBe('教師辦公室');
  });
  it('survives JSON and comes back as the same lines', () => {
    const back = fromDrawing(normalizeDrawing(JSON.parse(JSON.stringify(d))));
    expect(back.room).toEqual(state.room);
    expect(back.items.map((i) => i.type)).toEqual(['wall', 'partition', 'door', 'line', 'point', 'label']);
    expect(toDrawing(back, meta)).toEqual(d);
  });
});

describe('normalizeDrawing', () => {
  it('fills defaults and drops broken entries', () => {
    const n = normalizeDrawing({ scene: 's', room: [[0, 0], 'x'], partitions: [{ a: [0, 0] }], items: [{ kind: 'sofa', u: 1, v: 2 }, { u: 1 }], labels: [{ p: [1, 1] }] });
    expect(n.room).toEqual([[0, 0]]);
    expect(n.partitions).toEqual([]);
    expect(n.items).toHaveLength(1);
    expect(n.items[0]).toMatchObject({ width: 1.8, depth: 0.85, height: 0.85, rot: 0 });
    expect(n.labels).toEqual([]);
    expect(n.colors.wall).toHaveLength(3);
  });
});

describe('findLoop', () => {
  const sq: [Pt, Pt][] = [[[0, 0], [4, 0]], [[4, 0], [4, 3]], [[4, 3], [0, 3]], [[0, 3], [0, 0]]];
  it('finds a closed room from walls and ignores dangling walls', () => {
    const loop = findLoop([...sq, [[4, 0], [6, 0]]]);
    expect(loop).toHaveLength(4);
  });
  it('picks the largest loop and returns null when open', () => {
    expect(findLoop([...sq, [[0, 0], [2, 0]], [[2, 0], [2, 3]], [[2, 3], [0, 3]]])).toHaveLength(4);
    expect(findLoop(sq.slice(0, 3))).toBeNull();
  });
  it('joins endpoints that are a few cm apart', () => {
    expect(findLoop([[[0, 0], [4, 0]], [[4.02, 0.01], [4, 3]], [[4, 3.01], [0, 3]], [[0.01, 3], [0, 0]]])).toHaveLength(4);
  });
});

describe('History', () => {
  it('undo, redo, and drops the redo branch on push', () => {
    const h = new History('a');
    expect(h.push('a')).toBe(false);
    h.push('b');
    h.push('c');
    expect(h.undo()).toBe('b');
    expect(h.undo()).toBe('a');
    expect(h.undo()).toBeNull();
    expect(h.redo()).toBe('b');
    h.push('d');
    expect(h.redo()).toBeNull();
    expect(h.current).toBe('d');
  });
});
