import { BoxGeometry, DoubleSide, Group, Mesh, type MeshBasicMaterial, MeshStandardMaterial, PointLight, Texture } from 'three';
import { describe, expect, it } from 'vitest';
import { collisionGeometryFrom, doubleSided, dropLights, toUnlit } from '../src/loader';

describe('loader helpers', () => {
  it('collision geometry applies world transforms and merges meshes', () => {
    const root = new Group();
    const a = new Mesh(new BoxGeometry(1, 1, 1));
    a.position.set(10, 0, 0);
    root.add(a, new Mesh(new BoxGeometry(1, 1, 1)));
    const g = collisionGeometryFrom(root);
    g.computeBoundingBox();
    expect(g.boundingBox!.max.x).toBeCloseTo(10.5);
    expect(g.boundingBox!.min.x).toBeCloseTo(-0.5);
  });

  it('toUnlit keeps the texture', () => {
    const tex = new Texture();
    const mesh: Mesh = new Mesh(new BoxGeometry(), new MeshStandardMaterial({ map: tex }));
    const root = new Group();
    root.add(mesh);
    toUnlit(root);
    const m = mesh.material as MeshBasicMaterial;
    expect(m.isMeshBasicMaterial).toBe(true);
    expect(m.map).toBe(tex);
  });

  it('toUnlit draws both sides, because collision does not tell front from back either', () => {
    const mesh: Mesh = new Mesh(new BoxGeometry(), new MeshStandardMaterial({ map: new Texture() }));
    const root = new Group();
    root.add(mesh);
    toUnlit(root);
    expect((mesh.material as MeshBasicMaterial).side).toBe(DoubleSide);
  });

  it('doubleSided keeps lit materials (game-version scenes) and draws both sides', () => {
    const mat = new MeshStandardMaterial();
    const mesh: Mesh = new Mesh(new BoxGeometry(), mat);
    const root = new Group();
    root.add(mesh);
    doubleSided(root);
    expect(mesh.material).toBe(mat);
    expect(mat.side).toBe(DoubleSide);
  });

  it('dropLights removes the engine point lights baked into scene.glb (web lights come from scene.json)', () => {
    const root = new Group();
    const mesh = new Mesh(new BoxGeometry(), new MeshStandardMaterial());
    const inner = new Group();
    inner.add(new PointLight(), new PointLight());
    root.add(mesh, new PointLight(), inner);
    dropLights(root);
    const left: string[] = [];
    root.traverse((o) => left.push(o.type));
    expect(left).toEqual(['Group', 'Mesh', 'Group']);
  });
});
