import { AlertTriangle, Check, Minus, X } from 'lucide-react';
import { useState } from 'react';
import type { JobView } from '../../api-middleware';
import type { StepEta } from '../../eta';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Progress } from '@/components/ui/progress';
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet';
import { cn } from '@/lib/utils';
import { api } from './api';
import { confirmBox, LinkButton, Muted, Since, Spinner, Until } from './bits';
import { fmtApprox, fmtBytes, fmtClock, fmtDuration, fmtRate, fmtTime, isActive, sceneUrl, shortStep } from './lib';
import { useStore } from './store';

/** 再排一次同樣的工作要送的內容 */
export function retrySpec(j: JobView): Record<string, unknown> {
  const extra = j as unknown as Record<string, unknown>;
  switch (j.kind as string) {
    case 'merge':
      return { kind: 'merge', project: j.project, name: j.name, segments: j.segments };
    case 'pack':
      return { kind: 'pack', project: j.project, mode: j.pack?.mode };
    case 'import':
      return { kind: 'import', zip: j.import?.zip, overwrite: j.import?.overwrite ?? [] };
    case 'tour':
    case 'gamebuild':
    case 'roblox':
      return { kind: j.kind, project: j.project, name: j.name };
    case 'ai':
      return { kind: 'ai', project: j.project, name: j.name, mode: extra.mode ?? 'new' };
    default:
      return { kind: j.kind, project: j.project, segment: j.segment };
  }
}

const STEP_ICON: Record<StepEta['state'], string> = { done: '✓', reused: '↺', running: '', failed: '✕', todo: '' };

function Stepper({ j }: { j: JobView }) {
  const e = j.eta;
  return (
    <ol className="space-y-1">
      {e.steps.map((s) => {
        let time: string;
        if (s.state === 'done') time = fmtDuration(s.secs);
        else if (s.state === 'reused') time = s.estimated ? '會沿用' : '沿用';
        else if (s.state === 'running') time = e.stepRemaining !== null ? `剩約 ${fmtApprox(e.stepRemaining)}` : '進行中';
        else if (s.state === 'failed') time = '停在這步';
        else time = `約 ${fmtApprox(s.secs)}`;
        return (
          <li key={s.n} title={s.name} className={cn('flex items-center gap-2 text-xs', s.state === 'todo' && 'text-muted-foreground', s.state === 'failed' && 'text-destructive')}>
            <span className={cn('grid size-5 place-items-center rounded-full border text-[10px]', s.state === 'done' && 'border-ok text-ok', s.state === 'running' && 'border-warn')}>{STEP_ICON[s.state] || s.n}</span>
            <span className="flex-1 truncate">{shortStep(s.name)}</span>
            <span className="text-muted-foreground">{time}</span>
          </li>
        );
      })}
    </ol>
  );
}

function Extras({ j }: { j: JobView }) {
  return (
    <>
      {j.log?.warnings.length ? (
        <ul className="space-y-0.5 text-xs text-warn">
          {j.log.warnings.map((w) => (
            <li key={w}>警告：{w}</li>
          ))}
        </ul>
      ) : null}
      {j.log?.notes.length ? <div className="space-y-0.5 text-xs text-muted-foreground">{j.log.notes.map((n) => <div key={n}>{n}</div>)}</div> : null}
    </>
  );
}

function LogTail({ j, open, toggle }: { j: JobView; open: boolean; toggle: () => void }) {
  if (!j.log?.tail.length) return null;
  return (
    <>
      <Button variant="ghost" size="sm" onClick={toggle}>{open ? '收起輸出' : '即時輸出'}</Button>
      {open && (
        <pre
          ref={(el) => {
            if (el) el.scrollTop = el.scrollHeight;
          }}
          className="col-span-full max-h-56 w-full overflow-auto whitespace-pre-wrap rounded-lg bg-muted p-3 font-mono text-xs"
        >
          {j.log.tail.join('\n')}
        </pre>
      )}
    </>
  );
}

