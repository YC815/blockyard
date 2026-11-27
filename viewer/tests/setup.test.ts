import { describe, expect, it } from 'vitest';
import { runChecks } from '../setup.ts';

describe('runChecks', () => {
  it('全部都有就全綠', () => {
    const checks = runChecks({ root: '/r', projectsDir: '/r/data/projects', which: (c) => `/bin/${c}`, exists: () => true, freeBytes: () => 200e9, ai: { preset: 'claude', command: '' } });
    expect(checks.every((c) => c.ok)).toBe(true);
    expect(checks.find((c) => c.id === 'disk')?.detail).toBe('剩 200 GB');
  });

  it('缺東西時標出影響範圍與補法', () => {
    const checks = runChecks({ root: '/r', projectsDir: '/r/data/projects', which: () => null, exists: () => false, freeBytes: () => 10e9 });
    const bad = checks.filter((c) => !c.ok);
    expect(bad.map((c) => c.id)).toEqual(['uv', 'scan', 'rtabmap', 'disk', 'blender', 'ai', 'ffmpeg', 'chrome']);
    expect(checks.find((c) => c.id === 'ai')).toMatchObject({ need: 'AI 重建', ok: false, detail: '還沒選' });
    expect(checks.find((c) => c.id === 'blender')?.need).toBe('AI 重建');
    expect(checks.find((c) => c.id === 'scan')?.fix).toContain('uv sync');
  });

  it('AI：選了 agent 就檢查指令第一個字在不在 PATH', () => {
    const env = { root: '/r', projectsDir: '/r/data/projects', exists: () => true, freeBytes: () => 200e9 };
    const ai = (which: (c: string) => string | null, a: { preset: string; command: string }) => runChecks({ ...env, which, ai: a }).find((c) => c.id === 'ai')!;
    expect(ai((c) => `/bin/${c}`, { preset: 'claude', command: '' })).toMatchObject({ ok: true, detail: '/bin/claude' });
    expect(ai((c) => (c === 'mybot' ? '/x/mybot' : null), { preset: 'custom', command: 'mybot --go {prompt}' })).toMatchObject({ ok: true });
    expect(ai(() => null, { preset: 'codex', command: '' })).toMatchObject({ ok: false, detail: '找不到 codex' });
    expect(ai((c) => `/bin/${c}`, { preset: 'none', command: '' })).toMatchObject({ ok: false, detail: '還沒選' });
  });
});
