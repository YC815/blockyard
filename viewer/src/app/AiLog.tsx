import { Check, ChevronRight, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import Markdown from 'react-markdown';
import { Badge } from '@/components/ui/badge';
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible';
import { type AiRun, type AiTask, api } from './api';
import { Muted } from './bits';
import { fileUrl, fmtTime } from './lib';

/** 相對路徑（可含 ../）接在資料夾後面 */
export function joinRel(dir: string, rel: string): string {
  const out = dir.split('/').filter(Boolean);
  for (const part of rel.split('/')) {
    if (part === '..') out.pop();
    else if (part !== '.' && part !== '') out.push(part);
  }
  return out.join('/');
}

export const gameRel = (name: string, rel: string) => joinRel(`遊戲版/${name}`, rel);

/** 抓這個遊戲版的 AI 執行紀錄；lastRun 或進行中的工作數變了就重抓。null＝還沒有（或後端沒接好） */
export function useAiRuns(project: string, name: string, dep: string): AiRun[] | null {
  const [runs, setRuns] = useState<AiRun[] | null>(null);
  useEffect(() => {
    let cancel = false;
    api<AiRun[]>(`/ai/runs?project=${encodeURIComponent(project)}&name=${encodeURIComponent(name)}`)
      .then((r) => !cancel && setRuns(Array.isArray(r) ? r : null))
      .catch(() => !cancel && setRuns(null));
    return () => {
      cancel = true;
    };
  }, [project, name, dep]);
  return runs;
}

function Report({ project, name, task }: { project: string; name: string; task: AiTask }) {
  const [text, setText] = useState<string | null>(null);
  const [err, setErr] = useState('');
  const path = task.report ? gameRel(name, task.report) : null;
  useEffect(() => {
    if (!path) return;
    fetch(fileUrl(project, path))
      .then((r) => (r.ok ? r.text() : Promise.reject(new Error(`讀不到報告（${r.status}）`))))
      .then(setText)
      .catch((e: Error) => setErr(e.message));
  }, [project, path]);
  const dir = path ? path.split('/').slice(0, -1).join('/') : '';
  if (!path) return <Muted>這份任務沒有報告。</Muted>;
  if (err) return <Muted>{err}</Muted>;
  if (text === null) return <Muted>讀取中…</Muted>;
  return (
    <div className="space-y-2 text-sm leading-relaxed [&_code]:rounded [&_code]:bg-muted [&_code]:px-1 [&_h1]:text-base [&_h1]:font-semibold [&_h2]:font-semibold [&_img]:max-w-full [&_img]:rounded-lg [&_li]:ml-4 [&_li]:list-disc [&_pre]:overflow-x-auto [&_pre]:rounded-lg [&_pre]:bg-muted [&_pre]:p-3">
      <Markdown
        urlTransform={(u) => (/^(https?:|data:|\/)/.test(u) ? u : fileUrl(project, joinRel(dir, u)))}
      >
        {text}
      </Markdown>
    </div>
  );
}

export function AiLog({ project, name, runs }: { project: string; name: string; runs: AiRun[] | null }) {
  const last = runs && runs.length ? runs[0] : null;
  if (!last) return <Muted>AI 還沒做過。按上面的「AI 重建」開始。</Muted>;
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2 text-sm">
        <Badge variant={last.ok === false ? 'destructive' : 'secondary'}>{last.mode === 'notes' ? '修旗子' : '重建'}</Badge>
        <span className="text-muted-foreground">{fmtTime(last.started)}</span>
        {last.incomplete || last.ok === null ? <span className="text-muted-foreground">進行中或中斷</span> : last.ok ? <Check className="size-4 text-ok" /> : <X className="size-4 text-destructive" />}
        {last.items !== null && <span className="text-muted-foreground">{last.items} 件</span>}
        {last.error && <span className="text-destructive">{last.error}</span>}
        {last.build_ok === false && <span className="text-destructive">建置失敗</span>}
      </div>
      {last.tasks.map((t) => (
        <Collapsible key={t.code} className="rounded-lg border">
          <CollapsibleTrigger className="group flex w-full items-center gap-2 px-3 py-2 text-left text-sm">
            <ChevronRight className="size-4 transition-transform group-data-[state=open]:rotate-90" />
            <span className="font-medium">{t.role}</span>
            <span className="flex-1 truncate text-muted-foreground">{t.brief}</span>
            {t.ok ? <Check className="size-4 text-ok" /> : <X className="size-4 text-destructive" />}
          </CollapsibleTrigger>
          <CollapsibleContent className="border-t px-3 py-3">
            <Report project={project} name={name} task={t} />
          </CollapsibleContent>
        </Collapsible>
      ))}
      {last.compare && <img src={fileUrl(project, gameRel(name, last.compare))} alt="前後對照" className="w-full rounded-lg border" />}
    </div>
  );
}
