import { Check, Loader2 } from 'lucide-react';
import type { ReactNode } from 'react';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { fmtApprox, fmtDuration, type Step } from './lib';
import { useNow } from './store';

export const Spinner = ({ className }: { className?: string }) => <Loader2 className={cn('size-4 animate-spin', className)} aria-label="進行中" />;

/** 開在新視窗的連結按鈕（Electron 會開 app 內新視窗） */
export function LinkButton({ href, children, variant = 'secondary', size, download }: { href: string; children: ReactNode; variant?: 'default' | 'secondary' | 'ghost' | 'outline'; size?: 'sm' | 'default' | 'lg'; download?: string }) {
  return (
    <Button asChild variant={variant} size={size}>
      <a href={href} target={download ? undefined : '_blank'} rel="noreferrer" download={download}>
        {children}
      </a>
    </Button>
  );
}

/** 每秒自己走的倒數／已經過 */
export function Until({ ms }: { ms: number }) {
  return <>{fmtApprox((ms - useNow()) / 1000)}</>;
}
export function Since({ ms }: { ms: number }) {
  return <>{fmtDuration((useNow() - ms) / 1000)}</>;
}

const STEP_STYLE: Record<Step['state'], string> = {
  done: 'border-ok/40 bg-ok/15 text-foreground',
  active: 'border-warn/50 bg-warn/20 text-foreground',
  todo: 'border-border bg-muted text-muted-foreground',
  skipped: 'border-dashed border-border bg-transparent text-muted-foreground',
};

/** 五格進度條：完成綠、進行中黃、未做灰 */
export function StepBar({ steps }: { steps: Step[] }) {
  return (
    <ol className="grid grid-cols-5 gap-2" aria-label="進度">
      {steps.map((s, i) => (
        <li key={s.key} data-state={s.state} className={cn('flex min-w-0 flex-col gap-0.5 rounded-lg border px-3 py-2', STEP_STYLE[s.state])}>
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            {s.state === 'done' ? <Check className="size-3.5 text-ok" /> : s.state === 'active' ? <Spinner className="size-3.5" /> : <span className="tabular-nums">{i + 1}</span>}
            <span className="truncate">{s.label}</span>
          </div>
          <div className="truncate text-sm font-medium">{s.detail}</div>
        </li>
      ))}
    </ol>
  );
}

export const Muted = ({ children, className }: { children: ReactNode; className?: string }) => <p className={cn('text-sm text-muted-foreground', className)}>{children}</p>;

export const Section = ({ title, hint, right, children }: { title: string; hint?: string; right?: ReactNode; children: ReactNode }) => (
  <section className="mt-8">
    <div className="mb-3 flex items-baseline gap-3">
      <h2 className="text-base font-semibold">{title}</h2>
      {hint && <span className="text-xs text-muted-foreground">{hint}</span>}
      <span className="flex-1" />
      {right}
    </div>
    {children}
  </section>
);

export const confirmBox = (msg: string) => window.confirm(msg);
