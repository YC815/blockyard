import { describe, expect, it } from 'vitest';
import { parseSceneJson } from '../src/types';

const valid = {
  version: 1,
  name: 'room',
  up: '+Y',
  unit: 'm',
  render: 'scene.glb',
  collision: 'collision.glb',
  spawn: { position: [1, 1.3, -2], yaw: -1.57 },
  bounds: { min: [0, 0, -6], max: [12, 2.5, 0] },
  tiles: [{ name: 'tile_0_-1', min: [0, 0, -6], max: [10, 2.5, 0], faces: 100 }],
  stats: { renderFaces: 100, collisionFaces: 50, removedFaces: 1, levelDeg: 0 },
};

describe('parseSceneJson', () => {
  it('accepts optional lit shading with light positions and rejects bad values', () => {
    expect(parseSceneJson({ ...valid, shading: 'lit', lights: [[0, 2.4, 0]] }).shading).toBe('lit');
    expect(() => parseSceneJson({ ...valid, shading: 'fancy' })).toThrow(/shading/);
    expect(() => parseSceneJson({ ...valid, lights: [[0, 1]] })).toThrow(/lights/);
  });

  it('accepts an optional source (the scan a game version was made from) and rejects non-strings', () => {
    expect(parseSceneJson({ ...valid, source: '段/20261019-120407_自主教室-01' }).source).toBe('段/20261019-120407_自主教室-01');
    expect(parseSceneJson(valid).source).toBeUndefined();
    expect(() => parseSceneJson({ ...valid, source: 3 })).toThrow(/source/);
  });

  it('accepts a valid scene', () => {
    expect(parseSceneJson(valid).spawn.position).toEqual([1, 1.3, -2]);
  });
  it('rejects wrong version', () => {
    expect(() => parseSceneJson({ ...valid, version: 2 })).toThrow(/version/);
  });
  it('rejects a bad spawn', () => {
    expect(() => parseSceneJson({ ...valid, spawn: { position: [1, 2], yaw: 0 } })).toThrow(/spawn/);
  });
  it('rejects non-objects', () => {
    expect(() => parseSceneJson(null)).toThrow(/scene.json/);
  });
});
