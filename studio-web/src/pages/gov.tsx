import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { api } from '../api';
import { Card, RunPicker, State, Table, useRuns } from '../ui';

export function FlowPage() {
  const q = useQuery({ queryKey: ['templates'], queryFn: () => api.templates() });
  return (
    <Card title="流程模板（四阶段 DAG · 17 节点 / 8 人工门）">
      <State q={q} />
      {(q.data ?? []).map((t: any) => (
        <div key={t.stage} className="mb-3">
          <p className="mb-1 text-xs font-semibold text-slate-200">{t.stage} · 门 {t.gateCount}</p>
          <div className="flex flex-wrap gap-1">
            {t.steps.map((s: any) => (
              <span key={s.stepKey} className={`rounded px-2 py-1 text-[11px] ${s.isGate ? 'border border-amber-700/60 bg-amber-900/20 text-amber-300' : 'border border-slate-700 bg-slate-800/60 text-slate-300'}`}>
                {s.stepKey}
              </span>
            ))}
          </div>
        </div>
      ))}
    </Card>
  );
}

export function BudgetPage() {
  const tok = useQuery({ queryKey: ['tokens-all'], queryFn: () => api.tokens() });
  const projects = useQuery({ queryKey: ['projects'], queryFn: () => api.projects() });
  return (
    <>
      <Card title="预算令牌（预占 → 实扣 → 硬刹车）">
        <State q={tok} />
        <Table head={['runNo', '项目', '上限', '预占', '实扣', '刹车', '版本']}
          rows={(tok.data ?? []).map((t: any) => [t.runNo, t.projectId, t.limitCredit, t.reservedCredit, t.actualCredit, t.brakeStatus, t.version])} />
      </Card>
      <Card title="项目预算">
        <State q={projects} />
        <Table head={['项目', '预算积分']} rows={(projects.data ?? []).map((p: any) => [p.name, p.budgetCredit])} />
      </Card>
    </>
  );
}

export function RulesPage() {
  const [scope, setScope] = useState('');
  const q = useQuery({ queryKey: ['judge-rules', scope], queryFn: () => api.judgeRules(scope || undefined) });
  return (
    <Card title="质量规矩（138 判据 · fail-closed）" extra={
      <select className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs" value={scope} onChange={(e) => setScope(e.target.value)}>
        <option value="">全部族</option>
        {['SHOT', 'ASSET', 'SCRIPT', 'EPISODE'].map((s) => <option key={s} value={s}>{s}</option>)}
      </select>
    }>
      <State q={q} />
      <p className="mb-2 text-xs text-slate-500">共 {(q.data ?? []).length} 条</p>
      <Table head={['判据', '族', '严重度', '事故来源', '改法']}
        rows={(q.data ?? []).map((r: any) => [r.ruleCode, r.scope, r.severity, r.incidentRef, String(r.fixHint ?? '').slice(0, 40)])} />
    </Card>
  );
}

export function KnowledgePage() {
  const q = useQuery({ queryKey: ['blocks'], queryFn: () => api.blocks() });
  const [code, setCode] = useState('');
  const detail = useQuery({ queryKey: ['block', code], queryFn: () => api.block(code), enabled: !!code });
  const preview = useMutation({ mutationFn: () => api.assemblePreview({ taskType: 'storyboard', budgetChars: 6000 }) });
  return (
    <>
      <Card title="行业知识（规则块 + 元数据）" extra={
        <button className="rounded bg-slate-700 px-3 py-1 text-xs text-white" disabled={preview.isPending} onClick={() => preview.mutate()}>装配预演</button>
      }>
        <State q={q} />
        <Table head={['块', '级', '域', '优先级', '字数', '来源', '许可']}
          rows={(q.data ?? []).map((b: any) => [b.blockCode, b.level, b.domain, b.priority, b.charLen, b.source ?? '-', b.license ?? '-'])} />
        <div className="mt-2 flex flex-wrap gap-2">
          {(q.data ?? []).map((b: any) => (
            <button key={b.blockCode} className={`rounded border px-2 py-1 text-xs ${code === b.blockCode ? 'border-slate-500 bg-slate-800 text-slate-100' : 'border-slate-700 text-slate-300'}`} onClick={() => setCode(b.blockCode)}>{b.blockCode}</button>
          ))}
        </div>
        {preview.data && <pre className="mt-2 max-h-40 overflow-auto rounded bg-slate-950 p-2 text-[11px] text-slate-400">{JSON.stringify(preview.data, null, 1).slice(0, 1500)}</pre>}
      </Card>
      {code && (
        <Card title={`块详情 · ${code}`}>
          <State q={detail} />
          <pre className="max-h-64 overflow-auto rounded bg-slate-950 p-2 text-[11px] text-slate-300">{JSON.stringify(detail.data, null, 1)}</pre>
        </Card>
      )}
    </>
  );
}

