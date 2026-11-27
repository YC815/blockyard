import { useEffect, useMemo, useState } from 'react';
import type { ImportInfo, PackMode, ZipCandidate } from '../../projects';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { toast } from 'sonner';
import { api } from './api';
import { Muted } from './bits';
import { drawUrl, fmtBytes, fmtTime, NAME_RULE, PROJECT_RULE, suggestMergeName, validName, validProject } from './lib';
import { RecordDialog } from './RecordDialog';
import { SettingsDialog } from './SettingsDialog';
import { useStore } from './store';

export const PACK: Record<PackMode, { label: string; hint: string }> = {
  models: { label: '只帶模型', hint: '量好的尺寸、場景。給別人看網頁漫遊用。不含原始錄影、中間檔、map.db、工作紀錄。' },
  results: { label: '傳回成品', hint: '只帶模型＋各段的 map.db（接場景要用）。在別台電腦做完，用這個傳回原本那台再匯入。' },
  all: { label: '連原始錄影一起', hint: '整個專案原封不動。備份、或之後要在別的地方重新量尺寸用。' },
  remote: { label: '給別台電腦算', hint: '程式＋各段原始錄影＋「給處理的人看.txt」。給比較快的 Mac 量尺寸，那邊做完打包「傳回成品」傳回來再匯入。' },
};

function Shell({ name, title, desc, children, wide }: { name: string; title: string; desc?: string; children: React.ReactNode; wide?: boolean }) {
  const { dialog, openDialog } = useStore();
  return (
    <Dialog open={dialog === name} onOpenChange={(o) => !o && openDialog(null)}>
      <DialogContent className={wide ? 'max-h-[85vh] overflow-y-auto sm:max-w-2xl' : 'max-h-[85vh] overflow-y-auto sm:max-w-lg'}>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {desc ? <DialogDescription>{desc}</DialogDescription> : <DialogDescription className="sr-only">{title}</DialogDescription>}
        </DialogHeader>
        {dialog === name && children}
      </DialogContent>
    </Dialog>
  );
}

export function Dialogs() {
  const { state } = useStore();
  return (
    <>
      <Shell name="project" title="新專案" desc="一個專案＝一個資料夾（data/projects/<專案名>/），整包複製就能帶走。">
        <ProjectForm />
      </Shell>
      <Shell name="pack" title={`打包專案「${state?.current ?? ''}」`} desc="做成一個 zip 放在 data/exports/。會排進佇列，輪到才開始。大小是打包前的估計，貼圖與深度圖本來就壓過，zip 不會小多少。">
        <PackForm />
      </Shell>
      <Shell name="import" title="匯入專案包" desc="「只帶模型」或「連原始錄影」打包出來的 zip（例如別台電腦做完傳回來的）。貼上 zip 的完整路徑（在 Finder 選檔案按 ⌥⌘C 可以拷貝路徑），或點下面的檔案。" wide>
        <ImportForm />
      </Shell>
      <Shell name="merge" title="接新場景" desc="照點的順序接，第一個是座標原點。相鄰的空間要有重疊的地方才接得起來。只列出已經量好尺寸的空間。">
        <MergeForm />
      </Shell>
      <Shell name="draw" title="手畫空間" desc="沒有掃描的空間，自己畫牆、門、桌椅。取個名字，會開畫佈局頁。">
        <DrawForm />
      </Shell>
      <RecordDialog />
      <SettingsDialog />
    </>
  );
}

function ProjectForm() {
  const { state, act, openDialog } = useStore();
  const [name, setName] = useState('');
  const [note, setNote] = useState('');
  const warn = !name ? '' : !validProject(name) ? `專案名${PROJECT_RULE}` : state?.projects.some((p) => p.name === name) ? `已經有專案「${name}」` : '';
  const submit = () => {
    const n = name.trim();
    if (!n) return void toast.error('要先取專案名');
    if (warn) return void toast.error(warn);
    void act(async () => {
      await api('/projects', { name: n, note });
      openDialog(null);
    }, `已建立專案「${n}」，並切換過去`);
  };
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <div className="space-y-1.5">
        <Label htmlFor="pname">專案名</Label>
        <Input id="pname" autoFocus maxLength={64} placeholder="例如：學校" value={name} onChange={(e) => setName(e.target.value.trim())} />
        {warn && <p className="text-xs text-destructive">{warn}</p>}
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="pnote">備註</Label>
        <Input id="pnote" maxLength={200} placeholder="（可以不填）" value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      <DialogFooter>
        <Button type="submit">建立</Button>
      </DialogFooter>
    </form>
  );
}

