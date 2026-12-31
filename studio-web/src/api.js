// 幻暮工作台 API 客户端：浏览器走 vite 代理（/api、/gw），Node 冒烟走环境变量直连。
// 控制面响应 {code,msg,data} 解包；网关裸 JSON 原样返回。
const isBrowser = typeof window !== 'undefined';
const CP = isBrowser ? '' : (process.env.HUANMU_CP_BASE || 'http://127.0.0.1:8080');
const GW = isBrowser ? '/gw' : (process.env.HUANMU_GW_BASE || 'http://127.0.0.1:8001');

async function req(url, opts) {
  const r = await fetch(url, opts);
  if (!r.ok) throw new Error(`${url} -> HTTP ${r.status}`);
  return r.json();
}
async function cp(path, body) {
  const j = await req(CP + '/api' + path, body === undefined ? undefined
    : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (j.code !== 0) throw new Error(`${path} -> code ${j.code} ${j.msg}`);
  return j.data;
}
async function gw(path, body) {
  return req(GW + path, body === undefined ? undefined
    : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
}

export const api = {
  projects: () => cp('/projects'),
  createProject: (b) => cp('/projects', b),
  runs: (projectId) => cp('/runs' + (projectId ? `?projectId=${projectId}` : '')),
  run: (no) => cp(`/runs/${no}`),
  createRun: (b) => cp('/runs', b),
  gate: (no, stepKey, decision, comment) => cp(`/runs/${no}/gates/${stepKey}/decision`, { decision, comment }),
  timeline: (no, fromSeq = 0) => cp(`/runs/${no}/timeline?fromSeq=${fromSeq}`),
  storyboards: (runNo) => cp('/storyboards' + (runNo ? `?runNo=${runNo}` : '')),
  violations: (sbId) => cp(`/storyboards/${sbId}/violations`),
  props: (sbId) => cp(`/storyboards/${sbId}/props`),
  anchors: (projectId) => cp('/assets/anchors' + (projectId ? `?projectId=${projectId}` : '')),
  judgeRules: (scope) => cp('/judge/rules' + (scope ? `?scope=${scope}` : '')),
  blocks: () => cp('/skills/blocks'),
  block: (code) => cp(`/skills/blocks/${code}`),
  assemblePreview: (b) => cp('/skills/assemble/preview', b),
  suites: () => cp('/evals/suites'),
  evalRun: (suiteCode, split = 'ALL') => cp('/evals/runs', { suiteCode, split }),
  evalReport: (id) => cp(`/evals/runs/${id}/report`),
  tokens: (q = '') => cp('/budget/tokens' + q),
  templates: () => cp('/flow/templates'),
  estimate: (no) => cp(`/runs/${no}/media/estimate`, {}),
  reconcile: (no) => cp(`/runs/${no}/reconcile`),
  runQualityCheck: (no, shotNo) => cp(`/runs/${no}/shots/${shotNo}/quality-check`, {}),
  runIdentityCheck: (no, shotNo, multiFace = false) => cp(`/runs/${no}/shots/${shotNo}/identity-check`, { multiFace }),
  gwHealth: () => gw('/health'),
  gwQuery: (runNo) => gw('/media/query', { runNo }),
  gwFileUrl: (runNo, name) => `${GW}/media/file?runNo=${encodeURIComponent(runNo)}&name=${encodeURIComponent(name)}`,
};