import { BoxGeometry, type BufferGeometry, PlaneGeometry, Vector3 } from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { MeshBVH } from 'three-mesh-bvh';
import { describe, expect, it } from 'vitest';
import { DEFAULT_OPTIONS, floorBelow, IDLE, type MoveInput, Player, type PlayerOptions } from '../src/player';

function box(sx: number, sy: number, sz: number, x: number, y: number, z: number): BufferGeometry {
  const g = new BoxGeometry(sx, sy, sz);
  g.translate(x, y, z);
  return g;
}

function world(...parts: BufferGeometry[]): MeshBVH {
  return new MeshBVH(mergeGeometries(parts)!);
}

const floor = () => box(40, 0.2, 40, 0, -0.1, 0); // 頂面 y = 0

function run(p: Player, seconds: number, input: MoveInput = IDLE): void {
  const dt = 1 / 60;
  for (let t = 0; t < seconds; t += dt) p.step(dt, input);
}

const right: MoveInput = { ...IDLE, right: 1, yaw: 0 }; // yaw 0 時右方是 +x

describe('Player', () => {
  it('falls onto the floor and stays there', () => {
    const p = new Player(world(floor()));
    p.teleport(new Vector3(0, 2, 0));
    run(p, 2);
    expect(p.position.y).toBeCloseTo(0, 1);
    expect(p.onGround).toBe(true);
  });

  it('is stopped by a wall', () => {
    const p = new Player(world(floor(), box(0.2, 3, 10, 2, 1.5, 0))); // 牆面在 x = 1.9
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 3, right);
    expect(p.position.x).toBeLessThan(1.9 - 0.3 + 0.02);
    expect(p.position.x).toBeGreaterThan(1.3);
  });

  it('climbs a 15 cm step', () => {
    const p = new Player(world(floor(), box(10, 0.15, 4, 6, 0.075, 0))); // 台階從 x = 1 開始
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 3, right);
    expect(p.position.x).toBeGreaterThan(2);
    expect(p.position.y).toBeCloseTo(0.15, 1);
  });

  it('cannot climb a 50 cm ledge', () => {
    const p = new Player(world(floor(), box(10, 0.5, 4, 6, 0.25, 0)));
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 3, right);
    expect(p.position.x).toBeLessThan(1);
  });

  it('jumps only from the ground', () => {
    const p = new Player(world(floor()));
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 0.5);
    expect(p.onGround).toBe(true);
    p.step(1 / 60, { ...IDLE, jump: true });
    run(p, 0.15);
    expect(p.position.y).toBeGreaterThan(0.3);
  });

  it('flies through walls without gravity', () => {
    const p = new Player(world(floor(), box(0.2, 3, 10, 2, 1.5, 0)));
    p.fly = true;
    p.teleport(new Vector3(0, 1, 0));
    run(p, 1, right);
    expect(p.position.x).toBeGreaterThan(5);
    expect(p.position.y).toBeCloseTo(1, 5);
  });

  it('puts the eye above the feet', () => {
    const p = new Player(null);
    p.teleport(new Vector3(1, 2, 3));
    expect(p.eye().toArray()).toEqual([1, 3.6, 3]);
  });
});

// toBeCloseTo 會把 null 當成 0（null − 0 = 0），地板高度剛好是 0 時 null 也會過；用 expect.closeTo 才會擋掉 null。
const at = (y: number) => expect.closeTo(y, 5);

