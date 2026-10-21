// 導覽影片逐幀渲染（scripts/tour-render.mjs 用無頭 Chrome 開 tour-render.html?base=…&w=…&h=…&fx=…&cx=…&cy=…）。
// 載入、打光、renderer 設定都跟走動模式（main.ts）同一套，畫面一樣。
import { Matrix4, PerspectiveCamera, Scene } from 'three';
import { makeRenderer, sceneLights, setBackground } from './lights';
import { loadScene } from './loader';

/** tour.py 的 c2w 是 OpenCV 相機（x 右、y 下、看 +z）；three 的相機看 −z、y 上：右乘 diag(1, −1, −1, 1)。 */
const CV2GL = new Matrix4().makeScale(1, -1, -1);

declare global {
  interface Window {
    /** 場景載好、第一幀畫過（shader 編好、貼圖上傳）就 resolve；回傳 GPU 名稱 */
    tourReady: Promise<string>;
    /** 一幀：c2w（4×4，列優先）→ JPEG 的 data URL */
    renderFrame: (c2w: number[][]) => string;
  }
}

const q = new URLSearchParams(location.search);
const num = (k: string): number => {
  const v = Number(q.get(k));
  if (!Number.isFinite(v) || v <= 0) throw new Error(`網址參數 ${k} 不對：${q.get(k)}`);
  return v;
};

async function setup(): Promise<string> {
  const base = q.get('base');
  if (!base) throw new Error('缺網址參數 base');
  const [W, H, fx] = [num('w'), num('h'), num('fx')];
  const cx = Number(q.get('cx') ?? W / 2);
  const cy = Number(q.get('cy') ?? H / 2);

  const renderer = makeRenderer({ preserveDrawingBuffer: true });
  renderer.setPixelRatio(1); // 輸出就是影片的解析度
  renderer.setSize(W, H);
  document.body.append(renderer.domElement);
  const scene = new Scene();
  setBackground(scene);
  const loaded = await loadScene(base);
  scene.add(loaded.render, ...sceneLights(loaded.info));

  const camera = new PerspectiveCamera((2 * Math.atan(H / 2 / fx) * 180) / Math.PI, W / H, 0.05, 500);
  camera.setViewOffset(W, H, W / 2 - cx, H / 2 - cy, W, H); // 主點不在中心才有偏移（tour.py 一律在中心）
  const m = new Matrix4();
  window.renderFrame = (c2w) => {
    m.set(...(c2w.flat() as Parameters<Matrix4['set']>)).multiply(CV2GL);
    m.decompose(camera.position, camera.quaternion, camera.scale);
    renderer.render(scene, camera);
    return renderer.domElement.toDataURL('image/jpeg', 0.95);
  };
  renderer.render(scene, camera);

  const gl = renderer.getContext();
  const dbg = gl.getExtension('WEBGL_debug_renderer_info');
  return String(dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER));
}

window.tourReady = setup();