function PackForm() {
  const { state, act, openDialog, arg } = useStore();
  const project = state?.current ?? '';
  const [mode, setMode] = useState<PackMode>(arg in PACK ? (arg as PackMode) : 'models');
  const [sizes, setSizes] = useState<Record<PackMode, number> | null>(null);
  useEffect(() => {
    if (!project) return;
    api<Record<PackMode, number>>(`/projects/${encodeURIComponent(project)}/size`).then(setSizes).catch((e: Error) => toast.error(e.message));
  }, [project]);
  return (
    <div className="space-y-4">
      <RadioGroup value={mode} onValueChange={(v) => setMode(v as PackMode)} className="gap-2">
        {(Object.keys(PACK) as PackMode[]).map((m) => (
          <Label key={m} htmlFor={`pack-${m}`} className="flex cursor-pointer items-start gap-3 rounded-lg border p-3 font-normal has-[[data-state=checked]]:border-primary">
            <RadioGroupItem id={`pack-${m}`} value={m} className="mt-0.5" />
            <span className="flex-1">
              <strong className="font-medium">{PACK[m].label}</strong>
              <span className="block text-xs text-muted-foreground">{PACK[m].hint}</span>
            </span>
            <span className="font-mono text-xs">{sizes ? `約 ${fmtBytes(sizes[m])}` : '計算中…'}</span>
          </Label>
        ))}
      </RadioGroup>
      <DialogFooter>
        <Button
          onClick={() =>
            void act(async () => {
              await api('/jobs', { kind: 'pack', project, mode });
              openDialog(null);
            }, `已排入：打包「${project}」（${PACK[mode].label}），進度在「工作」`)
          }
        >
          開始打包
        </Button>
      </DialogFooter>
    </div>
  );
}

