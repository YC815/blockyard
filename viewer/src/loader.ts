import {
  BufferAttribute,
  BufferGeometry,
  DoubleSide,
  type Group,
  type Light,
  type Material,
  type Mesh,
  MeshBasicMaterial,
  type Object3D,
  type Texture,
} from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { MeshBVH } from 'three-mesh-bvh';
import { parseSceneJson, type SceneJson } from './types';

export interface LoadedScene {
  info: SceneJson;
  render: Group;
  bvh: MeshBVH;
}

export async function loadScene(base: string, onProgress?: (msg: string) => void): Promise<LoadedScene> {
  const res = await fetch(`${base}/scene.json`);
  if (!res.ok) throw new Error(`讀不到 ${base}/scene.json（HTTP ${res.status}）`);
  const info = parseSceneJson(await res.json());
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  onProgress?.('載入場景網格…');
  const render = (await loader.loadAsync(`${base}/${info.render}`)).scene;
  dropLights(render);
  if (info.shading === 'lit') doubleSided(render);
  else toUnlit(render);
  onProgress?.('載入碰撞網格…');
  const collision = (await loader.loadAsync(`${base}/${info.collision}`)).scene;
  const bvh = new MeshBVH(collisionGeometryFrom(collision));
  return { info, render, bvh };
}

/** 遊戲版的 scene.glb 帶著給遊戲引擎用的點光源；網頁照 scene.json 的 lights 自己打燈，拿掉免得亮兩倍。 */
export function dropLights(root: Object3D): void {
  const lights: Object3D[] = [];
  root.traverse((o) => {
    if ((o as Light).isLight) lights.push(o);
  });
  for (const l of lights) l.removeFromParent();
}

/** 遊戲版（lit）：保留材質受光照，只改成雙面（理由同 toUnlit）。 */
export function doubleSided(root: Object3D): void {
  root.traverse((o) => {
    const mesh = o as Mesh;
    if (mesh.isMesh) (mesh.material as Material).side = DoubleSide;
  });
}

/** 掃描貼圖已經帶著現場光影：一律改成不受光照的材質。 */
export function toUnlit(root: Object3D): void {
  root.traverse((o) => {
    const mesh = o as Mesh;
    if (!mesh.isMesh) return;
    const old = mesh.material as Material & { map?: Texture | null };
    mesh.material = new MeshBasicMaterial({
      map: old.map ?? null,
      vertexColors: mesh.geometry.getAttribute('color') !== undefined,
      // 碰撞、floorBelow、boomPosition 都不分正反面；只從上方掃到的桌面，蹲到桌下往上看若被背面剔除會變透明，卻擋得住人。
      side: DoubleSide,
    });
    old.dispose();
  });
}

/** 把所有 mesh 套上世界座標後合併成只有 position（Float32）的幾何，給 BVH 用。 */
export function collisionGeometryFrom(root: Object3D): BufferGeometry {
  root.updateMatrixWorld(true);
  const parts: BufferGeometry[] = [];
  root.traverse((o) => {
    const mesh = o as Mesh;
    if (!mesh.isMesh) return;
    const src = mesh.geometry.getAttribute('position');
    const pos = new Float32Array(src.count * 3);
    for (let i = 0; i < src.count; i++) {
      pos[i * 3] = src.getX(i);
      pos[i * 3 + 1] = src.getY(i);
      pos[i * 3 + 2] = src.getZ(i);
    }
    const g = new BufferGeometry();
    g.setAttribute('position', new BufferAttribute(pos, 3));
    if (mesh.geometry.index) g.setIndex(mesh.geometry.index.clone());
    g.applyMatrix4(mesh.matrixWorld);
    parts.push(g);
  });
  if (parts.length === 0) throw new Error('碰撞網格是空的');
  const allIndexed = parts.every((g) => g.index !== null);
  const merged = mergeGeometries(allIndexed ? parts : parts.map((g) => (g.index ? g.toNonIndexed() : g)), false);
  if (!merged) throw new Error('碰撞網格合併失敗');
  return merged;
}
