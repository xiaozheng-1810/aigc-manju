# R4 端到端：锚点登记三视图 -> 道具账本 -> 真实余弦身份度量 -> 换脸标红 -> 无脸无法验证 -> DAG 标红拦截
# 前置：control-plane :8080 + media-gateway :8001（R4 版）均在运行
# 用法：pwsh -File scripts/e2e-r4-smoke.ps1
$ErrorActionPreference = 'Stop'
$base = 'http://localhost:8080'
$gw = 'http://localhost:8001'
$fail = 0
function Check($name, $cond) { if ($cond) { "PASS  $name" } else { "FAIL  $name"; $script:fail++ } }
function Post($path, $obj) { Invoke-RestMethod -Method Post -Uri "$base$path" -ContentType 'application/json; charset=utf-8' -Body ($obj | ConvertTo-Json -Depth 8) }
function GPost($path, $obj) { Invoke-RestMethod -Method Post -Uri "$gw$path" -ContentType 'application/json; charset=utf-8' -Body ($obj | ConvertTo-Json -Depth 8) }
function Gate($runNo, $stepKey) { Post "/api/runs/$runNo/gates/$stepKey/decision" @{ decision = 'APPROVE' } }
# R5 起 submit 异步：fixture 提交后轮询 query 至 SUCCEEDED 再度量（提交-查询-回填契约）
function WaitTasks($runNo, $keys) {
    foreach ($i in 1..100) {
        $q = GPost '/media/query' @{ runNo = $runNo; keys = $keys }
        $done = @($q.tasks | Where-Object { $_.status -eq 'SUCCEEDED' }).Count
        if ($done -eq $keys.Count) { return }
        Start-Sleep -Milliseconds 300
    }
    throw "fixture 任务超时未完成: $keys"
}

# 1. 24s 项目跑通 BOARD
$proj = Post '/api/projects' @{ name = 'R4 演示 · 青霄宗'; topic = '外门弟子沈青梧受辱后觉醒上古剑脉，宗门大比夺回玄铁令'; genre = '修仙'; targetSec = 24; budgetCredit = 600 }
$pid2 = $proj.data.projectId
$m = (Post '/api/runs' @{ projectId = $pid2; stage = 'MARKET' }).data; Gate $m.runNo 'market.report' > $null
$s = (Post '/api/runs' @{ projectId = $pid2; stage = 'STORY' }).data
Gate $s.runNo 'story.outline' > $null; Gate $s.runNo 'story.script' > $null
$cmp = Post '/api/storyboards/compile' @{ runNo = $s.runNo; episodeNo = 1; targetSec = 24 }
$sbId = $cmp.data.storyboardId
$shot1 = $cmp.data.shots | Where-Object { $_.shotNo -eq 1 }
$shot2 = $cmp.data.shots | Where-Object { $_.shotNo -eq 2 }
Check '编译带 shotId' ($shot1.shotId -gt 0)
$b = (Post '/api/runs' @{ projectId = $pid2; stage = 'BOARD' }).data
Gate $b.runNo 'board.assets' > $null; Gate $b.runNo 'board.confirm' > $null

# 2. 锚点登记：三视图 + 身份锁
$chr = Post '/api/assets/characters' @{ projectId = $pid2; name = '沈青梧'; specText = '外门弟子，青衫束发，眉间剑痕' }
Check '角色登记三视图' ($chr.data.views.Count -eq 3)
Check 'FRONT 视图真实文件' (Test-Path ($chr.data.views | Where-Object { $_.view -eq 'FRONT' }).imageRef)
$chrOff = Post '/api/assets/characters' @{ projectId = $pid2; name = '沈青梧'; lockEnabled = $false }
Check '身份锁开关可关' ($chrOff.data.lockEnabled -eq $false)
Post '/api/assets/characters' @{ projectId = $pid2; name = '沈青梧' } > $null   # 锁回开

# 3. 道具账本
$props = Invoke-RestMethod "$base/api/storyboards/$sbId/props"
Check '账本逐镜落库' ($props.data.ledger.Count -gt 0)
Check '账本无断点' ($props.data.breaks.Count -eq 0)

# 4. MEDIA 停在样片门；首镜身份度量真实余弦通过
$r4 = (Post '/api/runs' @{ projectId = $pid2; stage = 'MEDIA'; budgetCredit = 600 }).data
Check 'MEDIA 停在样片门' ($r4.status -eq 'WAITING_GATE')
$ic = Post "/api/shots/$($shot1.shotId)/identity-check" @{}
Check '首镜身份通过' ($ic.data.red -eq $false)
$r0 = $ic.data.measure.results[0]
Check '余弦为真实分且过阈' ($r0.faceFound -eq $true -and $r0.cosSim -gt 0.363)

# 5. 换脸 fixture：样片门期间错贴沈青梧的脸到镜 1（主体是赵衡）-> 端点标红定位
GPost '/media/submit' @{ runNo = $r4.runNo; mode = 'FULL'; shots = @(@{ shotNo = 1; durationSec = 8; sceneLabel = '山门'; charsLabel = '赵衡'; faceKey = '@CHR_沈青梧' }); keys = @{ '1:IMAGE' = 'r4-swap-img'; '1:VIDEO' = 'r4-swap-vid' } } > $null
WaitTasks $r4.runNo @('r4-swap-img', 'r4-swap-vid')
$swap = Post "/api/shots/$($shot1.shotId)/identity-check" @{}
Check '换脸标红' ($swap.data.red -eq $true)
$sr = $swap.data.measure.results[0]
Check '换脸余弦低于阈值' ($sr.cosSim -lt 0.363)
Check '低分复核 MISMATCH' ($sr.vlmVerdict -eq 'MISMATCH')

# 6. DAG 拦截：放行样片门 -> 全量 -> identity 读到换脸首帧 -> FAILED 落在 identity 步
Gate $r4.runNo 'media.sample' > $null
$bad = Invoke-RestMethod "$base/api/runs/$($r4.runNo)"
Check 'DAG identity 标红拦截 FAILED' ($bad.data.status -eq 'FAILED')
$tl = Invoke-RestMethod "$base/api/runs/$($r4.runNo)/timeline"
$failEv = $tl.data.events | Where-Object { $_.type -eq 'FAIL' } | Select-Object -Last 1
Check 'FAIL 落在 media.identity 步' ($failEv.step -eq 'media.identity')

# 7. 无脸素材：无法验证，不假通过
GPost '/media/submit' @{ runNo = $r4.runNo; mode = 'FULL'; shots = @(@{ shotNo = 2; durationSec = 8; sceneLabel = '山门'; charsLabel = '沈青梧' }); keys = @{ '2:IMAGE' = 'r4-noface-img'; '2:VIDEO' = 'r4-noface-vid' } } > $null
WaitTasks $r4.runNo @('r4-noface-img', 'r4-noface-vid')
$nf = Post "/api/shots/$($shot2.shotId)/identity-check" @{}
Check '无脸走无法验证' ($nf.data.measure.results[0].status -eq 'UNVERIFIED')
Check '无脸不假通过' ($nf.data.red -eq $true -and $nf.data.measure.results[0].passed -eq $false)

if ($fail -eq 0) { "RESULT: ALL PASS (storyboardId=$sbId)"; exit 0 } else { "RESULT: $fail FAIL"; exit 1 }