import { ChevronRight, Clapperboard, Copy, Download, FolderOpen, Footprints, ImageIcon, PencilRuler, Video } from 'lucide-react';
import { useState } from 'react';
import { toast } from 'sonner';
import type { JobView, ProjectView, SegmentView } from '../../api-middleware';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';
import { Label } from '@/components/ui/label';
import { Progress } from '@/components/ui/progress';
import { AiLog, gameRel, useAiRuns } from './AiLog';
import { api } from './api';
import { confirmBox, LinkButton, Muted, Section, Spinner, StepBar, Until } from './bits';
import { drawUrl, fileUrl, fmtApprox, fmtClock, fmtDuration, fmtTime, gameFileUrl, gameSummary, isActive, jobsOfSpace, mainTake, primaryAction, type Space, sceneUrl, spaceSteps, spaceWarnings, thumbUrl, tourUrl, verbOf } from './lib';
import { useStore } from './store';

/** 進行中工作的一行進度（量尺寸跑中顯示百分比與預估剩餘時間） */
export function JobLine({ j }: { j: JobView }) {
  const run = j.status === 'running';
  return (
    <div className="rounded-lg border px-3 py-2">
      <div className="flex items-center gap-2 text-sm">
        {run && <Spinner />}
        <span className="flex-1">{run ? `${verbOf(j.kind)} ${Math.floor(j.eta.frac * 100)}%` : `${verbOf(j.kind)}排隊中`}</span>
        {run ? (
          <span className="text-muted-foreground">
            剩約 <Until ms={j.eta.finishAt} />
          </span>
        ) : (
          j.eta.startAt && <span className="text-muted-foreground">{fmtClock(j.eta.startAt)} 開始</span>
        )}
      </div>
      {run && <Progress value={j.eta.frac * 100} className="mt-2 h-1.5" />}
    </div>
  );
}

