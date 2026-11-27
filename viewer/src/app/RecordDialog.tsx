import { Camera, Circle, Stethoscope } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { cn } from '@/lib/utils';
import { api } from './api';
import { Muted, Spinner } from './bits';
import { validName } from './lib';
import { useStore } from './store';

export interface RecStatus {
  started: boolean;
  running: boolean;
  done: boolean;
  error: string | null;
  log: string;
  status: { recording?: string | null; seconds?: number; frames?: number; drops?: number; warns?: string[]; summary?: string; exit_code?: number } | null;
}
export interface DoctorResult {
  started: boolean;
  running: boolean;
  done: boolean;
  pass: number;
  fail: number;
  ok: boolean;
  log: string;
}

export const mmss = (s: number) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;

/** 每 ms 毫秒跑一次 fn（上一次跑完才排下一次）；fn 回 false 就停；on 變 false 或元件離開也停 */
function usePoll(on: boolean, ms: number, fn: () => Promise<boolean | void>) {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    if (!on) return;
    let stop = false;
    let t = 0;
    const tick = async () => {
      const keep = await ref.current().catch(() => true);
      if (!stop && keep !== false) t = window.setTimeout(tick, ms);
    };
    t = window.setTimeout(tick, ms);
    return () => {
      stop = true;
      clearTimeout(t);
    };
  }, [on, ms]);
}

export function RecordDialog() {
  const { dialog, openDialog } = useStore();
  return (
    <Dialog open={dialog === 'record'} onOpenChange={(o) => !o && openDialog(null)}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>錄影</DialogTitle>
          <DialogDescription>錄完會自動排量尺寸。關掉這個視窗不會停止錄影，再打開會接回來。</DialogDescription>
        </DialogHeader>
        {dialog === 'record' && <RecordPanel />}
      </DialogContent>
    </Dialog>
  );
}

function RecordPanel() {
  const { state, arg, refresh } = useStore();
  const project = state?.current ?? null;
  const [phase, setPhase] = useState<'form' | 'live' | 'finished'>('form');
  const [final, setFinal] = useState<RecStatus | null>(null);

  // 一開始：行程還在錄就接回錄影畫面
  useEffect(() => {
    let cancel = false;
    api<RecStatus>('/record/status')
      .then((st) => !cancel && st.running && setPhase('live'))
      .catch(() => undefined);
    return () => {
      cancel = true;
    };
  }, []);

  if (phase === 'live')
    return (
      <Live
        onFinished={(st) => {
          setFinal(st);
          setPhase('finished');
          void refresh();
        }}
      />
    );
  if (phase === 'finished' && final) return <Finished st={final} back={() => setPhase('form')} />;
  return <Form project={project} space={arg === '@doctor' ? '' : arg} autoDoctor={arg === '@doctor'} onStarted={() => setPhase('live')} />;
}

function Form({ project, space, autoDoctor, onStarted }: { project: string | null; space: string; autoDoctor: boolean; onStarted: () => void }) {
  const [name, setName] = useState(space);
  const [msg, setMsg] = useState<{ text: string; error: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const [doc, setDoc] = useState<{ text: string; kind: 'run' | 'ok' | 'bad' } | null>(null);
  const [polling, setPolling] = useState(false);

  const hint = !project ? '還沒有選專案：錄影前先在上方專案選單建立或選擇專案。' : space ? `錄進專案「${project}」，段名「${space}」，錄完會歸到這個空間。` : `錄進專案「${project}」。段名打空間名（例如「圖書館」），錄完這裡會多一個空間；打已經有的空間名就是補錄。`;

  const start = async () => {
    const n = name.trim();
    if (!project) return setMsg({ text: '還沒有選專案：先在專案選單建立或選擇專案', error: true });
    if (!validName(n)) return setMsg({ text: '段名只能用中英文字、數字、- _ .（不能有空白、斜線，最多 64 字）', error: true });
    setBusy(true);
    setMsg({ text: '正在等電腦密碼…', error: false });
    try {
      await api('/record/start', { name: n });
      onStarted();
    } catch (e) {
      setBusy(false);
      setMsg({ text: (e as Error).message, error: true });
    }
  };

  const runDoctor = useCallback(async () => {
    setBusy(true);
    setDoc({ text: '正在等電腦密碼…', kind: 'run' });
    try {
      await api('/doctor', {});
      setPolling(true);
    } catch (e) {
      setBusy(false);
      setDoc({ text: (e as Error).message, kind: 'bad' });
    }
  }, []);
  usePoll(polling, 1000, async () => {
    const d = await api<DoctorResult>('/doctor');
    if (!d.done) return void setDoc({ text: d.log + (d.running ? '\n…檢查中' : ''), kind: 'run' });
    setDoc({ text: `${d.log}\n\n${d.ok ? '全部通過，可以出發。' : '有項目沒過：照上面的訊息處理後再跑一次。'}`, kind: d.ok ? 'ok' : 'bad' });
    setPolling(false);
    setBusy(false);
    return false;
  });
  const auto = useRef(autoDoctor);
  useEffect(() => {
    if (auto.current) {
      auto.current = false;
      void runDoctor();
    }
  }, [runDoctor]);

  return (
    <div className="space-y-3">
      <Muted>{hint}</Muted>
      <Input autoFocus={!autoDoctor} value={name} placeholder="段名，例如 圖書館 或 2F-東側" onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && void start()} />
      {msg && <p className={cn('text-sm', msg.error ? 'text-destructive' : 'text-muted-foreground')}>{msg.text}</p>}
      <div className="grid grid-cols-2 gap-2">
        <Button variant="secondary" size="lg" className="h-auto flex-col gap-0.5 py-3" disabled={busy} onClick={() => void runDoctor()}>
          <span className="flex items-center gap-1.5"><Stethoscope /> 相機自檢</span>
          <span className="text-xs font-normal text-muted-foreground">出發前跑，全部 PASS 才出發</span>
        </Button>
        <Button size="lg" className="h-auto flex-col gap-0.5 py-3" disabled={busy} onClick={() => void start()}>
          <span className="flex items-center gap-1.5"><Camera /> 開始錄影</span>
          <span className="text-xs font-normal opacity-80">會跳出電腦密碼視窗</span>
        </Button>
      </div>
      {doc && <pre className={cn('max-h-64 overflow-auto whitespace-pre-wrap rounded-lg bg-muted p-3 font-mono text-xs', doc.kind === 'ok' && 'text-ok', doc.kind === 'bad' && 'text-destructive')}>{doc.text}</pre>}
    </div>
  );
}

