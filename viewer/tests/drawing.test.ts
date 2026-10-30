import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { blankDrawing, checkDrawing, gameDir, hasDrawingScene, loadDrawing, saveDrawing } from '../drawing';

const projects = mkdtempSync(path.join(os.tmpdir(), 'drawing-'));
mkdirSync(path.join(projects, '學校'), { recursive: true });

describe('gameDir', () => {
  it('rejects names that escape the folder or projects that do not exist', () => {
    expect(() => gameDir(projects, '學校', '../x')).toThrow('遊戲版名');
    expect(() => gameDir(projects, '學校', 'a/b')).toThrow();
    expect(() => gameDir(projects, '../學校', 'x')).toThrow('專案名');
    expect(() => gameDir(projects, '沒有', 'x')).toThrow('沒有專案');
    expect(() => gameDir(projects, '學校', undefined)).toThrow();
  });
});

describe('save and load', () => {
  const d = { ...blankDrawing('教師辦公室'), room: [[0, 0], [4, 0], [4, 3], [0, 3]], labels: [{ p: [1, 1], text: 'x' }, { bad: 1 }] };
  it('GET on a missing game gives a blank drawing without creating the folder', () => {
    const dir = gameDir(projects, '學校', '教師辦公室');
    const r = loadDrawing(dir, '教師辦公室');
    expect(r.exists).toBe(false);
    expect(r.drawing.scene).toBe('教師辦公室');
    expect(existsSync(dir)).toBe(false);
  });
  it('POST creates the folder, writes atomically and reads back', () => {
    saveDrawing(projects, '學校', '教師辦公室', d);
    const dir = path.join(projects, '學校/遊戲版/教師辦公室');
    expect(existsSync(path.join(dir, 'drawing.json.tmp'))).toBe(false);
    const saved = JSON.parse(readFileSync(path.join(dir, 'drawing.json'), 'utf8'));
    expect(saved.labels).toEqual([{ p: [1, 1], text: 'x' }]);
    expect(loadDrawing(dir, '教師辦公室').exists).toBe(true);
    expect(hasDrawingScene(projects, '學校', '教師辦公室')).toBe(true);
    expect(hasDrawingScene(projects, '學校', '別的')).toBe(false);
  });
  it('rejects bad shapes and bad names', () => {
    expect(() => saveDrawing(projects, '學校', '../x', d)).toThrow();
    expect(() => checkDrawing({ ...d, version: 2 })).toThrow();
    expect(() => checkDrawing({ ...d, room: [[0]] })).toThrow();
    expect(() => checkDrawing(null)).toThrow();
  });
  it('reads ref/plan.json only when plan.png exists', () => {
    const dir = path.join(projects, '學校/遊戲版/教師辦公室');
    mkdirSync(path.join(dir, 'ref'), { recursive: true });
    writeFileSync(path.join(dir, 'ref/plan.json'), JSON.stringify({ u0: -1, v0: -2, ppm: 50, yaw_deg: 3, scene: 's' }));
    expect(loadDrawing(dir, 'g').plan).toBeNull();
    writeFileSync(path.join(dir, 'ref/plan.png'), 'x');
    expect(loadDrawing(dir, 'g').plan).toEqual({ u0: -1, v0: -2, ppm: 50, yaw_deg: 3, scene: 's' });
  });
});
