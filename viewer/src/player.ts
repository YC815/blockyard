import { Box3, DoubleSide, Line3, Ray, Vector3 } from 'three';
import type { MeshBVH } from 'three-mesh-bvh';

export interface PlayerOptions {
  radius: number;
  height: number;
  eyeHeight: number;
  crouchHeight: number;
  crouchEye: number;
  crouchSpeed: number;
  gravity: number;
  walkSpeed: number;
  runSpeed: number;
  flySpeed: number;
  jumpSpeed: number;
  /** 離地後這麼久（秒）內按跳還算數 */
  coyoteTime: number;
  /** 著地前這麼久（秒）內按過跳，著地時就起跳 */
  jumpBuffer: number;
  /** 腳下的接觸最多可以多斜（度）：推出方向離正上方不超過這個角度才算站在上面 */
  maxSlopeDeg: number;
  substeps: number;
}

export const DEFAULT_OPTIONS: PlayerOptions = {
  radius: 0.3,
  height: 1.7,
  eyeHeight: 1.6,
  crouchHeight: 0.6,
  crouchEye: 0.5,
  crouchSpeed: 1.5,
  gravity: 20,
  walkSpeed: 3,
  runSpeed: 6,
  flySpeed: 8,
  jumpSpeed: 6,
  coyoteTime: 0.1,
  jumpBuffer: 0.1,
  maxSlopeDeg: 45,
  substeps: 5,
};

export interface MoveInput {
  forward: number;
  right: number;
  up: number;
  run: boolean;
  jump: boolean;
  yaw: number;
}

export const IDLE: MoveInput = { forward: 0, right: 0, up: 0, run: false, jump: false, yaw: 0 };

const probe = new Ray();

/** 腳剛離地這麼久（秒）內還算在走路：爬台階時腳會短暫離地，這段時間擦到台階邊緣還要被推上去。 */
const ATTACH_TIME = 0.3;

/**
 * p 正下方最近一個表面的高度（雙面都算：掃描網格常有翻面）。
 * bvh 是 null、下方沒有東西、或要掉超過 maxDrop 公尺才有東西，都回 null。
 * 出生點是第一個相機位置，相機看不到自己腳下，所以正下方常常沒掃到地板。
 */
export function floorBelow(bvh: MeshBVH | null, p: Vector3, maxDrop = 10): number | null {
  if (!bvh) return null;
  probe.origin.set(p.x, p.y + 0.1, p.z); // 從上方 10 cm 起跳，p 貼著地板也打得到
  probe.direction.set(0, -1, 0);
  const hit = bvh.raycastFirst(probe, DoubleSide);
  return hit && hit.point.y >= p.y - maxDrop ? hit.point.y : null;
}

/** 第一人稱玩家：膠囊對 BVH 做碰撞（照 three-mesh-bvh 的 characterMovement 範例）。position 是腳底中心。 */
export class Player {
  readonly position = new Vector3();
  readonly velocity = new Vector3();
  onGround = false;
  fly = false;
  private isCrouched = false;
  /** 距離上次站穩（onGround）幾秒；起跳後、剛 teleport、飛行中都是 Infinity，要等下一次站穩才會歸零。 */
  private sinceGround = Number.POSITIVE_INFINITY;
  /** 距離上次按著跳幾秒；按住時一直是 0。 */
  private sincePress = Number.POSITIVE_INFINITY;
  private readonly opts: PlayerOptions;
  private readonly segment = new Line3();
  private readonly box = new Box3();
  private readonly triPoint = new Vector3();
  private readonly capPoint = new Vector3();
  private readonly move = new Vector3();
  private readonly delta = new Vector3();
  private readonly push = new Vector3();

  constructor(
    private readonly bvh: MeshBVH | null,
    opts: Partial<PlayerOptions> = {},
  ) {
    this.opts = { ...DEFAULT_OPTIONS, ...opts };
  }

  /** 目前是不是蹲著。只能用 setCrouch 改：站不起來的時候要擋。 */
  get crouched(): boolean {
    return this.isCrouched;
  }

  /** 目前生效的膠囊總高與眼高（蹲下時變矮）。 */
  get height(): number {
    return this.isCrouched ? this.opts.crouchHeight : this.opts.height;
  }

  get eyeHeight(): number {
    return this.isCrouched ? this.opts.crouchEye : this.opts.eyeHeight;
  }

  get radius(): number {
    return this.opts.radius;
  }

  teleport(p: Vector3): void {
    this.position.copy(p);
    this.velocity.set(0, 0, 0);
    this.onGround = false;
    this.isCrouched = false;
    this.sinceGround = Number.POSITIVE_INFINITY; // 半空出生不能憑空起跳
    this.sincePress = Number.POSITIVE_INFINITY;
  }

  eye(target = new Vector3()): Vector3 {
    return target.set(this.position.x, this.position.y + this.eyeHeight, this.position.z);
  }

  /** 在目前位置站得起來嗎：用站立尺寸的膠囊量，任何三角形離膠囊軸心比 radius − 1 cm 近就是不行。 */
  canStand(): boolean {
    if (!this.bvh) return true;
    const limit = this.opts.radius - 0.01;
    const { segment: seg, triPoint, capPoint } = this;
    this.placeCapsule(this.opts.height);
    const blocked = this.bvh.shapecast({
      intersectsBounds: (b) => b.intersectsBox(this.box),
      intersectsTriangle: (tri) => tri.closestPointToSegment(seg, triPoint, capPoint) < limit,
    });
    return !blocked;
  }

