export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export async function api<T = unknown>(url: string, body?: unknown): Promise<T> {
  const init: RequestInit = body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  const res = await fetch(`/api${url}`, init);
  const data = (await res.json().catch(() => ({}))) as { error?: string };
  if (!res.ok) throw new ApiError(data.error ?? `伺服器回 ${res.status}`, res.status);
  return data as T;
}

/** 後端還沒接好的功能：404／405／501 都當「還沒接好」 */
export const notWired = (e: unknown): boolean => e instanceof ApiError && (e.status === 404 || e.status === 405 || e.status === 501);

// ---- 後端另一條線的 AI 契約（見 MIGRATION.md） ----

export interface AiTask {
  code: string;
  role: string;
  brief: string;
  ok: boolean;
  /** 相對遊戲版資料夾 */
  report: string | null;
  log: string | null;
}
export interface AiRun {
  id: string;
  dir: string;
  incomplete: boolean;
  error: string | null;
  mode: string | null;
  started: string | null;
  finished: string | null;
  ok: boolean | null;
  tasks: AiTask[];
  build_ok: boolean | null;
  items: number | null;
  compare: string | null;
}
