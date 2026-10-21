import { Color, HemisphereLight, type Object3D, PointLight, type Scene, WebGLRenderer } from 'three';
import type { SceneJson } from './types';

/** 走動模式與導覽影片共用的畫面設定：背景色、反鋸齒（其餘色彩空間、tone mapping 用 three 的預設）。 */
export const BACKGROUND = 0x202428;

export function makeRenderer(opts: { preserveDrawingBuffer?: boolean } = {}): WebGLRenderer {
  return new WebGLRenderer({ antialias: true, ...opts });
}

export function setBackground(scene: Scene): void {
  scene.background = new Color(BACKGROUND);
}

/** 遊戲版（lit）沒有烘進去的光影：天光＋地面反光打底，scene.json 的 lights（吊燈位置）放點光源。baked 不打燈。 */
export function sceneLights(info: SceneJson): Object3D[] {
  if (info.shading !== 'lit') return [];
  const out: Object3D[] = [new HemisphereLight(0xffffff, 0x8a7a66, 1.0)];
  for (const p of info.lights ?? []) {
    const l = new PointLight(0xfff2e0, 4, 7, 1.5);
    l.position.set(...p);
    out.push(l);
  }
  return out;
}