  /** 蹲下一定成功；站起來要 canStand()，不行就維持蹲著。回傳之後是不是蹲著。 */
  setCrouch(want: boolean): boolean {
    if (want) this.isCrouched = true;
    else if (this.isCrouched && this.canStand()) this.isCrouched = false;
    return this.isCrouched;
  }

  step(dt: number, input: MoveInput): void {
    const n = this.opts.substeps;
    for (let i = 0; i < n; i++) this.substep(dt / n, input);
  }

  private substep(dt: number, input: MoveInput): void {
    const o = this.opts;
    const sin = Math.sin(input.yaw);
    const cos = Math.cos(input.yaw);
    // 前方 (−sin, 0, −cos)，右方 (cos, 0, −sin)
    this.move.set(-sin * input.forward + cos * input.right, 0, -cos * input.forward - sin * input.right);
    if (this.move.lengthSq() > 1) this.move.normalize();
    if (this.fly) {
      this.move.multiplyScalar(o.flySpeed);
      this.move.y = input.up * o.flySpeed;
      this.position.addScaledVector(this.move, dt);
      this.velocity.set(0, 0, 0);
      this.sinceGround = Number.POSITIVE_INFINITY; // 飛行中不算站著：關掉飛行後在半空不能跳
      this.sincePress = Number.POSITIVE_INFINITY;
      return;
    }
    this.move.multiplyScalar(this.isCrouched ? o.crouchSpeed : input.run ? o.runSpeed : o.walkSpeed);
    // 起跳：剛站穩過（土狼時間）而且剛按過跳（緩衝）；起跳後要等下一次真正著地才能再跳
    this.sincePress = input.jump ? 0 : this.sincePress + dt;
    if (this.sinceGround <= o.coyoteTime && this.sincePress <= o.jumpBuffer) {
      this.velocity.y = o.jumpSpeed;
      this.onGround = false;
      this.sinceGround = Number.POSITIVE_INFINITY;
      this.sincePress = Number.POSITIVE_INFINITY;
    }
    this.velocity.y -= o.gravity * dt;
    this.position.addScaledVector(this.move, dt);
    this.position.y += this.velocity.y * dt;
    this.collide(dt);
    this.sinceGround = this.onGround ? 0 : this.sinceGround + dt;
  }

  /** 把 segment 與 box 設成「腳底在目前位置、總高 height」的膠囊。 */
  private placeCapsule(height: number): void {
    const r = this.opts.radius;
    const { segment: seg, box } = this;
    seg.start.set(this.position.x, this.position.y + r, this.position.z);
    seg.end.set(this.position.x, this.position.y + height - r, this.position.z);
    box.makeEmpty().expandByPoint(seg.start).expandByPoint(seg.end);
    box.min.addScalar(-r);
    box.max.addScalar(r);
  }

  private collide(dt: number): void {
    if (!this.bvh) {
      this.onGround = false;
      return;
    }
    const r = this.opts.radius;
    const { segment: seg, box, triPoint, capPoint, push } = this;
    const minGroundY = Math.cos((this.opts.maxSlopeDeg * Math.PI) / 180);
    const walking = this.sinceGround <= ATTACH_TIME;
    let underFoot = false;
    this.placeCapsule(this.height);
    this.bvh.shapecast({
      intersectsBounds: (b) => b.intersectsBox(box),
      intersectsTriangle: (tri) => {
        const dist = tri.closestPointToSegment(seg, triPoint, capPoint);
        if (dist < r) {
          const depth = r - dist;
          const dir = capPoint.sub(triPoint).normalize();
          // 腳下的接觸：推出方向（三角形最近點 → 膠囊最近點）夠朝上。不看面法向量：桌面的法向量朝上，但擦到的是它的邊緣。
          if (dir.y >= minGroundY) underFoot = true;
          push.copy(dir).multiplyScalar(depth);
          if (dir.y > 0 && dir.y < minGroundY && !walking) {
            // 在空中擦到陡的邊緣：只往水平方向推開，不能被推高，否則往前頂就會沿著桌緣滾上去。
            // 走路時照舊（腳碰到台階邊緣會被推上去，這就是爬樓梯）。水平推 depth / |dir 水平分量|² 才剛好把穿入量 depth 解開。
            push.set(dir.x, 0, dir.z).multiplyScalar(depth / (dir.x * dir.x + dir.z * dir.z));
          }
          seg.start.add(push);
          seg.end.add(push);
        }
        return false;
      },
    });
    // 膠囊被推多少，腳底就跟著動多少
    this.delta.set(seg.start.x, seg.start.y - r, seg.start.z).sub(this.position);
    // 站穩：腳下有接觸，而且沒有在往上衝。往上衝時擦到桌緣不算，否則速度被歸零，就能沿著桌緣爬上去。
    this.onGround = underFoot && this.velocity.y <= 0;
    // 爬台階：腳離地的那一小段，台階邊緣把人往上推，速度也要歸零，重力才不會累積把人拉回去。
    // 不在走路時，往上推的只有腳下的接觸（上面已經是 onGround），所以這裡不用另外判斷是不是在走路。
    const climbing = this.velocity.y <= 0 && this.delta.y > Math.abs(dt * this.velocity.y * 0.25);
    const offset = Math.max(0, this.delta.length() - 1e-5);
    this.delta.normalize().multiplyScalar(offset);
    this.position.add(this.delta);
    if (this.onGround || climbing) {
      this.velocity.set(0, 0, 0);
    } else if (offset > 0) {
      this.delta.normalize();
      this.velocity.addScaledVector(this.delta, -this.delta.dot(this.velocity));
    }
  }
}
