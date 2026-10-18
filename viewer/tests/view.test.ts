import { Box3, BoxGeometry, Object3D, PerspectiveCamera, PlaneGeometry, Vector3 } from 'three';
import { MeshBVH } from 'three-mesh-bvh';
import { describe, expect, it } from 'vitest';
import { Avatar, boomPosition, followCamera } from '../src/view';

/** 一面大牆，正面在 z = zFace，往 +z 厚 0.2。 */
function wallAt(zFace: number): MeshBVH {
  const g = new BoxGeometry(20, 10, 0.2);
  g.translate(0, 0, zFace + 0.1);
  return new MeshBVH(g);
}

const eye = () => new Vector3(0, 1.6, 0);
const back = () => new Vector3(0, 0, 1); // 攝影機在眼睛後方（+z）

describe('boomPosition', () => {
  it('stops 20 cm in front of a wall 1 m behind the eye', () => {
    const cam = boomPosition(wallAt(1), eye(), back());
    expect(cam.distanceTo(eye())).toBeCloseTo(0.8, 5);
    expect(cam.toArray()).toEqual([0, 1.6, expect.closeTo(0.8, 5)]);
  });

  it('uses the full 3 m in open space', () => {
    const cam = boomPosition(wallAt(-5), eye(), back()); // 牆在眼睛前方，背後什麼都沒有
    expect(cam.distanceTo(eye())).toBeCloseTo(3, 5);
    expect(cam.z).toBeCloseTo(3, 5);
  });

  it('uses the full length without a bvh', () => {
    expect(boomPosition(null, eye(), back()).z).toBeCloseTo(3, 5);
  });

  it('ignores a wall further away than maxDist', () => {
    expect(boomPosition(wallAt(4), eye(), back()).z).toBeCloseTo(3, 5);
  });

  it('never goes through the eye when the wall is closer than the margin', () => {
    const cam = boomPosition(wallAt(0.1), eye(), back());
    expect(cam.distanceTo(eye())).toBe(0);
  });

  it('honours maxDist and margin', () => {
    expect(boomPosition(wallAt(1), eye(), back(), 5, 0.5).z).toBeCloseTo(0.5, 5);
    expect(boomPosition(null, eye(), back(), 5).z).toBeCloseTo(5, 5);
  });

  it('is blocked by back faces too (scanned meshes have flipped faces)', () => {
    const g = new PlaneGeometry(20, 10); // 法線朝 +z：從眼睛往 +z 看過去是背面
    g.translate(0, 0, 1);
    expect(boomPosition(new MeshBVH(g), eye(), back()).z).toBeCloseTo(0.8, 5);
  });

  it('works along any direction', () => {
    const up = new Vector3(0, 1, 0);
    const ceiling = new BoxGeometry(20, 0.2, 20);
    ceiling.translate(0, 3.6 + 0.1, 0); // 眼睛正上方 2 m 處是天花板
    expect(boomPosition(new MeshBVH(ceiling), eye(), up).y).toBeCloseTo(1.6 + 1.8, 5);
  });

  it('writes into out and returns it, even when out is the eye itself', () => {
    const out = new Vector3(9, 9, 9);
    expect(boomPosition(null, eye(), back(), 3, 0.2, out)).toBe(out);
    expect(out.toArray()).toEqual([0, 1.6, 3]);
    const e = eye();
    expect(boomPosition(wallAt(1), e, back(), 3, 0.2, e)).toBe(e);
    expect(e.z).toBeCloseTo(0.8, 5);
    expect(e.y).toBeCloseTo(1.6, 5);
  });
});

