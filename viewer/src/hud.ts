import type { Vector3 } from 'three';
import { DEFAULT_OPTIONS } from './player';

const JUMP_HEIGHT = DEFAULT_OPTIONS.jumpSpeed ** 2 / (2 * DEFAULT_OPTIONS.gravity);

export const HELP = [
  '點畫面開始（滑鼠鎖定，Esc 放開）',
  `WASD 移動｜Shift 跑｜Space 跳（約 ${JUMP_HEIGHT.toFixed(1)} m 高）`,
  'C 蹲下／站起｜V 切換第一／第三人稱',
  'F 飛行／走路（飛行時 E 上、Q 下）',
  'R 回出生點｜H 隱藏說明',
].join('\n');

export interface HudFrame {
  pos: Vector3;
  fly: boolean;
  triangles: number;
  thirdPerson: boolean;
  crouched: boolean;
  /** 碰撞膠囊目前的總高與半徑（公尺） */
  height: number;
  radius: number;
}

const meters = (x: number) => String(+x.toFixed(2));

export function infoText(fps: number, s: HudFrame): string {
  return (
    `${fps.toFixed(0)} fps｜${(s.triangles / 1000).toFixed(0)}k 三角形｜${s.fly ? '飛行' : '走路'}｜` +
    `${s.thirdPerson ? '第三人稱' : '第一人稱'}｜${s.crouched ? '蹲' : '站'}\n` +
    `座標 ${s.pos.x.toFixed(1)}, ${s.pos.y.toFixed(1)}, ${s.pos.z.toFixed(1)}\n` +
    `碰撞體 高 ${meters(s.height)} m 半徑 ${meters(s.radius)} m`
  );
}

export class Hud {
  private readonly info = document.createElement('div');
  private readonly help = document.createElement('div');
  private readonly center = document.createElement('div');
  private frames = 0;
  private lastT = 0;
  private base = '';
  private timer: ReturnType<typeof setTimeout> | undefined;

  constructor(root: HTMLElement) {
    this.help.className = 'help';
    this.help.textContent = HELP;
    this.center.id = 'center';
    root.append(this.info, this.help);
    document.body.append(this.center);
  }

  status(msg: string): void {
    clearTimeout(this.timer);
    this.base = msg;
    this.center.textContent = msg;
  }

  /** 螢幕中央跳一句短提示，時間到回到 status() 最後設的那句。 */
  flash(msg: string, ms = 1500): void {
    clearTimeout(this.timer);
    this.center.textContent = msg;
    this.timer = setTimeout(() => {
      this.center.textContent = this.base;
    }, ms);
  }

  toggleHelp(): void {
    this.help.hidden = !this.help.hidden;
  }

  frame(now: number, s: HudFrame): void {
    this.frames++;
    if (now - this.lastT < 500) return;
    const fps = (this.frames * 1000) / (now - this.lastT);
    this.frames = 0;
    this.lastT = now;
    this.info.textContent = infoText(fps, s);
  }
}

export function renderSceneList(root: HTMLElement, names: string[]): void {
  const list = document.createElement('div');
  list.id = 'list';
  const title = document.createElement('h2');
  title.textContent = names.length ? '選擇場景' : '還沒有場景：先跑 scan build（輸出在 data/build/）';
  list.append(title);
  for (const n of names) {
    const a = document.createElement('a');
    a.href = `?scene=${encodeURIComponent(n)}`;
    a.textContent = n;
    list.append(a);
  }
  root.append(list);
}
