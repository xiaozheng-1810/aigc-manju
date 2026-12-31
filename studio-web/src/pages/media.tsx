import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api';
import { Card, GateButtons, RunPicker, State, Table, useMediaRun } from '../ui';

/** 付费真链路产物清单（12-10 真冒烟 + AUDIO 真通道收尾）；账本与产物均经网关只读端点 live 读取。 */
const REAL_RUNS = [
  { runNo: 'R8REAL-152628', label: '真冒烟 · 图3+片10+音2 积分', channels: ['IMAGE', 'VIDEO', 'AUDIO'] },
  { runNo: 'R8AUD-154257', label: 'AUDIO 真通道 · 1 积分', channels: ['AUDIO'] },
  { runNo: 'R8AUD-154521', label: 'AUDIO 真通道 · 1 积分', channels: ['AUDIO'] },
];

function RealRunCard({ runNo, label, channel }: { runNo: string; label: string; channel?: string }) {
  const q = useQuery({ queryKey: ['gw-real', runNo], queryFn: () => api.gwQuery(runNo), retry: false });
  const tasks = (q.data?.tasks ?? []).filter((t: any) => t.status === 'SUCCEEDED' && (!channel || t.channel === channel));
  return (
    <Card title={`真实样片 · ${runNo}`} defaultOpen={false} extra={<span className="chip plain">{label}</span>}>
      <State q={q} />
      {!q.isLoading && tasks.length === 0 && <p className="text-xs text-slate-500">该 run 无对应通道产物。</p>}
      <div className="space-y-3">
        {tasks.map((t: any) => (
          <div key={t.key} className="space-y-1">
            <p className="text-xs text-slate-400">镜{t.shotNo} · {t.channel} · 预估 {t.estCredit} / 账本实扣 {t.actualCredit}</p>
            {t.channel === 'IMAGE' && <img className="max-h-80 rounded border border-slate-800" src={api.gwFileUrl(runNo, t.file)} alt={`镜${t.shotNo} 真图`} />}
            {t.channel === 'VIDEO' && <video className="w-full max-w-3xl rounded border border-slate-800" controls src={api.gwFileUrl(runNo, t.file)} />}
            {t.channel === 'AUDIO' && <audio className="w-full max-w-xl" controls src={api.gwFileUrl(runNo, t.file)} />}
          </div>
        ))}
      </div>
      <p className="mt-2 text-xs text-slate-500">
        产物经网关 /media/file 只读预览（路径锁死本 run media 目录）。R8REAL 为修复前账本快照：视频估 8、即梦真扣 10（5s 下限）；R8AUD 起 est=actual=真扣。
      </p>
    </Card>
  );
}

/** 真实样片区：channel 缺省展示三通道全部，传 VIDEO 只展示真片。默认折叠，展开才挂载播放器。 */
export function RealSamples({ channel }: { channel?: string }) {
  return (
    <>
      {REAL_RUNS.filter((r) => !channel || r.channels.includes(channel)).map((r) => (
        <RealRunCard key={r.runNo} runNo={r.runNo} label={r.label} channel={channel} />
      ))}
    </>
  );
}

function useProjectPicker() {
  const projects = useQuery({ queryKey: ['projects'], queryFn: () => api.projects() });
  const [pid, setPid] = useState('');
  const first = (projects.data ?? [])[0];
  const eff = pid || (first ? String(first.id) : '');
  return { projects, pid: eff, setPid };
}

