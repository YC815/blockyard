import {
  type BufferGeometry,
  type Camera,
  CapsuleGeometry,
  ConeGeometry,
  DoubleSide,
  Group,
  Mesh,
  MeshBasicMaterial,
  Ray,
  Vector3,
} from 'three';
import type { MeshBVH } from 'three-mesh-bvh';

const ray = new Ray();

/**
 * 第三人稱攝影機的位置。back 是從眼睛指向攝影機的單位向量。
 * 從 eye 沿 back 打射線（雙面都算：掃描網格常有翻面）：maxDist 內碰到東西，就停在撞點前 margin 處
 * （最少 0，不會跑到眼睛後面）；沒碰到就拉滿 maxDist。out 可以就是 eye 本身。
 */
export function boomPosition(
  bvh: MeshBVH | null,
  eye: Vector3,
  back: Vector3,
  maxDist = 3,
  margin = 0.2,
  out = new Vector3(),
): Vector3 {
  let dist = maxDist;
  if (bvh) {
    ray.origin.copy(eye);
    ray.direction.copy(back);
    const hit = bvh.raycastFirst(ray, DoubleSide, 0, maxDist);
    if (hit) dist = Math.max(0, hit.distance - margin);
  }
  return out.set(eye.x + back.x * dist, eye.y + back.y * dist, eye.z + back.z * dist);
}

const toCamera = new Vector3();

/**
 * 第三人稱：攝影機的轉向不動（由滑鼠控制），位置退到視線的反方向；後面有東西就停在它前面。
 * 只收 Camera：一般 Object3D 的 getWorldDirection 是 +z，只有 Camera 才是視線方向（−z）。
 */
export function followCamera(camera: Camera, bvh: MeshBVH | null, eye: Vector3, maxDist = 3, margin = 0.2): void {
  camera.getWorldDirection(toCamera).negate();
  boomPosition(bvh, eye, toCamera, maxDist, margin, camera.position);
}

const capsule = (radius: number, height: number): BufferGeometry =>
  new CapsuleGeometry(radius, Math.max(0, height - 2 * radius));

/**
 * 把碰撞膠囊畫出來（人物外型不重要，看到的形狀就是碰撞體）。
 * 半透明填色走一般深度測試；線框關掉深度測試，被桌面擋住時也看得到輪廓；
 * 眼睛高度有一個小錐指向面朝方向。放進場景後預設隱藏，第三人稱時再 visible = true。
 */
export class Avatar extends Group {
  readonly fill: Mesh<BufferGeometry, MeshBasicMaterial>;
  readonly wire: Mesh<BufferGeometry, MeshBasicMaterial>;
  readonly marker: Mesh<ConeGeometry, MeshBasicMaterial>;

  constructor(
    private readonly radius: number,
    private capsuleHeight: number,
  ) {
    super();
    const body = capsule(radius, capsuleHeight);
    this.fill = new Mesh(
      body,
      new MeshBasicMaterial({ color: 0x3aa0ff, transparent: true, opacity: 0.3, depthWrite: false }),
    );
    this.wire = new Mesh(
      body,
      new MeshBasicMaterial({ color: 0xffffff, wireframe: true, transparent: true, opacity: 0.9, depthTest: false }),
    );
    this.wire.renderOrder = 1;
    this.marker = new Mesh(
      new ConeGeometry(0.06, 0.2, 12).rotateX(-Math.PI / 2), // 尖端朝本地 −z，也就是 yaw 0 時的前方
      new MeshBasicMaterial({ color: 0xffd23f, transparent: true, depthTest: false }),
    );
    this.marker.renderOrder = 1;
    this.add(this.fill, this.wire, this.marker);
    this.visible = false;
  }

  /** feet 是腳底中心（Player.position）；height 與 eyeHeight 用 Player 目前生效的值；yaw 同攝影機的 rotation.y。 */
  update(feet: Vector3, height: number, eyeHeight: number, yaw: number): void {
    if (height !== this.capsuleHeight) {
      const old = this.fill.geometry;
      this.fill.geometry = this.wire.geometry = capsule(this.radius, height);
      old.dispose();
      this.capsuleHeight = height;
    }
    this.position.copy(feet);
    this.rotation.y = yaw;
    this.fill.position.y = this.wire.position.y = height / 2;
    this.marker.position.set(0, eyeHeight, -(this.radius + 0.1));
  }
}