function Live({ onFinished }: { onFinished: (st: RecStatus) => void }) {
  const [st, setSt] = useState<RecStatus | null>(null);
  const [tick, setTick] = useState(Date.now());
  const [quitting, setQuitting] = useState(false);
  const [wait, setWait] = useState('');
  const [sending, setSending] = useState(false);
  usePoll(true, 300, async () => {
    const s = await api<RecStatus>('/record/status');
    if (s.done || (!s.running && s.started)) {
      onFinished(s);
      return false;
    }
    setSt(s);
    setTick(Date.now());
  });
  const send = async (cmd: 'toggle' | 'quit') => {
    setSending(true);
    if (cmd === 'quit') {
      setQuitting(true);
      setWait('收尾中，等寫檔完成…');
    }
    try {
      await api('/record/control', { cmd });
    } catch (e) {
      setWait((e as Error).message);
    } finally {
      setSending(false);
    }
  };
  const s = st?.status ?? null;
  const rec = s?.recording ?? null;
  const warns = [...(s?.warns ?? []), ...(st?.error && !s?.warns?.includes(st.error) ? [st.error] : [])];
  const disabled = quitting || sending;
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3">
        <strong className={cn('flex items-center gap-1.5', rec && 'text-destructive')}>
          {rec ? <Circle className="size-3 fill-current" /> : <Spinner />}
          {rec ? `錄影中：${rec}` : s ? '待機中（這段已結束）' : '相機啟動中…'}
        </strong>
        <span className="flex-1" />
        {s && <span className="font-mono text-sm text-muted-foreground">{mmss(s.seconds ?? 0)}　{s.frames ?? 0} 幀　掉 {s.drops ?? 0} 幀</span>}
      </div>
      <img src={`/api/record/preview.jpg?t=${tick}`} alt="預覽" className="aspect-video w-full rounded-lg border bg-muted object-contain" />
      {warns.length > 0 && (
        <div className="space-y-1 rounded-lg border border-warn/40 bg-warn/10 px-3 py-2 text-sm">
          {warns.map((w) => (
            <div key={w}>{w}</div>
          ))}
        </div>
      )}
      <div className="flex gap-2">
        <Button disabled={disabled} onClick={() => void send('toggle')}>{rec ? '這段結束' : '開始下一段'}</Button>
        <Button variant="secondary" disabled={disabled} onClick={() => void send('quit')}>錄完了</Button>
      </div>
      {wait && <Muted>{wait}</Muted>}
    </div>
  );
}

function Finished({ st, back }: { st: RecStatus; back: () => void }) {
  const s = st.status;
  const ok = s?.exit_code === 0;
  const text = s?.summary || st.error || st.log || '錄影結束';
  return (
    <div className="space-y-3">
      <strong className={ok ? 'text-ok' : 'text-destructive'}>{ok ? '錄完了' : '結束了，但有問題'}</strong>
      {ok && <Muted>已自動排量尺寸，進度在上方「工作」。</Muted>}
      <pre className={cn('max-h-64 overflow-auto whitespace-pre-wrap rounded-lg bg-muted p-3 font-mono text-xs', ok ? 'text-ok' : 'text-destructive')}>{text}</pre>
      <Button variant="secondary" onClick={back}>回到錄影設定</Button>
    </div>
  );
}