export function AssetsPage() {
  const { projects, pid, setPid } = useProjectPicker();
  const anchors = useQuery({ queryKey: ['anchors', pid], queryFn: () => api.anchors(Number(pid)), enabled: !!pid });
  return (
    <Card title="角色与场景资产" extra={
      <select className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs" value={pid} onChange={(e) => setPid(e.target.value)}>
        {(projects.data ?? []).map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>
    }>
      <State q={anchors} />
      <Table head={['锚点', '类型', '身份锁', '锁开关', '参考图', '']}
        rows={(anchors.data ?? []).map((a: any) => [a.anchorCode, a.anchorType, a.identityLock ?? '-', a.lockEnabled ? '开' : '关', a.refCount, ''])} />
      <div className="mt-2 flex flex-wrap gap-2">
        {(anchors.data ?? []).map((a: any) => (
          <Link key={a.id} to={`/assets/${a.id}`} className="rounded border border-slate-700 px-2 py-1 text-xs text-slate-300 hover:bg-slate-800">{a.anchorCode}</Link>
        ))}
      </div>
    </Card>
  );
}

export function AssetDetailPage() {
  const { anchorId } = useParams();
  const anchors = useQuery({ queryKey: ['anchors-all'], queryFn: () => api.anchors() });
  const a = (anchors.data ?? []).find((x: any) => String(x.id) === anchorId);
  return (
    <Card title={`资产详情 · ${a?.anchorCode ?? anchorId}`}>
      <State q={anchors} />
      {!a && !anchors.isLoading && <p className="text-xs text-slate-500">锚点不存在</p>}
      {a && (
        <dl className="grid grid-cols-2 gap-2 text-xs">
          <dt className="text-slate-500">类型</dt><dd>{a.anchorType}</dd>
          <dt className="text-slate-500">身份锁</dt><dd>{a.identityLock ?? '-'}</dd>
          <dt className="text-slate-500">锁开关</dt><dd>{a.lockEnabled ? '开' : '关'}</dd>
          <dt className="text-slate-500">三视图参考图数</dt><dd>{a.refCount}</dd>
          <dt className="text-slate-500">规格全文</dt><dd className="col-span-2 whitespace-pre-wrap text-slate-300">{a.specText}</dd>
        </dl>
      )}
      <p className="mt-3 text-xs text-slate-500"><Link className="underline" to="/assets">返回列表</Link></p>
    </Card>
  );
}

/** P8/P9/P10：样片质量门与身份度量（只读；OCR 画面文字 + whisper 语音校对 + 多人帧逐脸）。 */
function SampleQuality({ runNo, shotNo }: { runNo: string; shotNo: number }) {
  const q = useMutation({ mutationFn: () => api.runQualityCheck(runNo, shotNo) });
  const idm = useMutation({ mutationFn: () => api.runIdentityCheck(runNo, shotNo, true) });
  const qd: any = q.data?.quality;
  const md: any = idm.data?.measure;
  return (
    <div className="mt-3 space-y-2 rounded border border-slate-800 p-3">
      <p className="text-xs text-slate-400">质量门（镜{shotNo}）：OCR 画面文字 + whisper 语音校对 + 多人帧逐脸</p>
      <div className="flex flex-wrap gap-2">
        <button className="rounded bg-slate-700 px-3 py-1 text-xs text-white" disabled={q.isPending} onClick={() => q.mutate()}>质检镜{shotNo}</button>
        <button className="rounded border border-slate-700 px-3 py-1 text-xs text-slate-300" disabled={idm.isPending} onClick={() => idm.mutate()}>多人帧身份度量</button>
      </div>
      {q.error && <p className="text-xs text-rose-400">质检失败：{String((q.error as Error).message)}</p>}
      {qd && (
        <>
          <p className="text-xs">结论：<b className={qd.passed ? 'text-emerald-400' : 'text-amber-400'}>{qd.passed ? 'PASS' : (qd.ocr?.pass ? '待确认（UNVERIFIED）' : 'FAIL')}</b>
            <span className="ml-2 text-slate-500">OCR {qd.ocr?.status} · 检出 {qd.ocr?.detected?.length ?? 0} 条 · 可疑 {qd.ocr?.unexpected?.length ?? 0} 条</span></p>
          {(qd.ocr?.unexpected?.length ?? 0) > 0 && <p className="text-xs text-rose-400">可疑画面文字：{qd.ocr.unexpected.join(' / ')}</p>}
          {qd.dialogue && <p className="text-xs text-slate-400">语音校对：{qd.dialogue.status} · 相似度 {qd.dialogue.similarity ?? '-'} · 转写「{qd.asr?.text || '（空）'}」</p>}
          {!qd.ocr?.fileFound && <p className="text-xs text-slate-500">该镜首帧文件缺失（未提交出片）→ 不假通过。</p>}
        </>
      )}
      {idm.error && <p className="text-xs text-rose-400">身份度量失败：{String((idm.error as Error).message)}</p>}
      {idm.isPending && <p className="text-xs text-slate-500">度量中…</p>}
      {md && (
        <p className="text-xs text-slate-400">多人帧：检出 {md.results?.[0]?.faceCount ?? 0} 张脸 · {md.results?.length ?? 0} 个锚点 ·
          {md.results?.map((r: any) => `${r.anchor} ${r.status}(${r.cosSim ?? '-'})`).join(' / ')}</p>
      )}
    </div>
  );
}

export function SamplePage() {
  const { run, view, tasks } = useMediaRun();
  const { projects, pid, setPid } = useProjectPicker();
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: () => api.createRun({ projectId: Number(pid), stage: 'MEDIA' }),
    onSuccess: () => qc.invalidateQueries(),
  });
  return (
    <>
    <Card title="样片确认（SAMPLE 门）" extra={
      <span className="flex gap-2">
        <select className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs" value={pid} onChange={(e) => setPid(e.target.value)} aria-label="选择项目">
          {(projects.data ?? []).map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        <button className="rounded bg-slate-700 px-3 py-1 text-xs text-white" disabled={!pid || m.isPending} onClick={() => m.mutate()}>发起 MEDIA 运行</button>
      </span>
    }>
      {m.error && <p className="mb-2 text-xs text-rose-400">发起失败：{String((m.error as Error).message)}</p>}
      {m.isSuccess && <p className="mb-2 text-xs text-emerald-400">已发起 {m.data?.runNo ?? ''}，默认 mock 不烧积分。</p>}
      {!run && <p className="text-xs text-slate-500">暂无提交过媒体的 MEDIA 运行。</p>}
      {run && <p className="mb-2 text-xs text-slate-400">{run.runNo} · {view.data?.status}</p>}
      <Table head={['镜', '通道', '状态', '预估', '实扣', '产物']}
        rows={(tasks?.tasks ?? []).map((t: any) => [t.shotNo, t.channel, t.status, t.estCredit, t.actualCredit, t.file ?? '-'])} />
      {run && <SampleQuality runNo={run.runNo} shotNo={1} />}
      {run && <div className="mt-3"><GateButtons runNo={run.runNo} steps={view.data?.steps ?? []} /></div>}
    </Card>
    <RealSamples />
    </>
  );
}