function Running({ j }: { j: JobView }) {
  const { act } = useStore();
  const [log, setLog] = useState(false);
  const e = j.eta;
  const cur = e.steps.find((s) => s.state === 'running');
  const sub = j.log?.sub;
  const started = j.started ? Date.parse(j.started) : null;
  const basis = e.overdue ? '這一步比平常久，剩餘時間只是猜的' : e.basis === 'rate' ? '依即時速率推算' : '依之前的工作按大小推估';
  return (
    <div className="space-y-3 rounded-lg border p-4">
      <div className="flex items-start gap-2">
        <Spinner className="mt-0.5" />
        <div className="flex-1">
          <div className="font-medium">{j.title}</div>
          <Muted className="text-xs">{j.from}</Muted>
        </div>
        <Button variant="destructive" size="sm" onClick={() => confirmBox(`停止${j.title}？做到一半的輸出會留著，重做時要先刪掉。`) && void act(() => api(`/jobs/${j.id}/cancel`, {}), '已停止')}>停止</Button>
      </div>
      <div className="grid grid-cols-4 items-end gap-3">
        <div className="text-3xl font-semibold tabular-nums">{Math.floor(e.frac * 100)}<span className="text-base text-muted-foreground">%</span></div>
        <Stat label="預計剩下" value={<>約 <Until ms={e.finishAt} /></>} sub={`${fmtClock(e.finishAt)} 左右完成`} />
        <Stat label="已經過" value={started ? <Since ms={started} /> : '—'} sub={started ? `${fmtClock(started)} 開始` : ''} />
        <Stat label="速率" value={e.rate ? `${fmtRate(e.rate.perSec)} ${e.rate.unit}/秒` : '—'} sub={e.rate ? '最近一分鐘' : '這一步沒有數字可量'} />
      </div>
      <Progress value={e.frac * 100} />
      <Stepper j={j} />
      {cur ? (
        <div className="space-y-1.5 rounded-lg bg-muted px-3 py-2">
          <div className="flex items-center text-sm">
            <strong className="flex-1">第 {cur.n}/{e.steps.length} 步：{cur.name}</strong>
            {sub && sub.of > 0 && <span className="font-mono text-xs">{sub.n.toLocaleString()} / {sub.of.toLocaleString()}</span>}
          </div>
          <Progress value={(e.stepFrac ?? 0) * 100} className="h-1" />
          <div className="text-xs text-muted-foreground">{e.stepRemaining !== null ? `這一步剩約 ${fmtApprox(e.stepRemaining)}・` : ''}{basis}</div>
        </div>
      ) : (
        <Muted className="text-xs">{j.log ? '步驟之間的檢查…' : '剛開始，還沒有輸出'}</Muted>
      )}
      <Extras j={j} />
      <div className="flex flex-wrap items-center gap-2">
        <LogTail j={j} open={log} toggle={() => setLog(!log)} />
        <LinkButton href={`/api/jobs/${j.id}/log`} variant="ghost" size="sm">完整 log ↗</LinkButton>
      </div>
    </div>
  );
}

const Stat = ({ label, value, sub }: { label: string; value: React.ReactNode; sub: string }) => (
  <div className="min-w-0">
    <div className="text-xs text-muted-foreground">{label}</div>
    <div className="truncate text-sm font-medium">{value}</div>
    <div className="truncate text-xs text-muted-foreground">{sub}</div>
  </div>
);

function Queued({ j, pos }: { j: JobView; pos: number }) {
  const { act } = useStore();
  const e = j.eta;
  return (
    <div className="flex items-center gap-3 rounded-lg border px-3 py-2">
      <span className="grid size-6 place-items-center rounded-full bg-muted text-xs tabular-nums">{pos}</span>
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-medium">{j.title}</div>
        <div className="truncate text-xs text-muted-foreground">{j.from}</div>
      </div>
      <div className="text-right text-xs">
        <div>約 {fmtApprox(e.remaining)}</div>
        <div className="text-muted-foreground">{e.startAt ? `${fmtClock(e.startAt)} 開始 → ${fmtClock(e.finishAt)} 完成` : ''}</div>
      </div>
      <Button variant="secondary" size="sm" onClick={() => void act(() => api(`/jobs/${j.id}/cancel`, {}), '已取消')}>取消</Button>
    </div>
  );
}

