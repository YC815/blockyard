import { Check, CircleAlert, Layers, PencilRuler, Plus, Video } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { Spinner } from './bits';
import { isActive, jobsOfSpace, spaceBadge, spaceSteps } from './lib';
import { useStore } from './store';

export function Sidebar() {
  const { state, grouped, selection, select, openDialog } = useStore();
  const active = state?.jobs.filter((j) => isActive(j) && j.project === state.current) ?? [];
  const item = (on: boolean) =>
    cn('flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-sm hover:bg-accent', on && 'bg-accent font-medium');
  return (
    <aside className="flex w-60 shrink-0 flex-col border-r">
      <nav className="flex-1 overflow-y-auto p-3">
        <div className="mb-1 px-2.5 text-xs font-medium text-muted-foreground">空間</div>
        {grouped?.spaces.length === 0 && <p className="px-2.5 py-1 text-xs text-muted-foreground">還沒有空間</p>}
        {grouped?.spaces.map((sp) => {
          const badge = spaceBadge(spaceSteps(sp, jobsOfSpace(sp, active)));
          return (
            <button key={sp.name} className={item(selection?.kind === 'space' && selection.name === sp.name)} onClick={() => select({ kind: 'space', name: sp.name })}>
              <span className="flex-1 truncate">{sp.name}</span>
              {badge.kind === 'done' && <Check className="size-4 text-ok" aria-label="完成" />}
              {badge.kind === 'busy' && <Spinner />}
              {badge.kind === 'missing' && <span className="text-xs tabular-nums text-muted-foreground">{badge.n}/5</span>}
            </button>
          );
        })}
        <div className="mb-1 mt-5 flex items-center px-2.5 text-xs font-medium text-muted-foreground">
          <span className="flex-1">場景</span>
          <Button variant="ghost" size="icon-xs" aria-label="接新場景" title="接新場景（好幾個空間接起來）" onClick={() => openDialog('merge')} disabled={!state?.current}>
            <Plus />
          </Button>
        </div>
        {grouped?.areas.length === 0 && <p className="px-2.5 py-1 text-xs text-muted-foreground">好幾個空間接起來，可以一路走過去</p>}
        {grouped?.areas.map((a) => {
          const busy = active.some((j) => j.kind === 'merge' && j.name === a.scene.name);
          return (
            <button key={a.scene.name} className={item(selection?.kind === 'scene' && selection.name === a.scene.name)} onClick={() => select({ kind: 'scene', name: a.scene.name })}>
              <Layers className="size-4 text-muted-foreground" />
              <span className="flex-1 truncate">{a.scene.name}</span>
              {busy ? <Spinner /> : !a.scene.model.exists ? <CircleAlert className="size-4 text-warn" aria-label="沒做完" /> : null}
            </button>
          );
        })}
      </nav>
      <div className="flex flex-col gap-2 border-t p-3">
        <Button variant="secondary" size="sm" disabled={!state?.current} onClick={() => openDialog('record')}>
          <Video /> 錄新空間
        </Button>
        <Button variant="ghost" size="sm" disabled={!state?.current} onClick={() => openDialog('draw')}>
          <PencilRuler /> 手畫空間
        </Button>
      </div>
    </aside>
  );
}
