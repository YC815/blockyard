import { existsSync, mkdirSync, mkdtempSync, readFileSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { addNote, notesDir, readNotes, saveThumb, updateNote } from '../notes';
import { noteTitle } from '../src/notes';

const projects = mkdtempSync(path.join(os.tmpdir(), 'notes-'));
mkdirSync(path.join(projects, '學校/遊戲版/跨域合併/模型'), { recursive: true });
const JPEG = `data:image/jpeg;base64,${Buffer.from([0xff, 0xd8, 0xff, 0xd9]).toString('base64')}`;
const body = (text: string) => ({
  text,
  version: '遊戲版',
  camera: { position: [1, 0.2, -3], quaternion: [0, 0.38, 0, 0.92], fov: 75, aspect: 1.7777777 },
  hit: { point: [1.123456, -0.5, -4], normal: [0, 1, 0], room: [1.2, -3.9], height: 0.849 },
  items: [{ id: '跨域-table_1', label: '桌子（跨域/table）', dist: 0.0123 }, { label: '沒 id 的不要' }],
  image: JPEG,
});

describe('notesDir', () => {
  it('points at 遊戲版/<名>/回報 and rejects bad or missing names', () => {
    expect(notesDir(projects, '學校', '跨域合併')).toBe(path.join(projects, '學校/遊戲版/跨域合併/回報'));
    expect(() => notesDir(projects, '學校', '../段')).toThrow();
    expect(() => notesDir(projects, '學校', '沒有這個')).toThrow('沒有遊戲版');
    expect(() => notesDir(projects, '../x', '跨域合併')).toThrow();
  });
});

describe('addNote / updateNote', () => {
  const dir = notesDir(projects, '學校', '跨域合併');

  it('numbers notes, saves the screenshot, and keeps only valid nearby items', () => {
    const a = addNote(dir, body('這張桌子太長'), new Date('2026-10-20T10:00:00Z'));
    const b = addNote(dir, body('牆是玻璃'));
    expect([a.id, b.id]).toEqual([1, 2]);
    expect(a.image).toBe('001.jpg');
    expect(readFileSync(path.join(dir, '001.jpg'))).toEqual(Buffer.from([0xff, 0xd8, 0xff, 0xd9]));
    expect(a.status).toBe('open');
    expect(a.hit?.point).toEqual([1.1235, -0.5, -4]);
    expect(a.items).toEqual([{ id: '跨域-table_1', label: '桌子（跨域/table）', dist: 0.012 }]);
    expect(a.thread).toEqual([{ from: 'user', text: '這張桌子太長', at: '2026-10-20T10:00:00.000Z' }]);
    expect(readNotes(dir).notes.map((n) => n.id)).toEqual([1, 2]);
  });

  it('rejects empty text, bad camera, and non-JPEG images', () => {
    expect(() => addNote(dir, body('  '))).toThrow('要寫');
    expect(() => addNote(dir, { ...body('x'), camera: { position: [1, 2] } })).toThrow('相機');
    expect(() => addNote(dir, { ...body('x'), image: 'data:image/png;base64,AAAA' })).toThrow('JPEG');
  });

  it('confirms, reopens with a message, and deletes with the screenshot', () => {
    expect(updateNote(dir, { id: 1, action: 'done' })?.status).toBe('done');
    const n = updateNote(dir, { id: 1, action: 'reopen', text: '椅子還是少一張' });
    expect(n?.status).toBe('open');
    expect(n?.thread.at(-1)).toMatchObject({ from: 'user', text: '椅子還是少一張' });
    expect(() => updateNote(dir, { id: 1, action: 'reply', text: '' })).toThrow('要寫內容');
    expect(() => updateNote(dir, { id: 9, action: 'done' })).toThrow('沒有第 9 則');
    expect(updateNote(dir, { id: 2, action: 'delete' })).toBeNull();
    expect(existsSync(path.join(dir, '002.jpg'))).toBe(false);
    // 編號接在現有最大的後面
    expect(addNote(dir, body('新的')).id).toBe(2);
  });
});

describe('noteTitle', () => {
  it('uses the first line of the first message, truncated', () => {
    expect(noteTitle({ id: 3, thread: [{ from: 'user', text: '桌子少一張\n第二行', at: '' }] })).toBe('#3 桌子少一張');
    expect(noteTitle({ id: 4, thread: [{ from: 'user', text: '一'.repeat(30), at: '' }] })).toBe(`#4 ${'一'.repeat(24)}…`);
  });
});

describe('saveThumb', () => {
  const thumb = path.join(projects, '學校/遊戲版/跨域合併/thumb.jpg');
  it('writes thumb.jpg', () => {
    saveThumb(projects, '學校', '跨域合併', JPEG);
    expect(readFileSync(thumb)).toEqual(Buffer.from([0xff, 0xd8, 0xff, 0xd9]));
  });
  it('rejects path traversal, missing games, non-jpeg and oversize', () => {
    expect(() => saveThumb(projects, '學校', '../段', JPEG)).toThrow();
    expect(() => saveThumb(projects, '../x', '跨域合併', JPEG)).toThrow();
    expect(() => saveThumb(projects, '學校', '沒有這個', JPEG)).toThrow();
    expect(() => saveThumb(projects, '學校', '跨域合併', 'data:image/png;base64,AAAA')).toThrow();
    expect(() => saveThumb(projects, '學校', '跨域合併', `data:image/jpeg;base64,${Buffer.alloc(3 << 20).toString('base64')}`)).toThrow('2 MB');
  });
});
