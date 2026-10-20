import { Vector3 } from 'three';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { HELP, Hud, infoText } from '../src/hud';

const base = {
  pos: new Vector3(1, 2.2, -3),
  fly: false,
  triangles: 72000,
  thirdPerson: false,
  crouched: false,
  height: 1.7,
  radius: 0.3,
};

describe('infoText', () => {
  it('shows fps, triangles, mode, view, posture, position and collider size', () => {
    const lines = infoText(60, base).split('\n');
    expect(lines[0]).toContain('60 fps');
    expect(lines[0]).toContain('72k 三角形');
    expect(lines[0]).toContain('走路');
    expect(lines[0]).toContain('第一人稱');
    expect(lines[0]).toContain('站');
    expect(lines[1]).toBe('座標 1.0, 2.2, -3.0');
    expect(lines[2]).toBe('碰撞體 高 1.7 m 半徑 0.3 m');
  });

  it('switches labels for flying, third person and crouching', () => {
    const text = infoText(30, { ...base, fly: true, thirdPerson: true, crouched: true, height: 0.6 });
    expect(text).toContain('飛行');
    expect(text).toContain('第三人稱');
    expect(text).toContain('蹲');
    expect(text).toContain('碰撞體 高 0.6 m 半徑 0.3 m');
    expect(text).not.toContain('走路');
    expect(text).not.toContain('第一人稱');
    expect(text).not.toContain('站');
  });

  it('shows which version is on screen for game versions only', () => {
    expect(infoText(60, { ...base, version: '掃描版' }).split('\n')[0]).toMatch(/｜掃描版$/);
    expect(infoText(60, base)).not.toContain('版');
  });
});

describe('HELP', () => {
  it('lists the view, crouch and jump keys', () => {
    expect(HELP).toContain('V 切換第一／第三人稱');
    expect(HELP).toContain('C 蹲下／站起');
    expect(HELP).toContain('Space 跳（約 0.9 m 高）');
  });
});

describe('Hud notices', () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  function hudWithFakeDom() {
    const made: { textContent: string }[] = [];
    vi.stubGlobal('document', {
      createElement: () => {
        const e = { textContent: '', className: '', id: '', hidden: false, append: vi.fn() };
        made.push(e);
        return e;
      },
      body: { append: vi.fn() },
    });
    vi.useFakeTimers();
    const hud = new Hud({ append: vi.fn() } as unknown as HTMLElement);
    return { hud, center: made[2] }; // 建構順序：info、help、center
  }

  it('flash shows a short notice and then goes back to the status line', () => {
    const { hud, center } = hudWithFakeDom();
    hud.status('點畫面開始');
    hud.flash('上方有東西，站不起來', 1500);
    expect(center.textContent).toBe('上方有東西，站不起來');
    vi.advanceTimersByTime(1499);
    expect(center.textContent).toBe('上方有東西，站不起來');
    vi.advanceTimersByTime(1);
    expect(center.textContent).toBe('點畫面開始');
  });

  it('a newer status replaces the notice and is what comes back later', () => {
    const { hud, center } = hudWithFakeDom();
    hud.status('A');
    hud.flash('notice', 1000);
    hud.status('B');
    expect(center.textContent).toBe('B');
    vi.advanceTimersByTime(5000);
    expect(center.textContent).toBe('B');
  });
});

describe('Hud extra help', () => {
  afterEach(() => vi.unstubAllGlobals());
  it('appends game-version keys after the usual help', () => {
    const made: { textContent: string }[] = [];
    vi.stubGlobal('document', {
      createElement: () => {
        const e = { textContent: '', className: '', id: '', hidden: false, append: vi.fn() };
        made.push(e);
        return e;
      },
      body: { append: vi.fn() },
    });
    const hud = new Hud({ append: vi.fn() } as unknown as HTMLElement);
    hud.addHelp('G 切換遊戲版／掃描版');
    expect(made[1].textContent).toBe(`${HELP}\nG 切換遊戲版／掃描版`);
  });
});
