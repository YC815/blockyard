import { Check, Copy, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { toast } from 'sonner';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { api } from './api';
import { AI_PRESETS, type AiSettings } from './lib';
import { useStore } from './store';

export function SettingsDialog() {
  const { dialog, openDialog } = useStore();
  return (
    <Dialog open={dialog === 'settings'} onOpenChange={(o) => !o && openDialog(null)}>
      <DialogContent className="max-h-[88vh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>設定</DialogTitle>
          <DialogDescription>選哪個 AI 幫你重建空間、修旗子，並檢查這台電腦缺什麼。</DialogDescription>
        </DialogHeader>
        {dialog === 'settings' && <Body />}
      </DialogContent>
    </Dialog>
  );
}

function Body() {
  const { settings, presets, setup, reloadSettings, openDialog } = useStore();
  const [preset, setPreset] = useState<AiSettings['preset']>(settings?.preset ?? 'none');
  const [command, setCommand] = useState(settings?.command ?? '');
  const [parallel, setParallel] = useState(String(settings?.parallel ?? 3));
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    void reloadSettings();
  }, [reloadSettings]);
  const custom = preset === 'custom';
  const shown = custom ? command : (presets[preset] ?? '');
  const save = async () => {
    setSaving(true);
    try {
      await api('/settings', { ai: { preset, command: custom ? command : undefined, parallel: Math.max(1, Number(parallel) || 1) } });
      await reloadSettings();
      toast.success('已存好');
      openDialog(null);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setSaving(false);
    }
  };
  return (
    <div className="space-y-5">
      <div className="space-y-3">
        <div className="space-y-1.5">
          <Label>AI</Label>
          <Select value={preset} onValueChange={(v) => setPreset(v as AiSettings['preset'])}>
            <SelectTrigger className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {AI_PRESETS.map((p) => (
                <SelectItem key={p.id} value={p.id}>{p.label}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        {preset !== 'none' && (
          <div className="space-y-1.5">
            <Label htmlFor="cmd">指令{custom ? '' : '（預設，唯讀）'}</Label>
            <Input id="cmd" className="font-mono text-xs" readOnly={!custom} value={shown} placeholder="例如：mytool run {prompt}" onChange={(e) => setCommand(e.target.value)} />
          </div>
        )}
        <div className="space-y-1.5">
          <Label htmlFor="par">同時幾個 agent</Label>
          <Input id="par" type="number" min={1} max={8} className="w-24" value={parallel} onChange={(e) => setParallel(e.target.value)} />
        </div>
        <DialogFooter>
          <Button disabled={saving} onClick={() => void save()}>儲存</Button>
        </DialogFooter>
      </div>
      <div>
        <h3 className="mb-2 text-sm font-semibold">環境檢查</h3>
        {!setup && <p className="text-sm text-muted-foreground">讀不到環境檢查（後端還沒接好）。</p>}
        <ul className="space-y-2">
          {setup?.map((i) => (
            <li key={i.id} className="rounded-lg border px-3 py-2">
              <div className="flex items-center gap-2 text-sm">
                {i.ok ? <Check className="size-4 text-ok" /> : <X className="size-4 text-destructive" />}
                <span className="flex-1 font-medium">{i.name}</span>
                <Badge variant={i.need === '必要' ? 'default' : 'secondary'}>{i.need}</Badge>
              </div>
              <div className="mt-0.5 truncate text-xs text-muted-foreground" title={i.detail}>{i.detail}</div>
              {!i.ok && i.fix && (
                <div className="mt-1.5 flex items-center gap-2">
                  <code className="flex-1 overflow-x-auto whitespace-nowrap rounded bg-muted px-2 py-1 text-xs">{i.fix}</code>
                  <Button variant="ghost" size="icon-xs" aria-label="複製指令" onClick={() => void navigator.clipboard.writeText(i.fix).then(() => toast.success('已複製'))}>
                    <Copy />
                  </Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
