import { Camera, ChevronDown, Download, EllipsisVertical, ListChecks, Package, Plus, RefreshCw, Send, Settings } from 'lucide-react';
import { toast } from 'sonner';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';
import { api } from './api';
import { Spinner } from './bits';
import { activeJobs, useStore } from './store';

export function TopBar() {
  const { state, offline, act, refresh, openDialog, setJobsOpen, setup } = useStore();
  const active = activeJobs(state);
  const running = active.some((j) => j.status === 'running');
  const camera = setup?.find((i) => /camera|相機/i.test(i.id) || /相機/.test(i.name));
  return (
    <header className="flex h-12 shrink-0 items-center gap-3 border-b px-4">
      <span className="text-base font-semibold tracking-tight">Blockyard</span>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="outline" size="sm" className="max-w-56">
            <span className="truncate">{state?.current ?? '選擇專案'}</span>
            <ChevronDown />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-64">
          {state && state.projects.length > 0 && <DropdownMenuLabel>切換專案</DropdownMenuLabel>}
          {state?.projects.map((p) => (
            <DropdownMenuItem
              key={p.name}
              onSelect={() => {
                if (p.name !== state.current) void act(() => api('/current', { name: p.name }), `已切換到專案「${p.name}」`);
              }}
            >
              <span className="flex-1 truncate">{p.name}</span>
              <span className="text-xs text-muted-foreground">{p.name === state.current ? '目前' : `${p.segments} 段錄影`}</span>
            </DropdownMenuItem>
          ))}
          {state && state.projects.length > 0 && <DropdownMenuSeparator />}
          <DropdownMenuItem onSelect={() => openDialog('project')}>
            <Plus /> 新專案…
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <span className="flex-1" />
      {offline && <Badge variant="destructive">連不到伺服器</Badge>}
      {camera && (
        <span className="max-w-64 truncate text-xs text-muted-foreground" title={camera.detail}>
          {camera.ok ? '相機就緒' : `相機：${camera.detail || '有問題'}`}
        </span>
      )}
      <Button variant="secondary" size="sm" onClick={() => setJobsOpen(true)}>
        {running ? <Spinner /> : <ListChecks />}
        工作
        {active.length > 0 && <Badge variant="default" className="px-1.5">{active.length}</Badge>}
      </Button>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" aria-label="更多">
            <EllipsisVertical />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-56">
          <DropdownMenuItem onSelect={() => openDialog('record', '@doctor')}>
            <Camera /> 相機自檢
          </DropdownMenuItem>
          <DropdownMenuItem disabled={!state?.current} onSelect={() => openDialog('pack', 'models')}>
            <Package /> 打包…
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => openDialog('import')}>
            <Download /> 匯入…
          </DropdownMenuItem>
          <DropdownMenuItem disabled={!state?.current} onSelect={() => openDialog('pack', 'remote')}>
            <Send /> 給別台電腦算…
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem onSelect={() => void refresh().then(() => toast.success('已重新整理'))}>
            <RefreshCw /> 重新整理
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => openDialog('settings')}>
            <Settings /> 設定
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </header>
  );
}