describe('Avatar', () => {
  const feet = () => new Vector3(1, 2, 3);
  const bounds = (a: Avatar) => {
    a.updateMatrixWorld(true);
    return new Box3().setFromObject(a.fill);
  };

  it('is hidden until it is switched on', () => {
    expect(new Avatar(0.3, 1.7).visible).toBe(false);
  });

  it('draws the collision capsule: feet at position, as tall as the collider, as wide as its radius', () => {
    const a = new Avatar(0.3, 1.7);
    a.update(feet(), 1.7, 1.6, 0);
    const b = bounds(a);
    expect(b.min.toArray()).toEqual([expect.closeTo(0.7, 5), expect.closeTo(2, 5), expect.closeTo(2.7, 5)]);
    expect(b.max.toArray()).toEqual([expect.closeTo(1.3, 5), expect.closeTo(3.7, 5), expect.closeTo(3.3, 5)]);
  });

  it('swaps the geometry when the height changes (crouch) and frees the old one', () => {
    const a = new Avatar(0.3, 1.7);
    a.update(feet(), 1.7, 1.6, 0);
    const standing = a.fill.geometry;
    let freed = false;
    standing.addEventListener('dispose', () => {
      freed = true;
    });
    a.update(feet(), 0.6, 0.5, 0);
    expect(a.fill.geometry).not.toBe(standing);
    expect(freed).toBe(true);
    const b = bounds(a);
    expect(b.max.y - b.min.y).toBeCloseTo(0.6, 5);
    expect(b.min.y).toBeCloseTo(2, 5);
    expect(a.wire.geometry).toBe(a.fill.geometry);
  });

  it('keeps the same geometry while the height stays the same', () => {
    const a = new Avatar(0.3, 1.7);
    a.update(feet(), 1.7, 1.6, 0);
    const g = a.fill.geometry;
    a.update(new Vector3(5, 0, 5), 1.7, 1.6, 1);
    expect(a.fill.geometry).toBe(g);
  });

  it('has a translucent depth-tested fill and a wireframe that ignores depth', () => {
    const a = new Avatar(0.3, 1.7);
    expect(a.fill.material.transparent).toBe(true);
    expect(a.fill.material.opacity).toBeLessThan(1);
    expect(a.fill.material.depthTest).toBe(true);
    expect(a.wire.material.wireframe).toBe(true);
    expect(a.wire.material.depthTest).toBe(false);
  });

  it('puts a marker at eye height that points where the player looks', () => {
    const a = new Avatar(0.3, 1.7);
    a.update(feet(), 1.7, 1.6, 0); // yaw 0：朝 −z
    a.updateMatrixWorld(true);
    let m = a.marker.getWorldPosition(new Vector3());
    expect(m.y).toBeCloseTo(2 + 1.6, 5);
    expect(m.x).toBeCloseTo(1, 5);
    expect(m.z).toBeLessThan(3 - 0.3);

    a.update(feet(), 1.7, 1.6, Math.PI / 2); // yaw 90°：朝 −x
    a.updateMatrixWorld(true);
    m = a.marker.getWorldPosition(new Vector3());
    expect(m.x).toBeLessThan(1 - 0.3);
    expect(m.z).toBeCloseTo(3, 5);
  });

  it('shapes the marker as a cone: tip towards −z (forward), round base towards +z', () => {
    const pos = new Avatar(0.3, 1.7).marker.geometry.getAttribute('position');
    const zs = Array.from({ length: pos.count }, (_, i) => pos.getZ(i));
    const zMin = Math.min(...zs);
    const zMax = Math.max(...zs);
    // 某個 z 上離軸心最遠的頂點有多遠：尖端是 0，底圈是半徑
    const spreadAt = (z: number) =>
      Math.max(...zs.map((zi, i) => (Math.abs(zi - z) < 1e-6 ? Math.hypot(pos.getX(i), pos.getY(i)) : 0)));
    expect(zMin).toBeLessThan(0);
    expect(spreadAt(zMin)).toBeLessThan(1e-6);
    expect(spreadAt(zMax)).toBeGreaterThan(0.05);
  });

  it('lowers the marker with the eye when crouched', () => {
    const a = new Avatar(0.3, 1.7);
    a.update(feet(), 0.6, 0.5, 0);
    a.updateMatrixWorld(true);
    expect(a.marker.getWorldPosition(new Vector3()).y).toBeCloseTo(2 + 0.5, 5);
  });
});

describe('followCamera', () => {
  it('backs the camera off along its own line of sight and keeps looking at the eye', () => {
    const camera = new PerspectiveCamera();
    camera.rotation.order = 'YXZ';
    camera.rotation.set(-0.3, 0.8, 0); // 稍微往下看、轉了 46°
    const forward = camera.getWorldDirection(new Vector3());
    const eye = new Vector3(1, 1.6, 2);
    followCamera(camera, null, eye);
    expect(camera.position.distanceTo(eye)).toBeCloseTo(3, 5);
    expect(eye.clone().sub(camera.position).normalize().dot(forward)).toBeCloseTo(1, 5);
  });

  it('stops in front of a wall behind the player', () => {
    const camera = new PerspectiveCamera(); // 預設朝 −z 看，背後是 +z
    followCamera(camera, wallAt(1), new Vector3(0, 1.6, 0));
    expect(camera.position.toArray()).toEqual([0, 1.6, expect.closeTo(0.8, 5)]);
  });

  it('only accepts a Camera: a plain Object3D looks down +z, so it would back off the wrong way', () => {
    // @ts-expect-error Object3D.getWorldDirection 是 +z，只有 Camera 才是視線方向；這行只檢查型別，不會執行
    const misuse = () => followCamera(new Object3D(), null, new Vector3());
    expect(misuse).toBeTypeOf('function');
  });

  it('leaves the rotation to the mouse', () => {
    const camera = new PerspectiveCamera();
    camera.rotation.order = 'YXZ';
    camera.rotation.set(0.2, -1.1, 0);
    const before = camera.quaternion.clone();
    followCamera(camera, null, new Vector3(4, 1, 4));
    expect(camera.quaternion.equals(before)).toBe(true);
  });
});
