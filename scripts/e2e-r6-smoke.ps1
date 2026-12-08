# R6 端到端：评测 14 条基线 -> 回归门 BLOCK -> 知识注入热生效 -> 崩溃三点位续跑不二次扣费 -> 重复投递零扣费
# 前置：control-plane :8080 + media-gateway :8001 均在运行（崩溃用例会自行重启控制面）
# 用法：pwsh -File scripts/e2e-r6-smoke.ps1
$ErrorActionPreference = 'Stop'
$base = 'http://127.0.0.1:8080'
$gw = 'http://127.0.0.1:8001'
$root = 'D:\dev\ideaWork\aigc-manju'
$fail = 0
function Check($name, $cond) { if ($cond) { "PASS  $name" } else { "FAIL  $name"; $script:fail++ } }
function Post($path, $obj) { Invoke-RestMethod -Method Post -Uri "$base$path" -ContentType 'application/json; charset=utf-8' -Body ($obj | ConvertTo-Json -Depth 8) }
function GPost($path, $obj) { Invoke-RestMethod -Method Post -Uri "$gw$path" -ContentType 'application/json; charset=utf-8' -Body ($obj | ConvertTo-Json -Depth 8) }
function Gate($runNo, $stepKey) { Post "/api/runs/$runNo/gates/$stepKey/decision" @{ decision = 'APPROVE' } }
function WaitUp {
    foreach ($i in 1..90) {
        Start-Sleep -Seconds 1
        try { Invoke-RestMethod "$base/api/projects" -TimeoutSec 2 > $null; return $true } catch { if ($_.Exception.Response) { return $true } }
    }
    return $false
}
function StopPlane {
    $c = Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue
    if ($c) { Stop-Process -Id $c[0].OwningProcess -Force -Confirm:$false; Start-Sleep -Seconds 2 }
}
function StartPlane {
    Start-Process pwsh -WindowStyle Hidden -ArgumentList '-NoProfile', '-Command',
    "`$env:JAVA_HOME='D:\dev\sdk\jdk17'; Set-Location '$root\control-plane'; & 'D:\dev\sdk\apache-maven-3.9.4\bin\mvn.cmd' -s ..\scripts\maven-settings.xml -q spring-boot:run *> `"$env:TEMP\control-plane-run.log`""
    if (-not (WaitUp)) { throw '控制面重启失败' }
}
function Chain($pid2) {
    $m = (Post '/api/runs' @{ projectId = $pid2; stage = 'MARKET' }).data; Gate $m.runNo 'market.report' > $null
    $s = (Post '/api/runs' @{ projectId = $pid2; stage = 'STORY' }).data
    Gate $s.runNo 'story.outline' > $null; Gate $s.runNo 'story.script' > $null
    $cmp = Post '/api/storyboards/compile' @{ runNo = $s.runNo; episodeNo = 1; targetSec = 24 }
    $b = (Post '/api/runs' @{ projectId = $pid2; stage = 'BOARD' }).data
    Gate $b.runNo 'board.assets' > $null; Gate $b.runNo 'board.confirm' > $null
    return $cmp.data.storyboardId
}

# 1. 评测基线：14 条全绿（POS/NEG + DEV/HOLDOUT）
$r1 = Post '/api/evals/runs' @{ suiteCode = 'manju-core'; split = 'ALL' }
Check '基线回归门 PASS' ($r1.data.verdict -eq 'PASS')
Check '14 条全过 passRate=1' ($r1.data.cases.Count -eq 14 -and $r1.data.passRate -eq 1)
Check 'HOLDOUT 齐全' (@($r1.data.cases | Where-Object { $_.split -eq 'HOLDOUT' }).Count -ge 4)
Check 'NA 走 mock judge 留分' (@($r1.data.cases | Where-Object { $_.mech_verdict -eq 'NA' -and $_.judge_score -ne $null }).Count -eq 2)
$rid1 = $r1.data.evalRunId

# 2. 二跑基线 diff 全 SAME
$r2 = Post '/api/evals/runs' @{ suiteCode = 'manju-core'; split = 'ALL' }
Check '二跑 PASS 且逐条 SAME' ($r2.data.verdict -eq 'PASS' -and @($r2.data.cases | Where-Object { $_.diff -eq 'SAME' }).Count -eq 14)

# 3. 知识注入：预览 + 块详情 + assembly_log 指纹一致
$pv = Post '/api/skills/assemble/preview' @{ taskType = 'storyboard' }
Check '预览置首 shot-one-action' ($pv.data.head -eq 'shot-one-action' -and $pv.data.promptFp -match '^[0-9a-f]{64}$')
$blk = Invoke-RestMethod "$base/api/skills/blocks/shot-one-action"
Check '块元数据来源/许可齐' ($blk.data.source -and $blk.data.license -and $blk.data.applies_to)
Check '块现读指纹与登记一致' ($blk.data.liveFp -eq $blk.data.content_fp -and $blk.data.stale -eq $false)
$pidA = (Post '/api/projects' @{ name = 'R6 装配审计'; topic = '青霄宗'; targetSec = 24 }).data.projectId
Chain $pidA > $null
$al = & 'D:\dev\sdk\python-3.14.6\python.exe' "$root\scripts\dbq.py" "SELECT prompt_fp FROM assembly_log WHERE task_type LIKE 'storyboard%' ORDER BY id DESC LIMIT 1"
Check 'assembly_log 指纹=预览指纹' ($al -eq $pv.data.promptFp)

# 4. 改一个 md 下次即生效（热生效 + stale 标记），还原后指纹回退
$md = "$root\skills\L1\shot-one-action.md"
$orig = Get-Content $md -Raw
Add-Content -Path $md -Value "`n- 新增：夜戏光源必须命名。" -Encoding utf8
$pv2 = Post '/api/skills/assemble/preview' @{ taskType = 'storyboard' }
$blk2 = Invoke-RestMethod "$base/api/skills/blocks/shot-one-action"
Check 'md 热生效指纹变化' ($pv2.data.promptFp -ne $pv.data.promptFp -and $blk2.data.stale -eq $true)
Set-Content -Path $md -Value $orig -Encoding utf8 -NoNewline
$pv3 = Post '/api/skills/assemble/preview' @{ taskType = 'storyboard' }
Check '还原后指纹回退' ($pv3.data.promptFp -eq $pv.data.promptFp)

# 5. 人为退步（置首规则优先级调低）→ 回归门 BLOCK + 退步清单
$orig2 = Get-Content $md -Raw
Set-Content -Path $md -Value ($orig2 -replace 'priority: 10', 'priority: 999') -Encoding utf8 -NoNewline
$r3 = Post '/api/evals/runs' @{ suiteCode = 'manju-core'; split = 'ALL'; baselineRunId = $rid1 }
Check '退步回归门 BLOCK' ($r3.data.verdict -eq 'BLOCK')
Check '退步清单定位装配用例' ($r3.data.regressions -contains 'ASSEMBLE-POS-STORYBOARD')
Set-Content -Path $md -Value $orig2 -Encoding utf8 -NoNewline
$r4 = Post '/api/evals/runs' @{ suiteCode = 'manju-core'; split = 'ALL'; baselineRunId = $rid1 }
Check '修复后回归门回 PASS' ($r4.data.verdict -eq 'PASS')

# 6. 崩溃三点位：kill 控制面后续跑不二次扣费（样片 33 只 settle 一次）
foreach ($point in @('before_submit', 'after_submit', 'before_ingest')) {
    $pid2 = (Post '/api/projects' @{ name = "R6 崩溃 $point"; topic = '青霄宗'; targetSec = 24; budgetCredit = 600 }).data.projectId
    Chain $pid2 > $null
    $runNo = $null
    try {
        $resp = Post '/api/runs' @{ projectId = $pid2; stage = 'MEDIA'; budgetCredit = 600; crashPoint = $point }
        $runNo = $resp.data.runNo
    } catch { }
    if (-not $runNo) {
        # 请求随进程死掉：从库里捞最新 MEDIA run
        $runNo = & 'D:\dev\sdk\python-3.14.6\python.exe' "$root\scripts\dbq.py" "SELECT run_no FROM wf_run WHERE stage='MEDIA' ORDER BY id DESC LIMIT 1"
    }
    Start-Sleep -Seconds 2
    StopPlane
    StartPlane
    $res = Post "/api/runs/$runNo/resume" @{}
    Check "崩溃 $point 续跑停样片门" ($res.data.status -eq 'WAITING_GATE')
    $q = GPost '/media/query' @{ runNo = $runNo; keys = @() }
    Check "崩溃 $point 账本仅 3 笔不重复" ($q.tasks.Count -eq 3)
    $est = Post "/api/runs/$runNo/media/estimate" @{}
    Check "崩溃 $point 实扣 33 预占归零" ($est.data.balance.actual -eq 33 -and $est.data.balance.reserved -eq 0)
    # 重复投递：resume 空转 + 重复 FULL 提交零新增
    Post "/api/runs/$runNo/resume" @{} > $null
    Gate $runNo 'media.sample' > $null
    $before = (Post "/api/runs/$runNo/media/estimate" @{}).data.balance.actual
    Post "/api/runs/$runNo/media/submit" @{ mode = 'FULL' } > $null
    $after = (Post "/api/runs/$runNo/media/estimate" @{}).data.balance.actual
    Check "崩溃 $point 重复提交零新增 ($before->$after)" ($before -eq $after)
}

if ($fail -eq 0) { "RESULT: ALL PASS"; exit 0 } else { "RESULT: $fail FAIL"; exit 1 }