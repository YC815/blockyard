import { execFileSync } from 'node:child_process';
import { existsSync, statfsSync } from 'node:fs';
import path from 'node:path';
import { aiTemplate, type AiSettings } from './settings.ts';

// 第一次開啟的設定檢查：每一項缺了會壞什麼、怎麼補。只檢查，不自動裝（裝東西要使用者同意）。

export type Need = '必要' | 'AI 重建' | '導覽影片';

export interface Check {
  id: string;
  name: string;
  need: Need;
  ok: boolean;
  /** 給人看的現況：版本、路徑、剩多少空間 */
  detail: string;
  /** 缺的時候怎麼補：一行指令或網址 */
  fix: string;
}

export interface SetupEnv {
  root: string;
  projectsDir: string;
  /** AI 重建的設定（preset、自訂指令）；沒給就當還沒選 */
  ai?: { preset: string; command: string };
  /** 測試換掉：指令在不在 PATH */
  which?: (cmd: string) => string | null;
  /** 測試換掉：檔案在不在 */
  exists?: (p: string) => boolean;
  /** 測試換掉：剩餘空間（位元組） */
  freeBytes?: (dir: string) => number;
}

const defaultWhich = (cmd: string): string | null => {
  try {
    return execFileSync('/usr/bin/which', [cmd], { encoding: 'utf8' }).trim() || null;
  } catch {
    return null;
  }
};

const defaultFree = (dir: string): number => {
  const s = statfsSync(dir);
  return s.bavail * s.bsize;
};

const MIN_FREE = 50e9; // 一段 3 分半錄影原始檔約 6 GB，加上處理中間檔

export function runChecks(env: SetupEnv): Check[] {
  const which = env.which ?? defaultWhich;
  const exists = env.exists ?? existsSync;
  const free = env.freeBytes ?? defaultFree;
  const app = (name: string, p: string, need: Need, fix: string, id: string): Check => ({
    id, name, need, ok: exists(p), detail: exists(p) ? p : '找不到', fix,
  });
  const cmd = (name: string, c: string, need: Need, fix: string): Check => {
    const p = which(c);
    return { id: c, name, need, ok: p !== null, detail: p ?? '找不到', fix };
  };
  const venv = path.join(env.root, 'scan/.venv/bin/scan');
  const freeB = (() => {
    try {
      return free(existsSync(env.projectsDir) ? env.projectsDir : env.root);
    } catch {
      return Number.NaN;
    }
  })();
  const aiCheck = (): Check => {
    const base = { id: 'ai', name: 'AI（重建家具的 agent）', need: 'AI 重建' as Need };
    const template = env.ai ? aiTemplate(env.ai as AiSettings) : null;
    if (!template) return { ...base, ok: false, detail: '還沒選', fix: '在設定選一個 AI，或填自訂指令' };
    const first = template.split(/\s+/)[0];
    const p = which(first);
    return { ...base, ok: p !== null, detail: p ?? `找不到 ${first}`, fix: `安裝 ${first}，或在設定換一個 AI` };
  };
  return [
    cmd('uv（Python 套件管理）', 'uv', '必要', 'curl -LsSf https://astral.sh/uv/install.sh | sh'),
    { id: 'scan', name: '處理程式（scan）', need: '必要', ok: exists(venv), detail: exists(venv) ? '已安裝' : '還沒裝',
      fix: `uv sync --directory "${path.join(env.root, 'scan')}"` },
    app('RTAB-Map（算相機軌跡）', '/Applications/RTABMap.app', '必要', `bash "${path.join(env.root, 'scripts/fetch-deps.sh')}" --rtabmap-only`, 'rtabmap'),
    { id: 'disk', name: '磁碟空間', need: '必要', ok: freeB >= MIN_FREE,
      detail: Number.isNaN(freeB) ? '讀不到' : `剩 ${Math.round(freeB / 1e9)} GB`, fix: '清出 50 GB 以上再錄影' },
    app('Blender（俯視圖、對照圖）', '/Applications/Blender.app', 'AI 重建', 'brew install --cask blender', 'blender'),
    aiCheck(),
    cmd('ffmpeg（剪影片）', 'ffmpeg', '導覽影片', 'brew install ffmpeg'),
    app('Google Chrome（逐幀渲染）', '/Applications/Google Chrome.app', '導覽影片', 'brew install --cask google-chrome', 'chrome'),
  ];
}
