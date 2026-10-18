import { describe, expect, it } from 'vitest';
import { readMove } from '../src/input';

const keys = (...codes: string[]) => ({ has: (c: string) => codes.includes(c) });

describe('readMove', () => {
  it('maps WASD, shift and space', () => {
    expect(readMove(keys('KeyW', 'KeyD', 'ShiftLeft'), 0.5)).toEqual({ forward: 1, right: 1, up: 0, run: true, jump: false, yaw: 0.5 });
    expect(readMove(keys('KeyS', 'KeyA', 'Space'), 0)).toMatchObject({ forward: -1, right: -1, up: 1, jump: true });
    expect(readMove(keys('KeyQ'), 0).up).toBe(-1);
  });
});
