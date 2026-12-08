# R3 端到端：FULL 编译（12~20 镜求解器）-> violations -> 定向修订（冻结其余镜）-> 修订上限转人工
# 前置：control-plane :8080。用法：pwsh -File scripts/e2e-r3-smoke.ps1
$ErrorActionPreference = 'Stop'
$base = 'http://localhost:8080'
$fail = 0
function Check($name, $cond) { if ($cond) { "PASS  $name" } else { "FAIL  $name"; $script:fail++ } }
function Post($path, $obj) { Invoke-RestMethod -Method Post -Uri "$base$path" -ContentType 'application/json; charset=utf-8' -Body ($obj | ConvertTo-Json -Depth 8) }
function Gate($runNo, $stepKey) { Post "/api/runs/$runNo/gates/$stepKey/decision" @{ decision = 'APPROVE' } }

# 1. 60s 项目 + MARKET/STORY 前置
$proj = Post '/api/projects' @{ name = 'R3 演示 · 青霄宗'; topic = '外门弟子沈青梧受辱后觉醒上古剑脉，宗门大比夺回玄铁令'; genre = '修仙'; targetSec = 60; budgetCredit = 600 }
$pid2 = $proj.data.projectId
$r1 = (Post '/api/runs' @{ projectId = $pid2; stage = 'MARKET' }).data; Gate $r1.runNo 'market.report' > $null
$r2 = (Post '/api/runs' @{ projectId = $pid2; stage = 'STORY' }).data
Gate $r2.runNo 'story.outline' > $null; Gate $r2.runNo 'story.script' > $null

# 2. FULL 编译
$cmp = Post '/api/storyboards/compile' @{ runNo = $r2.runNo; episodeNo = 1; targetSec = 60 }
$sbId = $cmp.data.storyboardId
Check '编译产出分镜稿' ($cmp.code -eq 0 -and $sbId -gt 0)
Check 'FULL 模式 12~20 镜' ($cmp.data.mode -eq 'FULL' -and $cmp.data.shots.Count -ge 12 -and $cmp.data.shots.Count -le 20)
Check '合计严格 60s' ($cmp.data.totalSec -eq 60.0)
Check '判据零失败' ($cmp.data.judge.failed -eq 0)
Check '状态 PASSED' ($cmp.data.status -eq 'PASSED')

# 3. violations 空
$v = Invoke-RestMethod "$base/api/storyboards/$sbId/violations"
Check 'violations 空列表' ($v.data.items.Count -eq 0)
$vShot = Invoke-RestMethod "$base/api/storyboards/$sbId/violations?scope=SHOT"
Check 'scope 过滤可用' ($vShot.code -eq 0)

# 4. 定向修订 [5,9]（冻结其余镜由 Python 性质测试覆盖）
$rev1 = Post "/api/storyboards/$sbId/revise" @{ shotNos = @(5, 9); humanComment = '第 9 镜别用手部特写' }
Check '修订轮次 1' ($rev1.data.revisionNo -eq 1)
Check '只重写 5/9 镜' (($rev1.data.rewritten -join ',') -eq '5,9')
Check '修订后仍 PASSED' ($rev1.data.status -eq 'PASSED')
$rev2 = Post "/api/storyboards/$sbId/revise" @{ shotNos = @(5) }
Check '修订轮次 2' ($rev2.data.revisionNo -eq 2)

# 5. 上限：第三轮 -> ESCALATED
$rev3 = Post "/api/storyboards/$sbId/revise" @{ shotNos = @(5) }
Check '修订上限转人工 ESCALATED' ($rev3.data.status -eq 'ESCALATED')

# 6. R2 简化路径回归（24s 项目 3 镜）
$proj24 = Post '/api/projects' @{ name = 'R3 回归 · 24s'; topic = '青霄宗'; targetSec = 24; budgetCredit = 600 }
$pid24 = $proj24.data.projectId
$m = (Post '/api/runs' @{ projectId = $pid24; stage = 'MARKET' }).data; Gate $m.runNo 'market.report' > $null
$s = (Post '/api/runs' @{ projectId = $pid24; stage = 'STORY' }).data
Gate $s.runNo 'story.outline' > $null; Gate $s.runNo 'story.script' > $null
$b = (Post '/api/runs' @{ projectId = $pid24; stage = 'BOARD' }).data
Check '24s 简化路径仍停在资产门' ($b.status -eq 'WAITING_GATE')

if ($fail -eq 0) { "RESULT: ALL PASS (storyboardId=$sbId)"; exit 0 } else { "RESULT: $fail FAIL"; exit 1 }