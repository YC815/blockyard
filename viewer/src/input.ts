import type { MoveInput } from './player';

export interface KeyState {
  has(code: string): boolean;
}

export class Keys implements KeyState {
  private readonly down = new Set<string>();

  constructor(target: Window) {
    target.addEventListener('keydown', (e) => this.down.add(e.code));
    target.addEventListener('keyup', (e) => this.down.delete(e.code));
    target.addEventListener('blur', () => this.down.clear());
  }

  has(code: string): boolean {
    return this.down.has(code);
  }
}

const axis = (k: KeyState, neg: string, pos: string) => (k.has(pos) ? 1 : 0) - (k.has(neg) ? 1 : 0);

export function readMove(k: KeyState, yaw: number): MoveInput {
  return {
    forward: axis(k, 'KeyS', 'KeyW'),
    right: axis(k, 'KeyA', 'KeyD'),
    up: axis(k, 'KeyQ', 'KeyE') || (k.has('Space') ? 1 : 0),
    run: k.has('ShiftLeft') || k.has('ShiftRight'),
    jump: k.has('Space'),
    yaw,
  };
}
