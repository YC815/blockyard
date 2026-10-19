import { describe, expect, it } from 'vitest';
import { fmtApprox, fmtClock, fmtDuration, fmtTime } from '../src/admin';

describe('admin formatting', () => {
  it('formats durations in Chinese', () => {
    expect(fmtDuration(43.59)).toBe('44 秒');
    expect(fmtDuration(219.95)).toBe('3 分 40 秒');
    expect(fmtDuration(3 * 3600 + 120)).toBe('3 小時 2 分');
  });
  it('formats local times as M/D HH:MM', () => {
    expect(fmtTime('2026-10-19T08:30:15')).toBe('10/19 08:30');
    expect(fmtTime(null)).toBe('');
  });
  it('rounds estimates', () => {
    expect(fmtApprox(2)).toBe('5 秒');
    expect(fmtApprox(43)).toBe('45 秒');
    expect(fmtApprox(274)).toBe('4 分 30 秒');
    expect(fmtApprox(1290)).toBe('22 分');
  });
  it('shows the date only when it is not today', () => {
    const now = new Date(2026, 9, 19, 9, 0).getTime();
    expect(fmtClock(new Date(2026, 9, 19, 10, 52).getTime(), now)).toBe('10:52');
    expect(fmtClock(new Date(2026, 9, 20, 0, 5).getTime(), now)).toBe('10/20 00:05');
  });
});
