import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { toast } from 'sonner';
import type { State } from '../../api-middleware';
import { api, ApiError, notWired } from './api';
import { type AiSettings, type Area, groupProject, type Grouped, isActive, needsSetup, type SetupItem, type Space } from './lib';

export type DialogName = 'project' | 'import' | 'pack' | 'record' | 'merge' | 'settings' | 'draw' | null;
export type Selection = { kind: 'space' | 'scene'; name: string } | null;

interface Store {
  state: State | null;
  offline: boolean;
  grouped: Grouped | null;
  refresh: () => Promise<void>;
  /** 按鈕動作：送出、成功就馬上重抓狀態，失敗跳訊息（後端沒接好給友善訊息）。回傳是否成功 */
  act: (fn: () => Promise<unknown>, ok?: string) => Promise<boolean>;
  selection: Selection;
  select: (s: Selection) => void;
  space: Space | null;
  scene: Area | null;
  dialog: DialogName;
  /** 錄影視窗預填的段名 */
  arg: string;
  openDialog: (d: DialogName, arg?: string) => void;
  jobsOpen: boolean;
  setJobsOpen: (v: boolean) => void;
  settings: AiSettings | null;
  /** 各 preset 的指令範本（GET /api/settings 的 presets） */
  presets: Record<string, string>;
  setup: SetupItem[] | null;
  reloadSettings: () => Promise<void>;
  setupNotice: string | null;
}

const Ctx = createContext<Store | null>(null);
export const useStore = (): Store => {
  const s = useContext(Ctx);
  if (!s) throw new Error('StoreProvider 不在外面');
  return s;
};

const keyOf = (s: Selection) => (s ? `${s.kind === 'space' ? '空間' : '場景'}/${s.name}` : '');
const parseKey = (h: string): Selection => {
  const [k, ...rest] = decodeURIComponent(h).split('/');
  const name = rest.join('/');
  return name && (k === '空間' || k === '場景') ? { kind: k === '空間' ? 'space' : 'scene', name } : null;
};

export function StoreProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State | null>(null);
  const [offline, setOffline] = useState(false);
  const [selection, setSelection] = useState<Selection>(() => parseKey(location.hash.slice(1)));
  const [dialog, setDialog] = useState<DialogName>(null);
  const [arg, setRecordFor] = useState('');
  const [jobsOpen, setJobsOpen] = useState(false);
  const [settings, setSettings] = useState<AiSettings | null>(null);
  const [presets, setPresets] = useState<Record<string, string>>({});
  const [setup, setSetup] = useState<SetupItem[] | null>(null);
  const current = useRef<string | null>(null);

  // 網址的 #空間/名 被外部改（連結、重新整理以外的跳轉）時跟著換
  useEffect(() => {
    const on = () => setSelection(parseKey(location.hash.slice(1)));
    addEventListener('hashchange', on);
    return () => removeEventListener('hashchange', on);
  }, []);

  const refresh = useCallback(async () => {
    try {
      const next = await api<State>('/state');
      if (current.current !== null && next.current !== current.current) setSelection(null); // 換專案：選的空間不能帶過去
      current.current = next.current;
      setState(next);
      setOffline(false);
    } catch {
      setOffline(true);
    }
  }, []);

  useEffect(() => {
    let stop = false;
    let t = 0;
    const loop = async () => {
      await refresh();
      if (!stop) t = window.setTimeout(loop, 2000);
    };
    void loop();
    return () => {
      stop = true;
      clearTimeout(t);
    };
  }, [refresh]);

  const reloadSettings = useCallback(async () => {
    const [s, e] = await Promise.all([
      api<{ ai: AiSettings; presets?: Record<string, string> }>('/settings').catch(() => null),
      api<SetupItem[]>('/setup').catch(() => null),
    ]);
    setSettings(s?.ai ?? null);
    setPresets(s?.presets ?? {});
    setSetup(Array.isArray(e) ? e : null);
  }, []);
  useEffect(() => {
    void reloadSettings();
  }, [reloadSettings]);

  const act = useCallback(
    async (fn: () => Promise<unknown>, ok?: string) => {
      try {
        await fn();
        if (ok) toast.success(ok);
        await refresh();
        return true;
      } catch (e) {
        if (notWired(e)) toast.error('這個功能還沒接好');
        else if (e instanceof ApiError && e.status === 400 && e.message.includes('先在設定選一個 AI')) {
          toast.error(e.message);
          setDialog('settings');
        } else toast.error((e as Error).message);
        return false;
      }
    },
    [refresh],
  );

  const select = useCallback((s: Selection) => {
    setSelection(s);
    history.replaceState(null, '', s ? `#${encodeURIComponent(keyOf(s))}` : location.pathname + location.search);
  }, []);

  const openDialog = useCallback((d: DialogName, rf = '') => {
    setRecordFor(rf);
    setDialog(d);
  }, []);

  const grouped = useMemo(() => (state?.project ? groupProject(state.project) : null), [state?.project]);
  const space = selection?.kind === 'space' ? (grouped?.spaces.find((x) => x.name === selection.name) ?? null) : null;
  const scene = selection?.kind === 'scene' ? (grouped?.areas.find((x) => x.scene.name === selection.name) ?? null) : null;
  const setupNotice = useMemo(() => needsSetup(setup, settings), [setup, settings]);

  // Esc 先關視窗（Radix 自己處理），這裡只管：沒有視窗開著時關詳細頁
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !dialog && !jobsOpen && !document.querySelector('[role=dialog],[role=menu]')) select(null);
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [dialog, jobsOpen, select]);

  const value: Store = { state, offline, grouped, refresh, act, selection, select, space, scene, dialog, arg, openDialog, jobsOpen, setJobsOpen, settings, presets, setup, reloadSettings, setupNotice };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const activeJobs = (state: State | null) => (state ? state.jobs.filter(isActive) : []);

/** 每秒更新一次的現在時間（倒數、已經過用） */
export function useNow(ms = 1000): number {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(t);
  }, [ms]);
  return now;
}
