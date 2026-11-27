import { TriangleAlert } from 'lucide-react';
import { useEffect } from 'react';
import { Button } from '@/components/ui/button';
import { Toaster } from '@/components/ui/sonner';
import { TooltipProvider } from '@/components/ui/tooltip';
import { Muted } from './bits';
import { Dialogs } from './Dialogs';
import { NoProject, ProjectHome } from './Home';
import { JobsSheet } from './JobsSheet';
import { SceneView } from './SceneView';
import { Sidebar } from './Sidebar';
import { SpaceView } from './SpaceView';
import { StoreProvider, useStore } from './store';
import { TopBar } from './TopBar';

function Main() {
  const { state, offline, space, scene, setupNotice, openDialog } = useStore();
  const project = state?.project ?? null;
  return (
    <main className="min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto max-w-[960px] p-6">
        {offline && (
          <div className="mb-4 rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">連不到伺服器：Blockyard 是不是被關掉了？重新打開它。</div>
        )}
        {setupNotice && (
          <div className="mb-4 flex items-center gap-3 rounded-lg border border-warn/40 bg-warn/10 px-3 py-2 text-sm">
            <TriangleAlert className="size-4 shrink-0 text-warn" />
            <span className="flex-1">{setupNotice}</span>
            <Button size="sm" variant="secondary" onClick={() => openDialog('settings')}>開設定</Button>
          </div>
        )}
        {!state ? <Muted>讀取中…</Muted> : !project ? <NoProject /> : scene ? <SceneView key={scene.scene.name} project={project} area={scene} /> : space ? <SpaceView key={space.name} project={project} space={space} /> : <ProjectHome project={project} />}
      </div>
    </main>
  );
}

export function App() {
  useEffect(() => {
    document.documentElement.classList.add('admin');
    document.title = 'Blockyard';
    const mq = matchMedia('(prefers-color-scheme: dark)');
    const apply = () => document.documentElement.classList.toggle('dark', mq.matches);
    apply();
    mq.addEventListener('change', apply);
    return () => mq.removeEventListener('change', apply);
  }, []);
  return (
    <TooltipProvider>
      <StoreProvider>
        <div className="flex h-full flex-col">
          <TopBar />
          <div className="flex min-h-0 flex-1">
            <Sidebar />
            <Main />
          </div>
        </div>
        <JobsSheet />
        <Dialogs />
        <Toaster position="bottom-right" />
      </StoreProvider>
    </TooltipProvider>
  );
}
