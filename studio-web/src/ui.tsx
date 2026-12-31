import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { api } from './api';

/** 面板：标题可点击折叠（默认展开）；extra 控件不触发折叠。长内容配合 Table 分页，不再整页扑满。 */
export function Card({ title, children, extra, defaultOpen = true }: { title: string; children: ReactNode; extra?: ReactNode; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section className="rounded-md border border-slate-800 bg-slate-900 p-4">
      <header className={`flex items-center justify-between ${open ? 'mb-3' : ''}`}>
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
          className="flex items-center gap-1.5 text-sm font-semibold tracking-wide text-slate-100">
          <span className="mut text-[10px]">{open ? '▾' : '▸'}</span>{title}
        </button>
        {extra && <span onClick={(e) => e.stopPropagation()}>{extra}</span>}
      </header>
      {open && children}
    </section>
  );
}

export function State({ q }: { q: { isLoading: boolean; error: unknown } }) {
  if (q.isLoading) return <p className="text-sm text-slate-500">加载中…</p>;
  if (q.error) return <p className="text-sm text-rose-400">加载失败：{String((q.error as Error).message)}</p>;
  return null;
}

/** 表格：超过 pageSize 自动分页（默认 20 行/页），页脚翻页 + 总条数。 */
export function Table({ head, rows, pageSize = 20 }: { head: string[]; rows: (string | number)[][]; pageSize?: number }) {
  const [page, setPage] = useState(0);
  const pages = Math.max(1, Math.ceil(rows.length / pageSize));
  const cur = Math.min(page, pages - 1);
  const slice = rows.slice(cur * pageSize, (cur + 1) * pageSize);
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-xs">
        <thead>
          <tr className="border-b border-slate-800 text-slate-500">
            {head.map((h) => <th key={h} className="py-1.5 pr-4 font-medium">{h}</th>)}
          </tr>
        </thead>
        <tbody>
          {slice.map((r, i) => (
            <tr key={i} className="border-b border-slate-800/60">
              {r.map((c, j) => <td key={j} className="py-1.5 pr-4 text-slate-300">{c}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <p className="py-2 text-xs text-slate-500">暂无数据</p>}
      {rows.length > pageSize && (
        <div className="mt-2 flex items-center gap-2 text-xs text-slate-500">
          <button className="rounded border border-slate-700 px-2 py-0.5 text-slate-300 disabled:opacity-40" disabled={cur === 0} onClick={() => setPage(cur - 1)}>上一页</button>
          <span>第 {cur + 1} / {pages} 页 · 共 {rows.length} 条</span>
          <button className="rounded border border-slate-700 px-2 py-0.5 text-slate-300 disabled:opacity-40" disabled={cur >= pages - 1} onClick={() => setPage(cur + 1)}>下一页</button>
        </div>
      )}
    </div>
  );
}

export function useRuns() {
  return useQuery({ queryKey: ['runs'], queryFn: () => api.runs() });
}

export function RunPicker({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const q = useRuns();
  return (
    <select
      className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-200"
      value={value}
      onChange={(e) => onChange(e.target.value)}
    >
      <option value="">选择运行…</option>
      {(q.data ?? []).map((r: any) => (
        <option key={r.runNo} value={r.runNo}>{r.runNo} · {r.stage} · {r.status}</option>
      ))}
    </select>
  );
}

export function GateButtons({ runNo, steps }: { runNo: string; steps: any[] }) {
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: (v: { step: string; decision: string }) => api.gate(runNo, v.step, v.decision, '工作台操作'),
    onSuccess: () => qc.invalidateQueries(),
  });
  const waiting = (steps ?? []).filter((s) => s.state === 'WAITING_GATE');
  if (waiting.length === 0) return <p className="text-xs text-slate-500">当前无人工门待确认</p>;
  return (
    <div className="flex flex-wrap gap-2">
      {waiting.map((s) => (
        <span key={s.stepKey} className="flex items-center gap-1 rounded border border-amber-700/60 bg-amber-900/20 px-2 py-1 text-xs">
          <b className="text-amber-300">{s.stepKey}</b>
          <button className="rounded px-2 py-0.5 font-medium" style={{ background: 'var(--ok)', color: 'var(--pri-text)' }} disabled={m.isPending}
            onClick={() => m.mutate({ step: s.stepKey, decision: 'APPROVE' })}>放行</button>
          <button className="rounded px-2 py-0.5 font-medium" style={{ background: 'var(--rej)', color: 'var(--pri-text)' }} disabled={m.isPending}
            onClick={() => m.mutate({ step: s.stepKey, decision: 'REVISE' })}>退回</button>
        </span>
      ))}
    </div>
  );
}

export function useLatestRun(stage: string) {
  const q = useRuns();
  const run = (q.data ?? []).find((r: any) => r.stage === stage);
  const view = useQuery({
    queryKey: ['run', run?.runNo],
    queryFn: () => api.run(run!.runNo),
    enabled: !!run,
  });
  return { list: q, run, view };
}

/** MEDIA 页挑最新一个真提交过媒体的 run（崩溃演练 run 无账本，跳过）。 */
export function useMediaRun(projectId?: string) {
  const q = useRuns();
  const sel = useQuery({
    queryKey: ['media-run-pick', projectId, q.data?.[0]?.runNo, (q.data ?? []).length],
    enabled: !!q.data,
    queryFn: async () => {
      let fallback: any = null;
      for (const r of (q.data ?? []).filter((x: any) => x.stage === 'MEDIA' && (!projectId || String(x.projectId) === projectId))) {
        const t = await api.gwQuery(r.runNo);
        if (t.tasks.length === 0) continue;
        if (projectId) return { run: r, tasks: t };
        if (!fallback) fallback = { run: r, tasks: t };
        if (t.tasks.some((x: any) => x.channel === 'EDIT' && x.status === 'SUCCEEDED')) return { run: r, tasks: t };
      }
      return fallback;
    },
  });
  const run = sel.data?.run;
  const view = useQuery({ queryKey: ['run', run?.runNo], queryFn: () => api.run(run!.runNo), enabled: !!run });
  return { run, view, tasks: sel.data?.tasks, pick: sel };
}