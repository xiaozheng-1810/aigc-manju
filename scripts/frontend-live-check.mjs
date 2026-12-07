// 前端真实联调：把原型里的 API 桥代码原样提取，在 Node 里连真实控制面跑一遍
// 用法: node scripts/frontend-live-check.mjs  （前置：control-plane 在 :8080）
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const html = readFileSync(path.join(root, 'prototype', '幻暮工作台原型.html'), 'utf-8');
const m = html.match(/\/\* ===== 控制面联调[\s\S]*?\*\/([\s\S]*?)\/\* ===== 工具 ===== \*\//);
if (!m) { console.error('FAIL: 未提取到 API 桥'); process.exit(1); }

const logs = [];
const sandbox = {
  console, fetch, setInterval: () => 0,
  document: { hidden: false },
  window: { addEventListener(){} },
  render(){}, toast(msg){ logs.push(msg); },
};
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(m[1] + '\n;globalThis.__A={API,apiPing,apiCreateRun,apiRefresh,apiGate};', sandbox);
const A = sandbox.__A;

await A.apiPing();
if (!A.API.live) { console.error('FAIL: apiPing 未连上控制面'); process.exit(1); }
console.log('PASS  apiPing -> LIVE');

A.API.stage = 'STORY';
await A.apiCreateRun();
if (!A.API.runNo) { console.error('FAIL: apiCreateRun 无 runNo', logs); process.exit(1); }
console.log('PASS  apiCreateRun ->', A.API.runNo);
if (A.API.next !== 'HUMAN:story.outline') { console.error('FAIL: next=', A.API.next); process.exit(1); }
console.log('PASS  STORY 停在 story.outline 人工门, 事件', A.API.events.length, '条');

await A.apiGate('REVISE');
if (!A.API.events.some(e => e.type === 'GATE_REVISE')) { console.error('FAIL: 无 GATE_REVISE'); process.exit(1); }
console.log('PASS  apiGate(REVISE) -> GATE_REVISE 落事件流');

await A.apiGate('APPROVE');
await A.apiGate('APPROVE');   // 下一道门 story.script
if (A.API.next !== 'DONE') { console.error('FAIL: 终态 next=', A.API.next); process.exit(1); }
console.log('PASS  两道门放行 -> DONE, 共', A.API.events.length, '条真实事件');
console.log('ALL OK');
process.exit(0);