describe('floorBelow', () => {
  const small = () => box(10, 0.2, 10, 0, -0.1, 0); // 10 m × 10 m，頂面 y = 0

  it('finds the floor under the spawn camera position', () => {
    expect(floorBelow(world(small()), new Vector3(0, 1.3, 0))).toEqual(at(0));
  });

  it('returns null when the spawn is outside the scanned area', () => {
    expect(floorBelow(world(small()), new Vector3(50, 1.3, 0))).toBeNull();
  });

  it('returns null when the floor is further down than maxDrop', () => {
    expect(floorBelow(world(small()), new Vector3(0, 20, 0), 10)).toBeNull();
  });

  it('returns null without a bvh', () => {
    expect(floorBelow(null, new Vector3(0, 1.3, 0))).toBeNull();
  });

  it('defaults maxDrop to 10 m', () => {
    const bvh = world(small());
    expect(floorBelow(bvh, new Vector3(0, 9.9, 0))).toEqual(at(0));
    expect(floorBelow(bvh, new Vector3(0, 10.1, 0))).toBeNull();
  });

  it('honours a larger maxDrop', () => {
    expect(floorBelow(world(small()), new Vector3(0, 20, 0), 25)).toEqual(at(0));
  });

  it('hits a downward-facing surface too (scanned meshes have flipped faces)', () => {
    const g = new PlaneGeometry(10, 10);
    g.rotateX(Math.PI / 2); // 法線朝 −y，從上方往下打會是背面
    g.translate(0, 0.5, 0);
    expect(floorBelow(world(g), new Vector3(0, 1.3, 0))).toEqual(at(0.5));
  });

  it('returns the nearest surface below, not a lower one', () => {
    const bvh = world(small(), box(10, 0.2, 10, 0, -3.1, 0)); // 另一層在 y = −3
    expect(floorBelow(bvh, new Vector3(0, 1.3, 0))).toEqual(at(0));
  });

  it('starts the ray 10 cm above the point, so a point just under the surface still finds it', () => {
    // 點在地板厚度裡（y = −0.05）；射線從 y = 0.05 起跳才會先打到頂面，從點本身起跳會先打到底面（y = −0.2）
    expect(floorBelow(world(small()), new Vector3(0, -0.05, 0))).toEqual(at(0));
  });
});

describe('crouch', () => {
  const board = () => box(2, 0.1, 2, 3, 0.75, 0); // 2 m × 2 m 的板子，底面 y = 0.7，x 從 2 到 4
  const outside = () => new Vector3(0.5, 0.05, 0); // 板子外面（−x 側）

  it('has the default crouch dimensions', () => {
    expect(DEFAULT_OPTIONS).toMatchObject({ crouchHeight: 0.6, crouchEye: 0.5, crouchSpeed: 1.5 });
  });

  it('standing: is stopped by the edge of a board hovering 0.7 m above the floor', () => {
    const p = new Player(world(floor(), board()));
    p.teleport(outside());
    run(p, 3, right);
    expect(p.position.x).toBeLessThan(2 - 0.3 + 0.02);
    expect(p.position.x).toBeGreaterThan(1.5);
  });

  it('crouched: walks in under the same board', () => {
    const p = new Player(world(floor(), board()));
    p.teleport(outside());
    expect(p.setCrouch(true)).toBe(true);
    run(p, 1.8, right);
    expect(p.position.x).toBeGreaterThan(2.3);
    expect(p.position.x).toBeLessThan(3.7);
    expect(p.position.y).toBeCloseTo(0, 1);
    expect(p.onGround).toBe(true);
  });

  it('cannot stand up under the board, stands up again once outside', () => {
    const p = new Player(world(floor(), board()));
    p.teleport(outside());
    p.setCrouch(true);
    run(p, 1.8, right); // 蹲著走進板子下
    expect(p.canStand()).toBe(false);
    expect(p.setCrouch(false)).toBe(true); // 站不起來，回傳的是之後的狀態：還是蹲著
    expect(p.crouched).toBe(true);
    expect(p.height).toBe(0.6);
    run(p, 2, right); // 繼續蹲著往右走出板子（右緣在 x = 4）
    expect(p.position.x).toBeGreaterThan(4.35);
    expect(p.canStand()).toBe(true);
    expect(p.setCrouch(false)).toBe(false);
    expect(p.crouched).toBe(false);
    expect(p.height).toBe(1.7);
  });

  it('shortens the capsule and lowers the eye', () => {
    const p = new Player(null);
    p.teleport(new Vector3(1, 2, 3));
    expect([p.crouched, p.height, p.eyeHeight]).toEqual([false, 1.7, 1.6]);
    expect(p.setCrouch(true)).toBe(true);
    expect([p.crouched, p.height, p.eyeHeight]).toEqual([true, 0.6, 0.5]);
    expect(p.eye().toArray()).toEqual([1, 2.5, 3]);
    expect(p.setCrouch(false)).toBe(false);
    expect(p.eye().toArray()).toEqual([1, 3.6, 3]);
  });

  it('crouching always succeeds, even where standing would not fit', () => {
    const p = new Player(world(floor(), board()));
    p.fly = true; // 飛行不碰撞，站著也能卡進板子裡
    p.teleport(new Vector3(3, 0, 0)); // 板子正下方
    expect(p.canStand()).toBe(false);
    expect(p.setCrouch(true)).toBe(true);
    expect(p.crouched).toBe(true);
  });

  it('exposes the capsule radius', () => {
    expect(new Player(null).radius).toBe(0.3);
    expect(new Player(null, { radius: 0.25 }).radius).toBe(0.25);
  });

  it('exposes crouched as read-only', () => {
    const p = new Player(null);
    expect(() => {
      // @ts-expect-error crouched 只能靠 setCrouch 改
      p.crouched = true;
    }).toThrow(TypeError);
    expect(p.crouched).toBe(false);
  });

  it('walks at crouch speed and shift does not make it run', () => {
    const walk = new Player(world(floor()));
    const sprint = new Player(world(floor()));
    for (const p of [walk, sprint]) {
      p.teleport(new Vector3(0, 0.05, 0));
      run(p, 0.5);
      p.setCrouch(true);
    }
    run(walk, 1, right);
    run(sprint, 1, { ...right, run: true });
    expect(walk.position.x).toBeCloseTo(1.5, 1);
    expect(sprint.position.x).toBeCloseTo(walk.position.x, 6);
  });

  it('jumps as high as when standing', () => {
    const apex = (crouch: boolean): number => {
      const p = new Player(world(floor()));
      p.teleport(new Vector3(0, 0.05, 0));
      run(p, 0.5);
      p.setCrouch(crouch);
      p.step(1 / 60, { ...IDLE, jump: true });
      let top = 0;
      for (let i = 0; i < 60; i++) {
        p.step(1 / 60, IDLE);
        top = Math.max(top, p.position.y);
      }
      return top;
    };
    expect(apex(false)).toBeCloseTo(0.9, 1);
    expect(apex(true)).toBeCloseTo(apex(false), 2);
  });

  it('stands up again on teleport', () => {
    const p = new Player(null);
    p.setCrouch(true);
    p.teleport(new Vector3());
    expect(p.crouched).toBe(false);
    expect(p.height).toBe(1.7);
  });

  it('can always stand without a bvh', () => {
    const p = new Player(null);
    expect(p.canStand()).toBe(true);
    p.setCrouch(true);
    expect(p.setCrouch(false)).toBe(false);
  });
});

