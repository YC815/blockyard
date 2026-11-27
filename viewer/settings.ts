import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import path from 'node:path';

// 設定：data/settings.json（不存在用預設）。目前只有 AI 重建用哪個 agent（agent/README.md 的表）。

export const PRESETS = ['claude', 'codex', 'opencode', 'gemini', 'cursor', 'custom', 'none'] as const;
export type Preset = (typeof PRESETS)[number];

/** 各 agent 的指令範本；{prompt} 換成一句「讀 agent/<角色>.md …」（shell 跳脫過） */
export const PRESET_COMMANDS: Record<Exclude<Preset, 'custom' | 'none'>, string> = {
  claude: 'claude -p {prompt} --permission-mode acceptEdits',
  codex: 'codex exec --full-auto {prompt}',
  opencode: 'opencode run {prompt}',
  gemini: 'gemini -y -p {prompt}',
  cursor: 'cursor-agent -p --force {prompt}',
};

export interface AiSettings {
  preset: Preset;
  /** preset 是 custom 時才用 */
  command: string;
  /** 同時跑幾個 agent */
  parallel: number;
}

export interface Settings {
  ai: AiSettings;
}

export const DEFAULT_SETTINGS: Settings = { ai: { preset: 'none', command: '', parallel: 3 } };

export const settingsFile = (root: string): string => path.join(root, 'data', 'settings.json');

/** 檢查設定；不對丟錯誤（訊息給使用者看）。缺的欄位用預設。 */
export function parseSettings(body: unknown): Settings {
  const ai = (body as { ai?: unknown } | null)?.ai;
  if (ai === undefined) return structuredClone(DEFAULT_SETTINGS);
  if (!ai || typeof ai !== 'object' || Array.isArray(ai)) throw new Error('ai 要是物件');
  const a = ai as Record<string, unknown>;
  const d = DEFAULT_SETTINGS.ai;
  const preset = a.preset ?? d.preset;
  if (!PRESETS.includes(preset as Preset)) throw new Error(`preset 只能是 ${PRESETS.join('、')}`);
  const command = a.command ?? d.command;
  if (typeof command !== 'string' || command.length > 2000) throw new Error('command 要是字串（最多 2000 字）');
  const parallel = a.parallel ?? d.parallel;
  if (typeof parallel !== 'number' || !Number.isInteger(parallel) || parallel < 1 || parallel > 16) throw new Error('parallel 要是 1–16 的整數');
  if (preset === 'custom' && !command.trim()) throw new Error('自訂指令不能是空的');
  return { ai: { preset: preset as Preset, command, parallel } };
}

export function readSettings(root: string): Settings {
  try {
    return parseSettings(JSON.parse(readFileSync(settingsFile(root), 'utf8')));
  } catch {
    return structuredClone(DEFAULT_SETTINGS); // 沒有或壞掉
  }
}

export function writeSettings(root: string, s: Settings): void {
  const f = settingsFile(root);
  mkdirSync(path.dirname(f), { recursive: true });
  const tmp = `${f}.tmp`;
  writeFileSync(tmp, `${JSON.stringify(s, null, 2)}\n`);
  renameSync(tmp, f);
}

/** 要跑的指令範本；none（還沒選）是 null */
export function aiTemplate(ai: AiSettings): string | null {
  if (ai.preset === 'none') return null;
  if (ai.preset === 'custom') return ai.command.trim() || null;
  return PRESET_COMMANDS[ai.preset];
}