function ImportForm() {
  const { act, openDialog } = useStore();
  const [path, setPath] = useState('');
  const [cands, setCands] = useState<ZipCandidate[]>([]);
  const [info, setInfo] = useState<ImportInfo | null>(null);
  const [over, setOver] = useState<Record<string, boolean>>({});
  useEffect(() => {
    api<ZipCandidate[]>('/imports').then(setCands).catch(() => undefined);
  }, []);
  const inspect = (zip: string) => {
    setPath(zip);
    setInfo(null);
    void act(async () => {
      setInfo(await api<ImportInfo>('/imports/inspect', { zip }));
      setOver({});
    });
  };
  const list = (title: string, items: string[]) =>
    items.length > 0 && (
      <div>
        <div className="mb-1 text-xs font-medium text-muted-foreground">{title}（{items.length}）</div>
        <ul className="max-h-28 overflow-y-auto rounded-lg bg-muted px-3 py-2 font-mono text-xs">
          {items.map((i) => (
            <li key={i}>{i}</li>
          ))}
        </ul>
      </div>
    );
  const bulk = (v: boolean) => setOver(Object.fromEntries((info?.conflicts ?? []).map((c) => [c, v])));
  return (
    <div className="space-y-4">
      <div className="flex gap-2">
        <Input value={path} placeholder="/Users/…/Downloads/學校-20261019-1200.zip" onChange={(e) => setPath(e.target.value.trim())} onKeyDown={(e) => e.key === 'Enter' && path && inspect(path)} />
        <Button variant="secondary" disabled={!path} onClick={() => inspect(path)}>
          檢查
        </Button>
      </div>
      {cands.length > 0 ? (
        <div className="max-h-40 space-y-1 overflow-y-auto">
          {cands.map((c) => (
            <Button key={c.path} variant={path === c.path ? 'secondary' : 'ghost'} size="sm" className="w-full justify-start" title={c.path} onClick={() => inspect(c.path)}>
              <span className="flex-1 truncate text-left">{c.name}</span>
              <span className="text-xs text-muted-foreground">{c.where}・{fmtBytes(c.bytes)}・{fmtTime(c.modified)}</span>
            </Button>
          ))}
        </div>
      ) : (
        <Muted className="text-xs">data/exports/ 與「下載」裡沒有 .zip。</Muted>
      )}
      {info && (
        <div className="space-y-3 rounded-lg border p-3">
          <div className="text-sm font-medium">
            專案「{info.project}」・{info.kind === 'all' ? '連原始錄影' : '不含原始錄影'}・{info.segments.length} 段、{info.scenes.length} 個場景・{fmtBytes(info.bytes)}
          </div>
          <Muted>{info.fresh ? '本地還沒有這個專案：會整個建立（不帶別台電腦的工作紀錄）。' : '本地已經有這個專案：逐段合併。本地沒有的搬進去；兩邊都有的，下面選要保留哪一份。'}</Muted>
          {list('會搬進去', info.adds)}
          {list('原始錄影本地已經有，沿用本地', info.skips)}
          {info.conflicts.length > 0 && (
            <div>
              <div className="mb-1 flex items-center gap-2">
                <span className="flex-1 text-xs font-medium text-muted-foreground">兩邊都有（{info.conflicts.length}）</span>
                <Button variant="ghost" size="xs" onClick={() => bulk(false)}>全部保留本地</Button>
                <Button variant="ghost" size="xs" onClick={() => bulk(true)}>全部用匯入的覆蓋</Button>
              </div>
              <ul className="space-y-1">
                {info.conflicts.map((c) => (
                  <li key={c} className="flex items-center gap-3 text-xs">
                    <span className="flex-1 break-all font-mono">{c}</span>
                    <RadioGroup className="flex gap-3" value={over[c] ? 'over' : 'keep'} onValueChange={(v) => setOver({ ...over, [c]: v === 'over' })}>
                      <Label className="gap-1.5 text-xs font-normal"><RadioGroupItem value="keep" />保留本地</Label>
                      <Label className="gap-1.5 text-xs font-normal"><RadioGroupItem value="over" />用匯入的覆蓋</Label>
                    </RadioGroup>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {!info.fresh && !info.adds.length && !info.conflicts.some((c) => over[c]) && <p className="text-xs text-destructive">照目前的選擇，這次匯入不會改到任何東西。</p>}
          <DialogFooter className="items-center sm:justify-between">
            <span className="text-xs text-muted-foreground">會排進佇列；先解壓到暫存資料夾再搬，失敗不會留下半成品。</span>
            <Button
              onClick={() =>
                void act(async () => {
                  await api('/jobs', { kind: 'import', zip: info.zip, overwrite: info.conflicts.filter((c) => over[c]) });
                  openDialog(null);
                }, `已排入：匯入「${info.project}」`)
              }
            >
              開始匯入
            </Button>
          </DialogFooter>
        </div>
      )}
    </div>
  );
}

function MergeForm() {
  const { state, grouped, act, openDialog, select } = useStore();
  const p = state?.project;
  const [sel, setSel] = useState<string[]>([]);
  const [custom, setCustom] = useState('');
  const ready = useMemo(() => (grouped?.spaces ?? []).map((sp) => ({ sp, take: sp.takes.find((t) => t.mergeable) })).filter((x) => x.take), [grouped]);
  const folderOf = new Map(ready.map((x) => [x.sp.name, x.take!.folder]));
  const name = custom || suggestMergeName(sel);
  const problem = sel.length < 2 ? '' : !validName(name) ? `場景名${NAME_RULE}` : p?.scenes.some((x) => x.name === name && x.model.exists) ? `已經有場景「${name}」：換個名字，或在那個場景按「刪掉重接」` : '';
  const submit = () => {
    if (!p) return;
    if (sel.length < 2) return void toast.error('至少要選兩個空間');
    if (problem) return void toast.error(problem);
    void act(async () => {
      await api('/jobs', { kind: 'merge', project: p.name, name, segments: sel.map((x) => folderOf.get(x)!) });
      openDialog(null);
      select({ kind: 'scene', name });
    }, `已排入：接場景「${name}」`);
  };
  return (
    <div className="space-y-4">
      {ready.length ? (
        <div className="space-y-1">
          {ready.map(({ sp, take }) => {
            const i = sel.indexOf(sp.name);
            return (
              <Button key={sp.name} variant={i >= 0 ? 'secondary' : 'outline'} className="w-full justify-start" onClick={() => setSel(i >= 0 ? sel.filter((x) => x !== sp.name) : [...sel, sp.name])}>
                <span className="grid size-5 place-items-center rounded-full border text-xs tabular-nums">{i >= 0 ? i + 1 : ''}</span>
                <span className="flex-1 text-left">
                  {sp.name}
                  {sp.takes.length > 1 && <span className="ml-1 text-xs text-muted-foreground">（{take!.name}）</span>}
                </span>
                {i === 0 && <Badge>原點</Badge>}
              </Button>
            );
          })}
        </div>
      ) : (
        <Muted>還沒有空間量好尺寸。</Muted>
      )}
      <div className="space-y-1.5">
        <Label htmlFor="mname">場景名</Label>
        <Input id="mname" maxLength={64} disabled={sel.length < 2} placeholder="至少選兩個空間" value={sel.length >= 2 ? name : ''} onChange={(e) => setCustom(e.target.value.trim())} onKeyDown={(e) => e.key === 'Enter' && submit()} />
        {problem && <p className="text-xs text-destructive">{problem}</p>}
      </div>
      <DialogFooter>
        <Button disabled={sel.length < 2} onClick={submit}>開始接</Button>
      </DialogFooter>
    </div>
  );
}

function DrawForm() {
  const { state, grouped, openDialog } = useStore();
  const [name, setName] = useState('');
  const taken = grouped?.spaces.some((s) => s.name === name || s.game?.name === name);
  const warn = !name ? '' : !validName(name) ? `名字${NAME_RULE}` : taken ? `已經有空間「${name}」，會開它現有的佈局` : '';
  const go = () => {
    if (!state?.current || !validName(name)) return;
    window.open(drawUrl(state.current, name), '_blank');
    openDialog(null);
  };
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        go();
      }}
    >
      <div className="space-y-1.5">
        <Label htmlFor="dname">空間名</Label>
        <Input id="dname" autoFocus maxLength={64} placeholder="例如：辦公室" value={name} onChange={(e) => setName(e.target.value.trim())} />
        {warn && <p className="text-xs text-muted-foreground">{warn}</p>}
      </div>
      <DialogFooter>
        <Button type="submit" disabled={!validName(name)}>開始畫</Button>
      </DialogFooter>
    </form>
  );
}
