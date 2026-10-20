export type Vec3 = [number, number, number];

export interface SceneJson {
  version: 1;
  name: string;
  up: '+Y';
  unit: 'm';
  render: string;
  collision: string;
  spawn: { position: Vec3; yaw: number };
  bounds: { min: Vec3; max: Vec3 };
  tiles: { name: string; min: Vec3; max: Vec3; faces: number }[];
  stats?: Record<string, number>;
  /** baked（預設）：掃描貼圖已帶現場光影，一律無光照顯示；lit：遊戲版的乾淨幾何，保留材質並打燈。 */
  shading?: 'baked' | 'lit';
  /** lit 時的點光源位置（例如吊燈），世界座標。 */
  lights?: Vec3[];
  /** 遊戲版：用哪個掃描做的（相對專案資料夾的「段/<段>」或「場景/<場景>」），兩者同一套座標。舊的遊戲版沒有。 */
  source?: string;
}

const bad = (msg: string) => new Error(`scene.json 格式錯誤：${msg}`);

function isVec3(v: unknown): v is Vec3 {
  return Array.isArray(v) && v.length === 3 && v.every((x) => typeof x === 'number' && Number.isFinite(x));
}

export function parseSceneJson(data: unknown): SceneJson {
  if (!data || typeof data !== 'object') throw bad('不是物件');
  const d = data as Record<string, any>;
  if (d.version !== 1) throw bad(`version 應為 1，拿到 ${String(d.version)}`);
  if (d.up !== '+Y') throw bad('up 應為 +Y');
  if (typeof d.render !== 'string' || typeof d.collision !== 'string') throw bad('缺少 render 或 collision');
  if (!d.spawn || !isVec3(d.spawn.position) || typeof d.spawn.yaw !== 'number') throw bad('spawn 格式錯誤');
  if (!d.bounds || !isVec3(d.bounds.min) || !isVec3(d.bounds.max)) throw bad('bounds 格式錯誤');
  if (!Array.isArray(d.tiles)) throw bad('tiles 應為陣列');
  if (d.shading !== undefined && d.shading !== 'baked' && d.shading !== 'lit') throw bad('shading 應為 baked 或 lit');
  if (d.lights !== undefined && !(Array.isArray(d.lights) && d.lights.every(isVec3))) throw bad('lights 應為座標陣列');
  if (d.source !== undefined && typeof d.source !== 'string') throw bad('source 應為字串');
  return d as SceneJson;
}
