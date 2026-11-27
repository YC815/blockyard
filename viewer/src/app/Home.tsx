import { Box, FolderPlus, Hammer, Video } from 'lucide-react';
import type { ProjectView } from '../../api-middleware';
import { Button } from '@/components/ui/button';
import { api } from './api';
import { confirmBox, Muted, Spinner } from './bits';
import { buildTodo, fmtApprox, isActive, jobsOfSpace, primaryAction, spaceBadge, spaceSteps, thumbUrl } from './lib';
import { useStore } from './store';

export function NoProject() {
  const { state, act, openDialog } = useStore();
  const has = (state?.projects.length ?? 0) > 0;
  return (
    <div className="mx-auto mt-24 max-w-md text-center">
      <FolderPlus className="mx-auto size-10 text-muted-foreground" />
      <h1 className="mt-4 text-xl font-semibold">{has ? '先選一個專案' : '建立第一個專案'}</h1>
      <Muted className="mt-2">錄影、量好的尺寸、重建的空間都放在專案裡（一個專案＝一個資料夾，整包複製就能帶走）。</Muted>
      {has && (
        <div className="mt-4 flex flex-col gap-2">
          {state!.projects.map((p) => (
            <Button key={p.name} variant="outline" onClick={() => void act(() => api('/current', { name: p.name }), `已切換到專案「${p.name}」`)}>
              <span className="flex-1 text-left">{p.name}</span>
              <span className="text-xs text-muted-foreground">{p.segments} 段錄影</span>
            </Button>
          ))}
        </div>
      )}
      <Button className="mt-4" size="lg" variant={has ? 'secondary' : 'default'} onClick={() => openDialog('project')}>
        {has ? '新專案' : '建立第一個專案'}
      </Button>
    </div>
  );
}

export function ProjectHome({ project }: { project: ProjectView }) {
  const { state, grouped, act, select, openDialog } = useStore();
  const active = state?.jobs.filter((j) => isActive(j) && j.project === project.name) ?? [];
  /** 卡片下的小字：下一步要按什麼（同空間頁的藍色按鈕） */
  const next = (sp: Parameters<typeof primaryAction>[0]) => {
    const p = primaryAction(sp, jobsOfSpace(sp, active)).primary;
    return p.kind === 'busy' ? p.label : p.kind === 'walk' ? '完成・可以進去走一圈' : `下一步：${p.label}`;
  };
  const todo = buildTodo(project, active);
  const total = todo.reduce((a, x) => a + x.estimate.build, 0);
  if (!grouped) return null;
  if (!grouped.spaces.length && !grouped.areas.length) {
    return (
      <div className="mx-auto mt-24 max-w-md text-center">
        <Video className="mx-auto size-10 text-muted-foreground" />
        <h1 className="mt-4 text-xl font-semibold">這個專案還沒有空間</h1>
        <Muted className="mt-2">拿相機走一圈錄下來，剩下的量尺寸、AI 重建都會自動排。沒有相機也可以在左下角「手畫空間」。</Muted>
        <Button className="mt-5" size="lg" onClick={() => openDialog('record')}>
          <Video /> 錄第一個空間
        </Button>
      </div>
    );
  }
  return (
    <div>
      <div className="flex items-center gap-3">
        <div className="flex-1">
          <h1 className="text-xl font-semibold">{project.name}</h1>
          <Muted>{[`${grouped.spaces.length} 個空間`, `${grouped.areas.length} 個場景`, project.note].filter(Boolean).join('・')}</Muted>
        </div>
        {todo.length > 0 && (
          <Button
            variant="secondary"
            onClick={() => {
              if (!confirmBox(`把 ${todo.length} 次錄影排進佇列量尺寸？一次跑一個，全部約 ${fmtApprox(total)}。`)) return;
              void act(() => api('/build-all', { project: project.name }), `已排入 ${todo.length} 個`);
            }}
          >
            <Hammer /> 全部量尺寸
            <span className="text-xs text-muted-foreground">{todo.length} 個・約 {fmtApprox(total)}</span>
          </Button>
        )}
      </div>
      <div className="mt-6 grid grid-cols-2 gap-3">
        {grouped.spaces.map((sp) => {
          const steps = spaceSteps(sp, jobsOfSpace(sp, active));
          const b = spaceBadge(steps);
          const img = thumbUrl(project.name, sp.game);
          return (
            <button key={sp.name} onClick={() => select({ kind: 'space', name: sp.name })} className="flex gap-3 rounded-lg border p-3 text-left hover:border-primary/60">
              {img ? (
                <img src={img} alt="" loading="lazy" className="aspect-video w-28 shrink-0 rounded-md object-cover" />
              ) : (
                <span className="flex aspect-video w-28 shrink-0 items-center justify-center rounded-md bg-muted text-muted-foreground"><Box className="size-5" /></span>
              )}
              <span className="flex min-w-0 flex-1 flex-col justify-center">
                <span className="flex items-center gap-2">
                  <span className="flex-1 truncate font-medium">{sp.name}</span>
                  {b.kind === 'busy' && <Spinner />}
                </span>
                <span className="mt-2 flex gap-1" aria-hidden>
                  {steps.map((s) => (
                    <span key={s.key} className={`h-1.5 flex-1 rounded-full ${s.state === 'done' ? 'bg-ok' : s.state === 'skipped' ? 'bg-ok/35' : s.state === 'active' ? 'bg-warn' : 'bg-muted'}`} />
                  ))}
                </span>
                <span className="mt-1.5 truncate text-xs text-muted-foreground">{next(sp)}</span>
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
