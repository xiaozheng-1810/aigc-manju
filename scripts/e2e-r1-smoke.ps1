# R1 端到端联调：建 run -> timeline(DISPATCH/SUCCEED) -> 人工门 APPROVE -> run SUCCEEDED + CORS + 中文
# 前置：control-plane 已在 :8080 运行。用法：pwsh -File scripts/e2e-r1-smoke.ps1
$ErrorActionPreference = 'Stop'
$base = 'http://localhost:8080'
$fail = 0
function Check($name, $cond) { if ($cond) { "PASS  $name" } else { "FAIL  $name"; $script:fail++ } }

# 1. 项目列表（中文）
$p = Invoke-RestMethod "$base/api/projects"
Check '项目列表 code=0' ($p.code -eq 0)
Check '种子项目中文无乱码' ($p.data[0].name -match '青霄宗')

# 2. 创建 MARKET 运行（同步驱动到人工门）
$run = Invoke-RestMethod -Method Post -Uri "$base/api/runs" -ContentType 'application/json; charset=utf-8' -Body '{"projectId":1001,"stage":"MARKET","budgetCredit":600}'
$runNo = $run.data.runNo
Check '创建运行 code=0' ($run.code -eq 0)
Check "运行停在人工门 ($runNo)" ($run.data.status -eq 'WAITING_GATE')
Check 'DAG 2 节点 1 门' ($run.data.steps.Count -eq 2 -and $run.data.gates -eq 1)

# 3. 时间线：DISPATCH + SUCCEED，next=HUMAN
$tl = Invoke-RestMethod "$base/api/runs/$runNo/timeline"
$types = $tl.data.events | ForEach-Object { $_.type }
Check 'timeline 含 DISPATCH' ($types -contains 'DISPATCH')
Check 'timeline 含 SUCCEED' ($types -contains 'SUCCEED')
Check 'next=HUMAN:market.report' ($tl.data.next -eq 'HUMAN:market.report')

# 4. 增量拉取
$tl2 = Invoke-RestMethod "$base/api/runs/$runNo/timeline?fromSeq=2"
Check 'fromSeq 增量拉取' ($tl2.data.events.Count -lt $tl.data.events.Count)

# 5. 人工门放行 -> run SUCCEEDED
$d = Invoke-RestMethod -Method Post -Uri "$base/api/runs/$runNo/gates/market.report/decision" -ContentType 'application/json' -Body '{"decision":"APPROVE"}'
Check '门放行 state=SUCCEEDED' ($d.data.state -eq 'SUCCEEDED')
$after = Invoke-RestMethod "$base/api/runs/$runNo"
Check 'run 终态 SUCCEEDED' ($after.data.status -eq 'SUCCEEDED')
$tl3 = Invoke-RestMethod "$base/api/runs/$runNo/timeline"
Check 'next=DONE' ($tl3.data.next -eq 'DONE')
Check 'GATE_APPROVE 事件落库' (($tl3.data.events | ForEach-Object { $_.type }) -contains 'GATE_APPROVE')

# 6. 非法门操作 -> 409
try { Invoke-RestMethod -Method Post -Uri "$base/api/runs/$runNo/gates/market.report/decision" -ContentType 'application/json' -Body '{"decision":"APPROVE"}' > $null; Check '重复放行应 409' $false }
catch { Check '重复放行返回 409' ($_.Exception.Response.StatusCode.value__ -eq 409) }

# 7. CORS（前端跨域联调前提）
$resp = Invoke-WebRequest -Uri "$base/api/projects" -Headers @{ Origin = 'http://localhost:5173' } -UseBasicParsing
Check 'CORS 允许前端来源' ($resp.Headers['Access-Control-Allow-Origin'] -ne $null)

if ($fail -eq 0) { "RESULT: ALL PASS (runNo=$runNo)"; exit 0 } else { "RESULT: $fail FAIL"; exit 1 }