describe('jumping onto a table', () => {
  const table = () => box(1, 0.75, 1, 1.5, 0.375, 0); // 1 m × 1 m，x 從 1 到 2，頂面 y = 0.75

  it('cannot simply walk onto a 75 cm table', () => {
    const p = new Player(world(floor(), table()));
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 3, right);
    expect(p.position.x).toBeLessThan(1 - 0.3 + 0.02);
    expect(p.position.y).toBeCloseTo(0, 1);
  });

  it('jumps onto it while walking forward and stands on top', () => {
    const p = new Player(world(floor(), table()));
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 0.5); // 先站穩
    p.step(1 / 60, { ...right, jump: true }); // 起跳同時往前走
    for (let i = 0; i < 120 && !(p.onGround && p.position.y > 0.5); i++) p.step(1 / 60, right); // 走到落在桌面上
    run(p, 1); // 放開方向鍵
    expect(p.onGround).toBe(true);
    expect(p.position.y).toBeCloseTo(0.75, 1);
    expect(p.position.x).toBeGreaterThan(1);
    expect(p.position.x).toBeLessThan(2);
  });
});

describe('jump timing (coyote time and jump buffer)', () => {
  const frame = 1 / 60;
  const press: MoveInput = { ...IDLE, jump: true };
  const platform = () => box(4, 1, 4, 0, 0.5, 0); // 頂面 y = 1，x 從 −2 到 2

  /** 站在平台上往右走，走到 onGround 第一次變 false（剛走出邊緣）那一格為止。 */
  function justOffTheLedge(opts: Partial<PlayerOptions> = {}): Player {
    const p = new Player(world(floor(), platform()), opts);
    p.teleport(new Vector3(0, 1.05, 0));
    run(p, 0.5);
    expect(p.onGround).toBe(true);
    for (let i = 0; i < 240 && p.onGround; i++) p.step(frame, right);
    expect(p.onGround).toBe(false);
    return p;
  }

  /** 從 0.5 m 高掉下來（約 0.22 s 著地），第 pressFrame 格按一格跳，之後放開；回傳 0.35 s 內有沒有往上衝過。 */
  function dropAndPress(pressFrame: number, opts: Partial<PlayerOptions> = {}): boolean {
    const p = new Player(world(floor()), opts);
    p.teleport(new Vector3(0, 0.5, 0));
    let rose = false;
    for (let i = 0; i < 21; i++) {
      p.step(frame, i === pressFrame ? press : IDLE);
      if (p.velocity.y > 0) rose = true;
    }
    return rose;
  }

  it('has 0.1 s of coyote time and 0.1 s of jump buffer by default', () => {
    expect(DEFAULT_OPTIONS).toMatchObject({ coyoteTime: 0.1, jumpBuffer: 0.1 });
  });

  it('still jumps 0.05 s after walking off a ledge', () => {
    const p = justOffTheLedge();
    for (let i = 0; i < 2; i++) p.step(frame, right);
    p.step(frame, { ...right, jump: true });
    expect(p.velocity.y).toBeGreaterThan(0);
  });

  it('does not jump from a ledge 0.2 s after leaving it', () => {
    const p = justOffTheLedge();
    for (let i = 0; i < 11; i++) p.step(frame, right);
    p.step(frame, { ...right, jump: true });
    expect(p.velocity.y).toBeLessThan(0);
  });

  it('coyoteTime 0 gives the old rule back: no jump once off the ledge', () => {
    const p = justOffTheLedge({ coyoteTime: 0 });
    for (let i = 0; i < 2; i++) p.step(frame, right);
    p.step(frame, { ...right, jump: true });
    expect(p.velocity.y).toBeLessThan(0);
  });

  it('still jumps from solid ground with both timers at 0', () => {
    const p = new Player(world(floor()), { coyoteTime: 0, jumpBuffer: 0 });
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 0.5);
    p.step(frame, press);
    expect(p.velocity.y).toBeGreaterThan(0);
  });

  it('cannot jump in mid-air after a teleport', () => {
    const p = new Player(world(floor()));
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 0.5); // 先站穩，土狼時間是滿的
    p.teleport(new Vector3(0, 3, 0)); // 瞬間移到離地 3 m
    for (let i = 0; i < 6; i++) p.step(frame, press); // 按住跳 0.1 s
    expect(p.velocity.y).toBeLessThan(0);
  });

  it('cannot jump in mid-air after switching fly off', () => {
    const p = new Player(world(floor()));
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 0.5); // 先站穩，土狼時間是滿的
    p.fly = true;
    for (let i = 0; i < 8; i++) p.step(frame, { ...IDLE, up: 1 }); // 飛到約 1 m 高
    p.fly = false;
    for (let i = 0; i < 3; i++) p.step(frame, press);
    expect(p.velocity.y).toBeLessThan(0);
  });

  it('buffers a jump pressed 0.05 s before landing, even though the key was already released', () => {
    expect(dropAndPress(10)).toBe(true);
  });

  it('forgets a jump pressed more than 0.1 s before landing', () => {
    expect(dropAndPress(0)).toBe(false);
  });

  it('jumpBuffer 0 gives the old rule back: an early press is lost', () => {
    expect(dropAndPress(10, { jumpBuffer: 0 })).toBe(false);
  });

  it('allows only one jump per flight: pressing again right after take-off adds nothing', () => {
    const p = new Player(world(floor()));
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 0.5);
    p.step(frame, press);
    p.step(frame, IDLE);
    p.step(frame, press); // 起跳後 0.033 s 再按
    expect(p.velocity.y).toBeLessThan(5.2); // 沒有二段跳：6 − 20 × 0.05 = 5.0；二段跳會是 5.67
  });

  it('holding jump hops again the moment it lands', () => {
    const p = new Player(world(floor()));
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 0.5);
    let secondApex = 0;
    for (let i = 0; i < 80; i++) {
      p.step(frame, press);
      if (i >= 45 && i < 70) secondApex = Math.max(secondApex, p.position.y); // 0.75–1.17 s：第一跳已經落地（約 0.6 s），這段是第二跳
    }
    expect(secondApex).toBeCloseTo(0.9, 1);
  });

  it('holding jump through the whole flight keeps the first apex at about 0.9 m', () => {
    const p = new Player(world(floor()));
    p.teleport(new Vector3(0, 0.05, 0));
    run(p, 0.5);
    let top = 0;
    for (let i = 0; i < 40; i++) {
      p.step(frame, press);
      top = Math.max(top, p.position.y);
    }
    expect(top).toBeCloseTo(0.9, 1);
  });
});
