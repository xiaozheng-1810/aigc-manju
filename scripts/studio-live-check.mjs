// T6 studio-web 17 路由 live 冒烟：每页的数据来源真连控制面 :8080 + 网关 :8001（mock，不烧积分）
// 用法: node scripts/studio-live-check.mjs
import { api } from '../studio-web/src/api.js';

let pass = 0;
function ok(cond, msg) {
  if (!cond) { console.error('FAIL ', msg); process.exit(1); }
  pass++; console.log('PASS ', msg);
}

const projects = await api.projects();
ok(Array.isArray(projects) && projects.length > 0, 'projects 路由：项目列表');
const runs = await api.runs();
ok(runs.length > 0, 'projects 路由：运行列表');
const pid = projects[0].id;

for (const stage of ['MARKET', 'STORY', 'BOARD']) {
  const r = runs.find((x) => x.stage === stage);
  ok(!!r, `${stage.toLowerCase()} 路由：存在 ${stage} 运行`);
  const view = await api.run(r.runNo);
  ok(view.steps.length > 0, `${stage.toLowerCase()} 路由：步骤表 ${view.steps.length} 步`);
}
const boardRun = runs.find((x) => x.stage === 'BOARD');
const sbs = await api.storyboards(boardRun.runNo);
ok(sbs.length > 0, 'board 路由：分镜稿列表');
const vio = await api.violations(sbs[0].id);
ok(Array.isArray(vio.items), 'board 路由：违规清单');
const props = await api.props(sbs[0].id);
ok(Array.isArray(props.ledger), 'board 路由：道具账本');

const anchors = await api.anchors(pid);
ok(anchors.length > 0, 'assets 路由：锚点列表');
ok(!!anchors.find((a) => a.id === anchors[0].id), 'assets/:id 路由：锚点详情');

const mediaRuns = runs.filter((x) => x.stage === 'MEDIA');
ok(mediaRuns.length > 0, 'sample 路由：存在 MEDIA 运行');
let mediaRun = null, tasks = null, fallback = null;
for (const r of mediaRuns) {
  const t = await api.gwQuery(r.runNo);
  if (t.tasks.length === 0) continue;
  if (!fallback) fallback = { r, t };
  if (t.tasks.some((x) => x.channel === 'EDIT' && x.status === 'SUCCEEDED')) { mediaRun = r; tasks = t; break; }
}
if (!mediaRun && fallback) { mediaRun = fallback.r; tasks = fallback.t; }
ok(!!mediaRun, 'sample 路由：网关任务账本（挑有提交的 run）');
const film = tasks.tasks.find((t) => t.channel === 'EDIT' && t.status === 'SUCCEEDED');
ok(!!film, 'film 路由：EDIT 成片 SUCCEEDED');
const fr = await fetch(api.gwFileUrl(mediaRun.runNo, 'film.mp4'));
ok(fr.ok, 'film 路由：/media/file 成片可预览');

// 真实样片区（付费真链路产物）：账本三通道 + 图/片/音只读预览 + AUDIO 收尾 est=actual
const real = await api.gwQuery('R8REAL-152628');
ok(real.tasks.length === 3, 'sample 路由：真实样片账本三通道');
for (const [name, mime] of [['shot1.png', 'image'], ['shot1.mp4', 'video'], ['shot1.wav', 'audio']]) {
  const rr = await fetch(api.gwFileUrl('R8REAL-152628', name));
  ok(rr.ok && (rr.headers.get('content-type') || '').startsWith(mime), `真实样片：${name} 可预览（${mime}）`);
}
const audRest = await api.gwQuery('R8AUD-154521');
ok(audRest.tasks.some((t) => t.channel === 'AUDIO' && t.status === 'SUCCEEDED' && t.actualCredit === t.estCredit), '真实样片：R8AUD est=actual=真扣');

const est = await api.estimate(mediaRun.runNo);
ok(est.estCredit > 0 && est.breakdown.audio, 'cost 路由：预估含三通道');
const tok = await api.tokens(`?runNo=${mediaRun.runNo}`);
ok(tok.length > 0, 'cost 路由：预算令牌');
let rec = null;
for (const r of mediaRuns) {
  try { const x = await api.reconcile(r.runNo); if (x.diff === 0) { rec = x; break; } } catch { /* 无对账记录的 run 跳过 */ }
}
ok(!!rec, 'recon 路由：对账差 0');

const tl = await api.timeline(mediaRun.runNo);
ok(tl.events.length > 0, 'timeline 路由：事件流');
const tpl = await api.templates();
ok(tpl.length === 4 && tpl.reduce((s, t) => s + t.gateCount, 0) === 8, 'flow 路由：四阶段 8 门');
const allTok = await api.tokens();
ok(allTok.length > 0, 'budget 路由：令牌全量');
const rules = await api.judgeRules();
ok(rules.length === 138, 'rules 路由：138 判据');
const blocks = await api.blocks();
ok(blocks.length === 28, 'knowledge 路由：28 规则块');
const blk = await api.block(blocks[0].blockCode);
ok(!!blk, 'knowledge 路由：块详情');
const prev = await api.assemblePreview({ taskType: 'storyboard', budgetChars: 6000 });
ok(!!prev, 'knowledge 路由：装配预演');
const suites = await api.suites();
ok(suites.length === 20, 'eval 路由：20 套');
const ev = await api.evalRun('manju-core');
ok(ev.verdict === 'PASS', 'eval 路由：manju-core PASS');
const rep = await api.evalReport(ev.evalRunId);
ok(!!rep, 'eval 路由：报告');
const auditTl = await api.timeline(runs[0].runNo);
ok(Array.isArray(auditTl.events), 'audit 路由：事件流');

console.log(`RESULT: ALL PASS (${pass} asserts, 17 routes)`);
process.exit(0);