export function SpaceView({ project, space }: { project: ProjectView; space: Space }) {
  const { state, act, openDialog, select, grouped } = useStore();
  const projJobs = state?.jobs.filter((j) => j.project === project.name) ?? [];
  const mine = jobsOfSpace(space, projJobs.filter(isActive)).reverse();
  const steps = spaceSteps(space, mine);
  const { primary, walkable } = primaryAction(space, mine);
  const game = space.game;
  const gameReady = Boolean(game?.model.exists);
  const t = mainTake(space);
  const gameName = game?.name ?? space.name;
  const aiBusy = mine.filter((j) => j.kind === 'ai').length;
  const runs = useAiRuns(project.name, gameName, `${game?.ai?.lastRun ?? ''}|${aiBusy}`);
  const lastRun = runs?.length ? runs[0] : null;
  const warns = spaceWarnings(space);
  const walkUrl = game?.model.exists ? sceneUrl(game.model.id) : null;
  const touring = mine.some((j) => j.kind === 'tour');

  const enqueue = (body: Record<string, unknown>, ok: string) => act(() => api('/jobs', { project: project.name, ...body }), ok);
  const doPrimary = () => {
    switch (primary.kind) {
      case 'record':
        return openDialog('record', space.name);
      case 'build':
        return void enqueue({ kind: 'build', segment: t!.folder }, `已排入：量尺寸「${t!.name}」`);
      case 'ai':
        return void enqueue({ kind: 'ai', name: gameName, mode: 'new' }, `已排入：AI 重建「${gameName}」`);
      case 'fix':
        return void enqueue({ kind: 'ai', name: gameName, mode: 'notes' }, '已排入：AI 修旗子');
      case 'gamebuild':
        return void enqueue({ kind: 'gamebuild', name: gameName }, `已排入：建空間「${gameName}」`);
      case 'walk':
        return void (walkUrl && window.open(walkUrl, '_blank'));
      case 'busy':
        return;
    }
  };

  const copyTask = async (mode: 'new' | 'notes') => {
    try {
      const r = await api<{ text: string }>(`/ai/prompt?project=${encodeURIComponent(project.name)}&name=${encodeURIComponent(gameName)}&mode=${mode}`);
      await navigator.clipboard.writeText(r.text);
      toast.success('已複製任務，貼給你的 AI 工具');
    } catch {
      toast.error('這個功能還沒接好');
    }
  };

  const thumb = thumbUrl(project.name, game) ?? (lastRun?.compare ? fileUrl(project.name, gameRel(gameName, lastRun.compare)) : null);
  const host = game && !gameReady ? grouped?.areas.filter((a) => a.game && game.usedBy.includes(a.game.name)) : [];

  return (
    <div>
      <div className="mb-1 flex items-baseline gap-3">
        <h1 className="text-xl font-semibold">{space.name}</h1>
        <span className="text-xs text-muted-foreground">
          {[space.takes.length ? `${space.takes.length} 次錄影` : '', t?.started ? `最近 ${fmtTime(t.started)}` : '', game && gameReady ? gameSummary(game) : ''].filter(Boolean).join('・')}
        </span>
      </div>
      {warns.length > 0 && (
        <ul className="mt-2 space-y-1 rounded-lg border border-warn/40 bg-warn/10 px-3 py-2 text-sm">
          {warns.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
      <div className="mt-4">
        <StepBar steps={steps} />
      </div>
      {mine.length > 0 && (
        <div className="mt-3 space-y-2">
          {mine.slice(0, 3).map((j) => (
            <JobLine key={j.id} j={j} />
          ))}
        </div>
      )}

      <button
        type="button"
        disabled={!walkUrl}
        onClick={() => walkUrl && window.open(walkUrl, '_blank')}
        className="group relative mt-4 flex aspect-[16/7] w-full items-center justify-center overflow-hidden rounded-lg border bg-muted enabled:hover:border-primary/60"
      >
        {thumb ? (
          <img src={thumb} alt={`${space.name} 縮圖`} className="size-full object-cover" />
        ) : (
          <span className="flex flex-col items-center gap-2 text-muted-foreground">
            <ImageIcon className="size-8" />
            <span className="text-sm">{walkUrl ? '點一下進去走一圈' : '還沒有縮圖'}</span>
          </span>
        )}
        {walkUrl && (
          <span className="absolute bottom-3 right-3 flex items-center gap-1.5 rounded-lg bg-background/90 px-3 py-1.5 text-sm font-medium opacity-0 transition-opacity group-hover:opacity-100">
            <Footprints className="size-4" /> 進去走一圈
          </span>
        )}
      </button>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Button size="lg" disabled={primary.disabled} onClick={doPrimary}>
          {primary.kind === 'busy' ? <Spinner /> : primary.kind === 'walk' || primary.kind === 'fix' ? <Footprints /> : primary.kind === 'record' ? <Video /> : null}
          {primary.label}
        </Button>
        {walkable && walkUrl && <LinkButton href={walkUrl}><Footprints /> 進去走一圈</LinkButton>}
        {game && gameReady && (
          <>
            {game.tour && <LinkButton href={tourUrl(project.name, game.name, game.tour)}><Clapperboard /> 看導覽影片</LinkButton>}
            <Button
              variant="secondary"
              disabled={touring}
              onClick={() => void enqueue({ kind: 'tour', name: game.name }, `已排入：導覽影片「${game.name}」`)}
            >
              <Clapperboard /> {game.tour ? '重做導覽影片' : '做導覽影片'}
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="secondary">
                  <Download /> 輸出
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start">
                <DropdownMenuItem onSelect={() => void enqueue({ kind: 'roblox', name: game.name }, `已排入：輸出 Roblox 模型「${game.name}」`)}>輸出 Roblox 模型</DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <a href={gameFileUrl(game.model.id, 'scene.glb', game.updated)} download={`${game.name}.glb`}>下載 scene.glb</a>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <a href={gameFileUrl(game.model.id, 'collision.glb', game.updated)} download={`${game.name}-碰撞.glb`}>下載 collision.glb</a>
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </>
        )}
        {game?.hasDrawing && (
          <LinkButton href={drawUrl(project.name, game.name)} variant="ghost"><PencilRuler /> 畫佈局</LinkButton>
        )}
        {(gameReady || (t?.valid && t.model.exists)) && (
          <Button variant="ghost" onClick={() => void copyTask(gameReady && (game?.notes?.open ?? 0) > 0 ? 'notes' : 'new')}>
            <Copy /> 複製任務
          </Button>
        )}
      </div>
      {game && gameReady && (
        <div className="mt-3 flex items-center gap-2">
          <Checkbox
            id="watch"
            checked={Boolean(game.watching)}
            onCheckedChange={(v) => void act(() => api('/ai/watch', { project: project.name, name: game.name, on: v === true }), v === true ? '已開始盯著新旗子' : '已停止')}
          />
          <Label htmlFor="watch" className="font-normal text-muted-foreground">有新旗子就自動讓 AI 修</Label>
        </div>
      )}
      {game && !gameReady && game.usedBy.length > 0 && (
        <Muted className="mt-3">
          這個空間是「{game.usedBy.join('」「')}」的一部分，不能單獨走。
          {host?.map((a) => (
            <Button key={a.scene.name} variant="link" className="h-auto px-1 py-0" onClick={() => select({ kind: 'scene', name: a.scene.name })}>前往「{a.scene.name}」</Button>
          ))}
        </Muted>
      )}

      <Section title="AI 紀錄" hint="最近一輪">
        <AiLog project={project.name} name={gameName} runs={runs} />
      </Section>

      <Section title="進階">
        <Advanced project={project} space={space} active={mine} />
      </Section>
    </div>
  );
}

function Advanced({ project, space, active }: { project: ProjectView; space: Space; active: JobView[] }) {
  const { openDialog, select } = useStore();
  const [open, setOpen] = useState(false);
  const game = space.game;
  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <CollapsibleTrigger asChild>
        <Button variant="ghost" size="sm" className="-ml-2">
          <ChevronRight className={open ? 'rotate-90' : ''} /> 每次錄影、快速檢查、資料夾
        </Button>
      </CollapsibleTrigger>
      <CollapsibleContent className="mt-2 space-y-3">
        {space.takes.length === 0 && <Muted>這個空間沒有錄影。</Muted>}
        {space.takes.map((t) => (
          <TakeRow key={t.folder} project={project} take={t} active={active} />
        ))}
        <div className="flex items-center gap-3">
          <Muted className="flex-1 text-xs">補錄時段名打「{space.name}」，就會歸到這個空間。</Muted>
          <Button variant="secondary" size="sm" onClick={() => openDialog('record', space.name)}>
            <Video /> 補錄這個空間
          </Button>
        </div>
        {space.areas.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="text-muted-foreground">所在場景</span>
            {space.areas.map((n) => (
              <Button key={n} variant="outline" size="sm" onClick={() => select({ kind: 'scene', name: n })}>{n}</Button>
            ))}
          </div>
        )}
        <div className="space-y-0.5 text-xs text-muted-foreground">
          {game && (
            <>
              {game.updated && <div>更新：{fmtTime(game.updated)}</div>}
              {game.sourceLabel && <div>參考的量尺寸：{game.sourceLabel}{game.sourceId ? '' : '（找不到它的模型）'}</div>}
              {game.modules.length > 0 && <div>合併模組：{game.modules.join('、')}</div>}
              <div className="font-mono">{project.name}/遊戲版/{game.name}</div>
            </>
          )}
          {space.takes.map((x) => (
            <div key={x.folder} className="font-mono">{project.name}/段/{x.folder}</div>
          ))}
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
}

function TakeRow({ project, take: t, active }: { project: ProjectView; take: SegmentView; active: JobView[] }) {
  const { act } = useStore();
  const busy = (kind: string) => active.some((j) => j.segment === t.folder && j.kind === kind);
  const run = (kind: 'preview' | 'build') => act(() => api('/jobs', { kind, project: project.name, segment: t.folder }), `已排入：${kind === 'preview' ? '快速檢查' : '量尺寸'}「${t.name}」`);
  const redo = (kind: 'preview' | 'build') => {
    const what = kind === 'preview' ? '快速檢查' : '量尺寸';
    const dir = kind === 'preview' ? '預覽' : '模型';
    if (!confirmBox(`刪掉「${t.name}」的${what}（段/${t.folder}/${dir}/）再重做？\n刪了就回不來。原始錄影、遊戲版不會動。`)) return;
    void act(() => api('/rebuild', { project: project.name, segment: t.folder, kind }), `已刪掉舊的${what}，重新排入`);
  };
  const reveal = async () => {
    const rel = `段/${t.folder}`;
    try {
      await api('/reveal', { project: project.name, path: rel });
    } catch {
      await navigator.clipboard.writeText(`${project.name}/${rel}`).catch(() => undefined);
      toast.error('在 Finder 顯示還沒接好，已複製路徑');
    }
  };
  const line = (label: string, kind: 'preview' | 'build') => {
    const out = kind === 'preview' ? t.preview : t.model;
    const est = kind === 'preview' ? t.estimate.preview : t.estimate.build;
    const status = busy(kind) ? '排隊或進行中' : out.exists ? `${fmtTime(out.finished)} 做的${out.seconds ? `・花 ${fmtDuration(out.seconds)}` : ''}` : out.dir ? '沒做完' : '還沒有';
    return (
      <div className="flex items-center gap-2 text-sm">
        <span className="w-20 shrink-0">{label}</span>
        <span className={`flex-1 ${out.dir && !out.exists && !busy(kind) ? 'text-destructive' : 'text-muted-foreground'}`}>{status}</span>
        {out.exists && <LinkButton href={sceneUrl(out.id)} variant="ghost" size="sm">查看</LinkButton>}
        {t.valid &&
          (out.dir ? (
            <Button variant="ghost" size="sm" disabled={busy(kind)} onClick={() => redo(kind)}>刪掉重做</Button>
          ) : (
            <Button variant="secondary" size="sm" disabled={busy(kind)} onClick={() => void run(kind)}>
              {kind === 'preview' ? '快速檢查' : '開始量尺寸'}
              <span className="text-xs text-muted-foreground">約 {fmtApprox(est)}</span>
            </Button>
          ))}
      </div>
    );
  };
  return (
    <div className="space-y-2 rounded-lg border p-3">
      <div className="flex items-center gap-2">
        <strong className="text-sm">{t.name}</strong>
        {!t.valid && <span className="text-xs text-destructive">不完整</span>}
        <span className="flex-1 text-xs text-muted-foreground">
          {[fmtTime(t.started), t.seconds !== null ? fmtDuration(t.seconds) : '', t.frames !== null ? `${t.frames.toLocaleString()} 幀` : '', t.fps !== null ? `${t.fps} fps` : '', t.device ?? ''].filter(Boolean).join('・')}
        </span>
        <Button variant="ghost" size="sm" onClick={() => void reveal()}>
          <FolderOpen /> 在 Finder 顯示
        </Button>
      </div>
      {line('量尺寸', 'build')}
      {line('快速檢查', 'preview')}
    </div>
  );
}
