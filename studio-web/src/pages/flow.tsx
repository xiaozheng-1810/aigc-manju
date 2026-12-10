import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api';
import { Card, GateButtons, State, Table, useLatestRun, useRuns } from '../ui';

export function ProjectsPage() {
  const qc = useQueryClient();
  const projects = useQuery({ queryKey: ['projects'], queryFn: () => api.projects() });
  const runs = useRuns();
  const [name, setName] = useState('');
  const [topic, setTopic] = useState('');
  const m = useMutation({
    mutationFn: () => api.createProject({ name: name || '未命名项目', topic, genre: '修仙', targetSec: 60, budgetCredit: 600 }),
    onSuccess: () => { qc.invalidateQueries(); setName(''); setTopic(''); },
  });
  return (
    <>
      <Card title="项目与选题" extra={
        <span className="flex gap-2">
          <input className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs" placeholder="项目名" value={name} onChange={(e) => setName(e.target.value)} />
          <input className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs" placeholder="选题" value={topic} onChange={(e) => setTopic(e.target.value)} />
          <button className="rounded bg-slate-700 px-3 py-1 text-xs text-white" disabled={m.isPending} onClick={() => m.mutate()}>新建</button>
        </span>
      }>
        <State q={projects} />
        <Table head={['ID', '名称', '选题', '类型', '目标秒', '预算']}
          rows={(projects.data ?? []).map((p: any) => [p.id, p.name, p.topic, p.genre, p.targetSec, p.budgetCredit])} />
      </Card>
      <Card title="运行列表">
        <State q={runs} />
        <Table head={['runNo', '项目', '阶段', '状态', '预算', '已花']}
          rows={(runs.data ?? []).map((r: any) => [r.runNo, r.projectId, r.stage, r.status, r.budgetCredit, r.spentCredit])} />
      </Card>
    </>
  );
}

function StagePage({ stage, title }: { stage: string; title: string }) {
  const { run, view } = useLatestRun(stage);
  const projects = useQuery({ queryKey: ['projects'], queryFn: () => api.projects() });
  const qc = useQueryClient();
  const [pid, setPid] = useState('');
  const m = useMutation({
    mutationFn: () => api.createRun({ projectId: Number(pid), stage }),
    onSuccess: () => qc.invalidateQueries(),
  });
  return (
    <Card title={title} extra={
      <span className="flex gap-2">
        <select className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs" value={pid} onChange={(e) => setPid(e.target.value)}>
          <option value="">项目…</option>
          {(projects.data ?? []).map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        <button className="rounded bg-slate-700 px-3 py-1 text-xs text-white" disabled={!pid || m.isPending} onClick={() => m.mutate()}>发起运行</button>
      </span>
    }>
      {!run && <p className="text-xs text-slate-500">该阶段暂无运行，先发起一次。</p>}
      {run && <p className="mb-2 text-xs text-slate-400">{run.runNo} · <b className="text-slate-200">{view.data?.status ?? run.status}</b></p>}
      <State q={view} />
      <Table head={['步骤', '状态', '修订号', '人工门']}
        rows={(view.data?.steps ?? []).map((s: any) => [s.stepKey, s.state, s.revisionNo, s.isGate ? '是' : '否'])} />
      {run && <div className="mt-3"><GateButtons runNo={run.runNo} steps={view.data?.steps ?? []} /></div>}
    </Card>
  );
}

export function MarketPage() { return <StagePage stage="MARKET" title="市场分析" />; }
export function StoryPage() { return <StagePage stage="STORY" title="故事开发" />; }

export function BoardPage() {
  const { run, view } = useLatestRun('BOARD');
  const sbs = useQuery({
    queryKey: ['storyboards', run?.runNo],
    queryFn: () => api.storyboards(run!.runNo),
    enabled: !!run,
  });
  const sb = (sbs.data ?? [])[0];
  const vio = useQuery({ queryKey: ['violations', sb?.id], queryFn: () => api.violations(sb.id), enabled: !!sb });
  const props = useQuery({ queryKey: ['props', sb?.id], queryFn: () => api.props(sb.id), enabled: !!sb });
  return (
    <>
      <Card title="分镜工作台">
        {!run && <p className="text-xs text-slate-500">暂无 BOARD 运行。</p>}
        {run && <p className="mb-2 text-xs text-slate-400">{run.runNo} · {view.data?.status}</p>}
        <Table head={['分镜ID', '集', '目标秒', '镜数', '修订', '状态']}
          rows={(sbs.data ?? []).map((s: any) => [s.id, s.episodeNo, s.targetSec, s.shotCount, s.revisionNo, s.status])} />
        {run && <div className="mt-3"><GateButtons runNo={run.runNo} steps={view.data?.steps ?? []} /></div>}
      </Card>
      <Card title="判据违规（fail-closed）">
        <State q={vio} />
        <Table head={['镜号', '判据', '族', '严重度', '详情']}
          rows={(vio.data?.items ?? []).map((v: any) => [v.shotNo ?? '-', v.rule, v.scope, v.severity, String(v.detail ?? '').slice(0, 60)])} />
      </Card>
      <Card title="道具三态账本">
        <State q={props} />
        <Table head={['镜号', '道具', '初始', '持有者', '结束']}
          rows={(props.data?.ledger ?? []).map((p: any) => [p.shotNo, p.prop, p.initPos, p.holder ?? '-', p.endState])} />
        {(props.data?.breaks ?? []).length > 0 && (
          <p className="mt-2 text-xs text-rose-400">断点 {props.data.breaks.length} 处：{JSON.stringify(props.data.breaks).slice(0, 120)}</p>
        )}
      </Card>
      <p className="text-xs text-slate-500">资产登记见 <Link className="text-slate-300 underline" to="/assets">角色与场景资产</Link></p>
    </>
  );
}