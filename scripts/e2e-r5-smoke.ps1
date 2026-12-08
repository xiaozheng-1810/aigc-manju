# R5 端到端：预估余额校验 -> best-of-2 两笔取优 -> AUDIO/EDIT 入账 -> 样片 REVISE 退回分镜不烧全量 -> 重复提交不二次扣费 -> 对账闭环
# 前置：control-plane :8080 + media-gateway :8001（R5 版）均在运行
# 用法：pwsh -File scripts/e2e-r5-smoke.ps1
$ErrorActionPreference = 'Stop'
$base = 'http://localhost:8080'
$gw = 'http://localhost:8001'
$fail = 0
function Check($name, $cond) { if ($cond) { "PASS  $name" } else { "FAIL  $name"; $script:fail++ } }
function Post($path, $obj) { Invoke-RestMethod -Method Post -Uri "$base$path" -ContentType 'application/json; charset=utf-8' -Body ($obj | ConvertTo-Json -Depth 8) }
function GPost($path, $obj) { Invoke-RestMethod -Method Post -Uri "$gw$path" -ContentType 'application/json; charset=utf-8' -Body ($obj | ConvertTo-Json -Depth 8) }
function Gate($runNo, $stepKey) { Post "/api/runs/$runNo/gates/$stepKey/decision" @{ decision = 'APPROVE' } }

# 1. 24s 项目 + 前置链路（台词在镜 1/2 → 音频 2 句）
$proj = Post '/api/projects' @{ name = 'R5 演示 · 青霄宗'; topic = '外门弟子沈青梧受辱后觉醒上古剑脉，宗门大比夺回玄铁令'; genre = '修仙'; targetSec = 24; budgetCredit = 600 }
$pid2 = $proj.data.projectId
$m = (Post '/api/runs' @{ projectId = $pid2; stage = 'MARKET' }).data; Gate $m.runNo 'market.report' > $null
$s = (Post '/api/runs' @{ projectId = $pid2; stage = 'STORY' }).data
Gate $s.runNo 'story.outline' > $null; Gate $s.runNo 'story.script' > $null
$cmp = Post '/api/storyboards/compile' @{ runNo = $s.runNo; episodeNo = 1; targetSec = 24 }
$sbId = $cmp.data.storyboardId
$b = (Post '/api/runs' @{ projectId = $pid2; stage = 'BOARD' }).data
$boardRunNo = $b.runNo
Gate $boardRunNo 'board.assets' > $null; Gate $boardRunNo 'board.confirm' > $null

# 2. MEDIA（best-of-2 镜 2）停样片门；预估端点余额校验（48 图 + 57 视频 + 4 音频 = 109）
$r4 = (Post '/api/runs' @{ projectId = $pid2; stage = 'MEDIA'; budgetCredit = 600; bestOf2Shots = @(2) }).data
Check 'MEDIA 停样片门' ($r4.status -eq 'WAITING_GATE')
$est = Post "/api/runs/$($r4.runNo)/media/estimate" @{}
Check '预估含 best-of-2 与音频 =109' ($est.data.estCredit -eq 109)
Check '余额校验 affordable (600-33=567)' ($est.data.balance.affordable -eq $true -and $est.data.balance.available -eq 567)

# 3. 样片 REVISE：退回分镜修订，只烧样片钱（33×2=66），FULL 未放行
$rev = Post "/api/runs/$($r4.runNo)/gates/media.sample/decision" @{ decision = 'REVISE'; comment = '样片光向不对' }
Check '样片门 REVISE 修订号+1' ($rev.data.revisionNo -eq 1)
$est2 = Post "/api/runs/$($r4.runNo)/media/estimate" @{}
Check '退回分镜后只烧两轮样片 66' ($est2.data.balance.actual -eq 66)
$q0 = GPost '/media/query' @{ runNo = $r4.runNo; keys = @() }
Check '账本仅样片 6 笔（无 FULL）' ($q0.tasks.Count -eq 6)
$boardAfter = Invoke-RestMethod "$base/api/runs/$boardRunNo"
Check '分镜修订重跑 BOARD 至完成（门首轮已批不重停）' ($boardAfter.data.status -eq 'SUCCEEDED')

# 4. 放行样片 -> 全量（best-of-2 镜 2 两笔）-> identity -> 剪辑门
Gate $r4.runNo 'media.sample' > $null
$mid = Invoke-RestMethod "$base/api/runs/$($r4.runNo)"
Check '全量+identity 后停剪辑门' ($mid.data.status -eq 'WAITING_GATE')
$q = GPost '/media/query' @{ runNo = $r4.runNo; keys = @() }
$b2 = $q.tasks | Where-Object { $_.shotNo -eq 2 -and $_.channel -eq 'IMAGE' }
Check 'best-of-2 记账两笔' ($b2.Count -eq 2)
Check '取优恰好一笔 chosen' (($b2 | Where-Object { $_.chosen -eq $true }).Count -eq 1)
$aud = $q.tasks | Where-Object { $_.channel -eq 'AUDIO' }
Check 'AUDIO 通道入账 3 笔 (样片×2+全量×1)' ($aud.Count -eq 3)

# 5. 剪辑门 -> EDIT 入账 -> 对账闭环（66 + 45 + 31 + 0 = 142）
Gate $r4.runNo 'media.edit' > $null; Gate $r4.runNo 'media.final' > $null
$rec = Invoke-RestMethod "$base/api/runs/$($r4.runNo)/reconcile"
Check '对账 est=142' ($rec.data.estTotal -eq 142)
Check '对账 actual=142' ($rec.data.actualTotal -eq 142)
Check '对账 diff=0' ($rec.data.diff -eq 0)
$edit = $rec.data.diffDetail | Where-Object { $_.channel -eq 'EDIT' }
Check 'EDIT 通道入帐本 (价 0)' ($edit.Count -eq 1 -and $edit[0].actual -eq 0)
$film = "D:\dev\ideaWork\aigc-manju\data\runs\$($r4.runNo)\media\film.mp4"
Check '成片存在' (Test-Path $film)

# 6. 重复提交不二次扣费（公共 submit 端点，对账后再打一次 FULL）
$before = (Invoke-RestMethod "$base/api/runs/$($r4.runNo)/timeline").data.spentCredit
Post "/api/runs/$($r4.runNo)/media/submit" @{ mode = 'FULL' } > $null
$after = (Invoke-RestMethod "$base/api/runs/$($r4.runNo)/timeline").data.spentCredit
Check "重复 FULL 提交零新增扣费 ($before->$after)" ($before -eq $after -and $after -eq 142)

if ($fail -eq 0) { "RESULT: ALL PASS (runNo=$($r4.runNo))"; exit 0 } else { "RESULT: $fail FAIL"; exit 1 }