export function EvalPage() {
  const suites = useQuery({ queryKey: ['suites'], queryFn: () => api.suites() });
  const [suite, setSuite] = useState('manju-core');
  const [reportId, setReportId] = useState<number | null>(null);
  const run = useMutation({ mutationFn: () => api.evalRun(suite), onSuccess: (d: any) => setReportId(d.evalRunId ?? d.id) });
  const report = useQuery({ queryKey: ['eval-report', reportId], queryFn: () => api.evalReport(reportId!), enabled: reportId != null });
  return (
    <>
      <Card title="评测中心（20 套 108 条 · HOLDOUT 门）" extra={
        <span className="flex gap-2">
          <select className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs" value={suite} onChange={(e) => setSuite(e.target.value)}>
            {(suites.data ?? []).map((s: any) => <option key={s.suiteCode} value={s.suiteCode}>{s.suiteCode}</option>)}
          </select>
          <button className="rounded bg-slate-700 px-3 py-1 text-xs text-white" disabled={run.isPending} onClick={() => run.mutate()}>跑评测</button>
        </span>
      }>
        <State q={suites} />
        <Table head={['套', 'Agent', '版本', '条数', 'DEV', 'HOLDOUT']}
          rows={(suites.data ?? []).map((s: any) => [s.suiteCode, s.agentName, s.version, s.caseCount, s.devCount, s.holdoutCount])} />
        {run.data && <p className="mt-2 text-xs text-slate-300">verdict=<b className={run.data.verdict === 'PASS' ? 'text-emerald-400' : 'text-rose-400'}>{run.data.verdict}</b></p>}
      </Card>
      {reportId != null && (
        <Card title={`评测报告 #${reportId}`}>
          <State q={report} />
          <pre className="max-h-72 overflow-auto rounded bg-slate-950 p-2 text-[11px] text-slate-300">{JSON.stringify(report.data, null, 1).slice(0, 4000)}</pre>
        </Card>
      )}
    </>
  );
}

export function ReconPage() {
  const [runNo, setRunNo] = useState('');
  const rec = useQuery({ queryKey: ['reconcile', runNo], queryFn: () => api.reconcile(runNo), enabled: !!runNo, retry: false });
  return (
    <Card title="对账中心" extra={<RunPicker value={runNo} onChange={setRunNo} />}>
      <State q={rec} />
      {rec.data && (
        <>
          <p className="mb-2 text-xs text-slate-300">预估 {rec.data.estTotal} · 实扣 {rec.data.actualTotal} · 差 <b className={rec.data.diff === 0 ? 'text-emerald-400' : 'text-rose-400'}>{rec.data.diff}</b></p>
          <Table head={['镜', '通道', '预估', '实扣']}
            rows={(rec.data.diffDetail ?? []).map((d: any) => [d.shotNo, d.channel, d.est, d.actual])} />
        </>
      )}
    </Card>
  );
}

export function AuditPage() {
  const runs = useRuns();
  const [runNo, setRunNo] = useState('');
  const tl = useQuery({ queryKey: ['timeline', runNo], queryFn: () => api.timeline(runNo), enabled: !!runNo });
  return (
    <>
      <Card title="运行审计（全量运行）">
        <State q={runs} />
        <Table head={['runNo', '项目', '阶段', '状态', '已花', '创建']}
          rows={(runs.data ?? []).map((r: any) => [r.runNo, r.projectId, r.stage, r.status, r.spentCredit, r.createTime])} />
        <div className="mt-2"><RunPicker value={runNo} onChange={setRunNo} /></div>
      </Card>
      {runNo && (
        <Card title={`事件流 · ${runNo}`}>
          <State q={tl} />
          <Table head={['seq', '类型', '步骤', '时间']}
            rows={(tl.data?.events ?? []).map((e: any) => [e.seq, e.type, e.step ?? '-', e.time])} />
        </Card>
      )}
    </>
  );
}