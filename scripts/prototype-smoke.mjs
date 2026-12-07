// 原型冒烟测试：提取内联脚本，stub DOM，遍历全部页面 + LIVE/MOCK 双模式时间线 + 抽屉 + 命令面板
// 用法: node scripts/prototype-smoke.mjs
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const html = readFileSync(path.join(root, 'prototype', '幻暮工作台原型.html'), 'utf-8');
const scripts = [...html.matchAll(/<script(?![^>]*src)[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]).join('\n');
if (!scripts.includes('pageTimeline')) { console.error('FAIL: 未提取到主脚本'); process.exit(1); }

const el = () => ({ innerHTML: '', value: '', style: {}, dataset: {}, classList: { add(){}, remove(){} }, focus(){}, appendChild(){}, remove(){} });
const sandbox = {
  console,
  document: {
    documentElement: { dataset: { theme: 'light', density: 'compact' } },
    getElementById: () => el(),
    createElement: () => el(),
    addEventListener(){},
    body: el(),
    hidden: false,
  },
  window: { addEventListener(){}, scrollTo(){} },
  location: { hash: '#/board' },
  localStorage: { getItem: () => null, setItem(){} },
  setInterval: () => 0, setTimeout: () => 0, clearTimeout(){},
  fetch: async () => { throw new Error('offline-stub'); },
};
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(scripts + '\n;globalThis.__T={PAGES,state,API,render,renderLayer,cmdList,filtered,pageTimeline};', sandbox);
const T = sandbox.__T;

let n = 0;
for (const [name, fn] of Object.entries(T.PAGES)) {
  T.state.route = name;
  const out = fn();
  if (typeof out !== 'string' || out.length < 50) { console.error('FAIL page:', name); process.exit(1); }
  n++;
}
// MOCK 时间线
T.API.live = false; T.API.runNo = null;
if (!T.pageTimeline().includes('MOCK')) { console.error('FAIL: mock 时间线'); process.exit(1); }
// LIVE 时间线（真实事件形状）
T.API.live = true; T.API.runNo = 'R20261208-0001'; T.API.next = 'HUMAN:market.report'; T.API.spent = 0;
T.API.events = [
  { seq: 1, type: 'DISPATCH', step: 'market.research', taskId: 't-abc', fp: null },
  { seq: 2, type: 'SUCCEED', step: 'market.research', taskId: 't-abc', fp: 'a'.repeat(64) },
  { seq: 3, type: 'GATE_APPROVE', step: 'market.report', taskId: 'gate-market.report', fp: 'b'.repeat(64) },
];
const live = T.pageTimeline();
for (const want of ['LIVE', 'R20261208-0001', 'GATE_APPROVE', 'market.research', 'HUMAN:market.report', '事件流（真实）']) {
  if (!live.includes(want)) { console.error('FAIL live 时间线缺:', want); process.exit(1); }
}
// 抽屉 + 面板 + 全量 render
for (const d of ['gates', 'judge', 'ver', null]) { T.state.drawer = d; T.state.drawerArg = 5; T.render(); }
T.state.palette = true; T.renderLayer(); T.state.palette = null;
if (T.cmdList().length < 10) { console.error('FAIL cmdList'); process.exit(1); }
T.filtered();
console.log(`ALL OK (${n} pages, mock+live timeline, drawers, palette)`);
process.exit(0);