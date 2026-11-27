import { ArrowRight, Clapperboard, Combine, Download, Footprints, PencilRuler } from 'lucide-react';
import type { ProjectView } from '../../api-middleware';
import { Button } from '@/components/ui/button';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';
import { api } from './api';
import { confirmBox, LinkButton, Muted, Section } from './bits';
import { JobLine } from './SpaceView';
import { type Area, drawUrl, fmtDuration, fmtTime, gameFileUrl, gameSummary, isActive, jobsOfArea, mergeReadiness, sceneUrl, thumbUrl, tourUrl } from './lib';
import { useStore } from './store';

export function SceneView({ project, area }: { project: ProjectView; area: Area }) {
  const { state, act, select, grouped } = useStore();
  const mine = jobsOfArea(area, state?.jobs.filter((j) => j.project === project.name && isActive(j)) ?? []).reverse();
  const m = area.scene.model;
  const game = area.game;
  const gameReady = Boolean(game?.model.exists);
  const walkId = gameReady ? game!.model.id : m.exists ? m.id : null;
  const merging = mine.some((j) => j.kind === 'merge');
  const gm = mergeReadiness(area, grouped?.spaces ?? []);
  const gameBuilding = mine.some((j) => j.kind === 'gamebuild');
  const touring = mine.some((j) => j.kind === 'tour');
  const enqueue = (body: Record<string, unknown>, ok: string) => act(() => api('/jobs', { project: project.name, ...body }), ok);

  return (
    <div>
      <div className="mb-1 flex items-baseline gap-3">
        <h1 className="text-xl font-semibold">{area.scene.name}</h1>
        <span className="text-xs text-muted-foreground">
          {[`${area.spaces.length} 個空間接起來`, gameReady ? gameSummary(game!) : '', m.exists ? `${fmtTime(m.finished ?? area.scene.created)} 接好${m.seconds ? `・花 ${fmtDuration(m.seconds)}` : ''}` : '接合沒做完'].filter(Boolean).join('・')}
        </span>
      </div>
      {m.warnings.length > 0 && (
        <ul className="mt-2 space-y-1 rounded-lg border border-warn/40 bg-warn/10 px-3 py-2 text-sm">
          {m.warnings.map((w) => (
            <li key={w}>警告：{w}</li>
          ))}
        </ul>
      )}
      {mine.length > 0 && (
        <div className="mt-3 space-y-2">
          {mine.map((j) => (
            <JobLine key={j.id} j={j} />
          ))}
        </div>
      )}

      {thumbUrl(project.name, game) && <img src={thumbUrl(project.name, game)!} alt={`${area.scene.name} 縮圖`} className="mt-4 aspect-video w-full rounded-lg border object-cover" />}
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Button size="lg" disabled={!walkId} onClick={() => walkId && window.open(sceneUrl(walkId), '_blank')}>
          <Footprints /> 進去走一圈
        </Button>
        {gm.needed && (
          <Button variant="secondary" disabled={!gm.ready || gameBuilding} onClick={() => void act(() => api('/game-merge', { project: project.name, scene: area.scene.name }), `已排入：合成遊戲版「${area.scene.name}」`)}>
            <Combine /> {gameBuilding ? '合成中…' : '合成遊戲版'}
          </Button>
        )}
        {game && gameReady && (
          <>
            {game.tour && <LinkButton href={tourUrl(project.name, game.name, game.tour)}><Clapperboard /> 看導覽影片</LinkButton>}
            <Button variant="secondary" disabled={touring} onClick={() => void enqueue({ kind: 'tour', name: game.name }, `已排入：導覽影片「${game.name}」`)}>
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
        {game?.hasDrawing && <LinkButton href={drawUrl(project.name, game.name)} variant="ghost"><PencilRuler /> 畫佈局</LinkButton>}
        {m.dir && (
          <Button
            variant="ghost"
            disabled={merging}
            onClick={() => {
              if (!confirmBox(`刪掉場景「${area.scene.name}」接起來的結果（場景/${area.scene.name}/模型/）再照同樣的空間和順序重接？刪了就回不來。各空間自己的量尺寸不會動。`)) return;
              void act(() => api('/rebuild', { project: project.name, scene: area.scene.name }), `已刪掉舊的，重新排入接場景「${area.scene.name}」`);
            }}
          >
            刪掉重接
          </Button>
        )}
      </div>

      <Section title="接起來的空間" hint="照順序，第一個是原點">
        <div className="flex flex-wrap items-center gap-2">
          {area.spaces.map((n, i) => (
            <span key={n} className="flex items-center gap-2">
              {i > 0 && <ArrowRight className="size-4 text-muted-foreground" />}
              <Button variant="outline" size="sm" onClick={() => select({ kind: 'space', name: n })}>
                {n}
                {i === 0 && <span className="text-xs text-muted-foreground">原點</span>}
              </Button>
            </span>
          ))}
        </div>
        {gm.needed && !gm.ready && (
          <Muted className="mt-3">
            還缺：
            {gm.missing.map((n, i) => (
              <span key={n}>
                {i > 0 && '、'}
                <button type="button" className="underline underline-offset-2 hover:text-foreground" onClick={() => select({ kind: 'space', name: n })}>{n}</button>
              </span>
            ))}
            {' '}的 AI 重建
          </Muted>
        )}
        {gm.needed && gm.ready && <Muted className="mt-3">把各空間的遊戲版照接合位置拼起來，家具位置沿用各空間的。</Muted>}
        {!gm.needed && !gameReady && <Muted className="mt-3">這個場景還沒有重建好的空間，走一圈看到的是接合結果。</Muted>}
      </Section>

      <Section title="資料夾">
        <div className="space-y-0.5 font-mono text-xs text-muted-foreground">
          <div>{project.name}/場景/{area.scene.name}</div>
          {game && <div>{project.name}/遊戲版/{game.name}</div>}
        </div>
      </Section>
    </div>
  );
}