function Failure({ j }: { j: JobView }) {
  const { act } = useStore();
  const l = j.log;
  if (j.status === 'interrupted') return <p className="text-sm text-destructive">中斷：伺服器回來時這個工作已經不在跑了（電腦重開、被強制結束…）。輸出可能只做了一半，再跑一次會先問要不要刪掉舊的。</p>;
  if (l?.existing?.length) {
    const paths = l.existing;
    return (
      <div className="space-y-2">
        <p className="text-sm text-destructive">輸出已經存在，腳本沒有動它們。要重做得先刪掉這些：</p>
        <ul className="rounded-lg bg-muted px-3 py-2 font-mono text-xs">
          {paths.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
        <Button variant="destructive" size="sm" onClick={() => confirmBox(`確定刪掉這些再重做？刪了就回不來：\n\n${paths.join('\n')}`) && void act(() => api(`/jobs/${j.id}/redo`, {}), `已刪掉舊的輸出，重新排入${j.title}`)}>刪掉舊的再重做</Button>
      </div>
    );
  }
  const reason = l?.failure ?? l?.tail[l.tail.length - 1] ?? '沒有輸出';
  return <p className="text-sm text-destructive">失敗：{reason}{j.exitCode !== undefined ? `（結束碼 ${j.exitCode}）` : ''}</p>;
}

function tagOf(j: JobView) {
  switch (j.status) {
    case 'done':
      return j.log?.warnings.length ? <Badge variant="secondary">完成（有警告）</Badge> : <Badge variant="secondary">完成</Badge>;
    case 'failed':
      return <Badge variant="destructive">失敗</Badge>;
    case 'interrupted':
      return <Badge variant="destructive">中斷</Badge>;
    case 'canceled':
      return <Badge variant="outline">已取消</Badge>;
    default:
      return null;
  }
}

function History({ j }: { j: JobView }) {
  const { act } = useStore();
  const [log, setLog] = useState(false);
  const failed = j.status === 'failed' || j.status === 'interrupted';
  const st = j.started ? Date.parse(j.started) : null;
  const en = j.finished ? Date.parse(j.finished) : null;
  const out = j.output;
  const Icon = j.status === 'done' ? Check : failed ? X : j.status === 'canceled' ? Minus : AlertTriangle;
  return (
    <div className="space-y-2 rounded-lg border px-3 py-2">
      <div className="flex items-center gap-2">
        <Icon className={cn('size-4', j.status === 'done' ? 'text-ok' : failed ? 'text-destructive' : 'text-muted-foreground')} />
        <span className="flex-1 truncate text-sm font-medium">{j.title}</span>
        {tagOf(j)}
        <span className="text-xs text-muted-foreground">{[st && en ? fmtDuration((en - st) / 1000) : '', fmtTime(j.finished ?? j.created)].filter(Boolean).join('・')}</span>
      </div>
      {failed && (
        <>
          <Muted className="text-xs">{j.from}</Muted>
          <Stepper j={j} />
          <Failure j={j} />
        </>
      )}
      {j.status === 'done' && (
        <>
          {out && <div className="font-mono text-xs">{out.path}（{fmtBytes(out.bytes)}）</div>}
          <Extras j={j} />
        </>
      )}
      <div className="flex flex-wrap items-center gap-2">
        {j.sceneId && <LinkButton href={sceneUrl(j.sceneId)} variant="default" size="sm">走一圈 ↗</LinkButton>}
        {out && <Button size="sm" onClick={() => void act(() => api(`/jobs/${j.id}/reveal`, {}))}>在 Finder 顯示</Button>}
        {(failed || j.status === 'canceled') && !j.log?.existing?.length && (
          <Button variant="secondary" size="sm" onClick={() => void act(() => api('/jobs', retrySpec(j)), `已重新排入${j.title}`)}>再跑一次</Button>
        )}
        {failed && <LogTail j={j} open={log} toggle={() => setLog(!log)} />}
        {j.started && <LinkButton href={`/api/jobs/${j.id}/log`} variant="ghost" size="sm">完整 log ↗</LinkButton>}
      </div>
    </div>
  );
}

export function JobsSheet() {
  const { state, jobsOpen, setJobsOpen } = useStore();
  const [all, setAll] = useState(false);
  const jobs = state?.jobs ?? [];
  const active = jobs.filter(isActive).reverse(); // 舊的在前＝執行順序
  const running = active.filter((j) => j.status === 'running');
  const queued = active.filter((j) => j.status === 'queued');
  const finished = jobs.filter((j) => !isActive(j) && j.project === state?.current);
  const shown = all ? finished : finished.slice(0, 8);
  const last = active.length ? active[active.length - 1].eta.finishAt : 0;
  return (
    <Sheet open={jobsOpen} onOpenChange={setJobsOpen}>
      <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-xl">
        <SheetHeader>
          <SheetTitle>工作</SheetTitle>
          <SheetDescription>{active.length ? `一次只跑一個（很吃 CPU 和記憶體）。全部約 ${fmtClock(last)} 做完。` : '現在沒有在跑的工作。'}</SheetDescription>
        </SheetHeader>
        <div className="space-y-3 px-4 pb-6">
          {running.map((j) => (
            <Running key={j.id} j={j} />
          ))}
          {active.length > 0 && !running.length && <Muted className="text-xs">排隊中的工作要等 Blockyard 開著才會開始。</Muted>}
          {queued.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-sm font-semibold">排隊</h3>
              {queued.map((j, i) => (
                <Queued key={j.id} j={j} pos={i + 1 + running.length} />
              ))}
            </div>
          )}
          <div className="flex items-center pt-3">
            <h3 className="flex-1 text-sm font-semibold">紀錄 <span className="text-xs font-normal text-muted-foreground">{finished.length ? `${state?.current}/工作紀錄・${finished.length} 筆` : ''}</span></h3>
            {finished.length > 8 && <Button variant="ghost" size="sm" onClick={() => setAll(!all)}>{all ? '只看最近' : '顯示全部'}</Button>}
          </div>
          {finished.length ? shown.map((j) => <History key={j.id} j={j} />) : <Muted>這個專案還沒有做完的工作。</Muted>}
        </div>
      </SheetContent>
    </Sheet>
  );
}