export function FilmPage() {
  const { run, tasks } = useMediaRun();
  const film = (tasks?.tasks ?? []).find((t: any) => t.channel === 'EDIT' && t.status === 'SUCCEEDED');
  return (
    <>
    <Card title="成片预览">
      {!run && <p className="text-xs text-slate-500">暂无 MEDIA 运行。</p>}
      {run && !film && <p className="text-xs text-slate-500">{run.runNo} 尚未出成片（EDIT 未 SUCCEEDED）。</p>}
      {run && film && (
        <div className="space-y-3">
          <video className="w-full max-w-3xl rounded border border-slate-800" controls src={api.gwFileUrl(run.runNo, 'film.mp4')} />
          <div className="flex gap-2">
            {[1, 2, 3].map((n) => (
              <img key={n} className="h-24 rounded border border-slate-800" src={api.gwFileUrl(run.runNo, `last${n}.png`)} alt={`镜${n}尾帧`} />
            ))}
          </div>
          <p className="text-xs text-slate-500">产物只读预览经网关 /media/file（路径锁死本 run 目录）。</p>
        </div>
      )}
    </Card>
    <RealSamples channel="VIDEO" />
    </>
  );
}

export function CostPage() {
  const [runNo, setRunNo] = useState('');
  const est = useMutation({ mutationFn: () => api.estimate(runNo) });
  const rec = useQuery({ queryKey: ['reconcile', runNo], queryFn: () => api.reconcile(runNo), enabled: !!runNo, retry: false });
  const tok = useQuery({ queryKey: ['tokens', runNo], queryFn: () => api.tokens(`?runNo=${runNo}`), enabled: !!runNo });
  return (
    <>
      <Card title="费用面板" extra={<span className="flex gap-2"><RunPicker value={runNo} onChange={setRunNo} />
        <button className="rounded bg-slate-700 px-3 py-1 text-xs text-white" disabled={!runNo || est.isPending} onClick={() => est.mutate()}>预估</button></span>}>
        {est.data && (
          <p className="text-xs text-slate-300">预估 <b className="text-slate-100">{est.data.estCredit}</b> 积分 ·
            图 {est.data.breakdown.image.count}×{est.data.breakdown.image.unitCredit} ·
            片 {est.data.breakdown.video.estCredit}（{est.data.breakdown.video.unit}） ·
            音 {est.data.breakdown.audio.count}×{est.data.breakdown.audio.unitCredit}</p>
        )}
        {est.error && <p className="text-xs text-rose-400">{String((est.error as Error).message)}</p>}
        <State q={tok} />
        <Table head={['runNo', '上限', '预占', '实扣', '刹车', '版本']}
          rows={(tok.data ?? []).map((t: any) => [t.runNo, t.limitCredit, t.reservedCredit, t.actualCredit, t.brakeStatus, t.version])} />
      </Card>
      <Card title="对账（预估 vs 实扣）">
        <State q={rec} />
        {rec.data && (
          <>
            <p className="mb-2 text-xs text-slate-300">预估 {rec.data.estTotal} · 实扣 {rec.data.actualTotal} · 差 <b className={rec.data.diff === 0 ? 'text-emerald-400' : 'text-rose-400'}>{rec.data.diff}</b></p>
            <Table head={['镜', '通道', '预估', '实扣']}
              rows={(rec.data.diffDetail ?? []).map((d: any) => [d.shotNo, d.channel, d.est, d.actual])} />
          </>
        )}
      </Card>
    </>
  );
}

export function TimelinePage() {
  const [runNo, setRunNo] = useState('');
  const tl = useQuery({ queryKey: ['timeline', runNo], queryFn: () => api.timeline(runNo), enabled: !!runNo, refetchInterval: 5000 });
  return (
    <Card title="运行时间线（事件溯源）" extra={<RunPicker value={runNo} onChange={setRunNo} />}>
      <State q={tl} />
      {tl.data && <p className="mb-2 text-xs text-slate-400">next=<b className="text-slate-200">{tl.data.next}</b> · 已花 {tl.data.spentCredit}</p>}
      <Table head={['seq', '类型', '步骤', 'taskId', '指纹', '时间']}
        rows={(tl.data?.events ?? []).map((e: any) => [e.seq, e.type, e.step ?? '-', e.taskId ?? '-', String(e.fp ?? '').slice(0, 10), e.time])} />
    </Card>
  );
}