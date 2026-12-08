# R2 端到端：四阶段全链路 -> 真实成片 film.mp4 + 预算账本闭环
# 前置：control-plane :8080 + media-gateway :8001 均在运行
# 用法：pwsh -File scripts/e2e-r2-smoke.ps1
$ErrorActionPreference = 'Stop'
$base = 'http://localhost:8080'
$fail = 0
function Check($name, $cond) { if ($cond) { "PASS  $name" } else { "FAIL  $name"; $script:fail++ } }
function Post($path, $obj) { Invoke-RestMethod -Method Post -Uri "$base$path" -ContentType 'application/json; charset=utf-8' -Body ($obj | ConvertTo-Json -Depth 8) }
function Gate($runNo, $stepKey) { Post "/api/runs/$runNo/gates/$stepKey/decision" @{ decision = 'APPROVE' } }

# 1. 演示项目（24s = 3 镜 × 8s，R2 简化时长分配）
$proj = Post '/api/projects' @{ name = 'R2 演示 · 青霄宗'; topic = '外门弟子沈青梧受辱后觉醒上古剑脉，宗门大比夺回玄铁令'; genre = '修仙'; targetSec = 24; budgetCredit = 600 }
$pid2 = $proj.data.projectId
Check '创建演示项目' ($proj.code -eq 0)

# 2. MARKET
$r1 = (Post '/api/runs' @{ projectId = $pid2; stage = 'MARKET'; budgetCredit = 600 }).data
Check 'MARKET 停在报告门' ($r1.status -eq 'WAITING_GATE')
Gate $r1.runNo 'market.report' > $null

# 3. STORY
$r2 = (Post '/api/runs' @{ projectId = $pid2; stage = 'STORY'; budgetCredit = 600 }).data
Check 'STORY 停在大纲门' ($r2.status -eq 'WAITING_GATE')
Gate $r2.runNo 'story.outline' > $null
Gate $r2.runNo 'story.script' > $null

# 4. BOARD（编译 3 镜 + 最小判据 + 资产清单）
$r3 = (Post '/api/runs' @{ projectId = $pid2; stage = 'BOARD'; budgetCredit = 600 }).data
Check 'BOARD 停在资产门' ($r3.status -eq 'WAITING_GATE')
$judge = Invoke-RestMethod "$base/api/runs/$($r3.runNo)/timeline"
Check 'BOARD 无 INSUFFICIENT（判据通过）' (-not (($judge.data.events | ForEach-Object type) -contains 'INSUFFICIENT'))
Gate $r3.runNo 'board.assets' > $null
Gate $r3.runNo 'board.confirm' > $null

# 5. MEDIA（预估 -> 样片门 -> 全量 -> 剪辑门 -> 对账 -> 终门）
$r4 = (Post '/api/runs' @{ projectId = $pid2; stage = 'MEDIA'; budgetCredit = 600 }).data
Check 'MEDIA 停在样片门' ($r4.status -eq 'WAITING_GATE')
Gate $r4.runNo 'media.sample' > $null
$mid = Invoke-RestMethod "$base/api/runs/$($r4.runNo)"
Check '全量后停在剪辑门' ($mid.data.status -eq 'WAITING_GATE')
Gate $r4.runNo 'media.edit' > $null
Gate $r4.runNo 'media.final' > $null
$done = Invoke-RestMethod "$base/api/runs/$($r4.runNo)"
Check 'MEDIA 终态 SUCCEEDED' ($done.data.status -eq 'SUCCEEDED')

# 6. 成片验证
$film = "D:\dev\ideaWork\aigc-manju\data\runs\$($r4.runNo)\media\film.mp4"
Check '成片文件存在' (Test-Path $film)
$dur = & 'D:\dev\software\FFmpeg\ffprobe.exe' -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 $film
Check "成片时长≈24s (实际 $dur)" ([math]::Abs([double]$dur - 24) -lt 1.0)
$size = (Get-Item $film).Length
Check "成片非空 ($size bytes)" ($size -gt 10000)

# 7. 账本闭环：3 镜 × (12 图 + 19 视频) + 2 句音频 × 2 = 97（R5 起 AUDIO 入账）
$rec = Invoke-RestMethod "$base/api/runs/$($r4.runNo)/reconcile"
Check '对账 est=97' ($rec.data.estTotal -eq 97)
Check '对账 actual=97' ($rec.data.actualTotal -eq 97)
Check '对账 diff=0' ($rec.data.diff -eq 0)
$tl = Invoke-RestMethod "$base/api/runs/$($r4.runNo)/timeline"
Check 'spentCredit=97' ($tl.data.spentCredit -eq 97)

# 8. 预算刹车：budgetCredit=10 跑 MEDIA（样片需 31）-> BRAKED
$r5 = (Post '/api/runs' @{ projectId = $pid2; stage = 'MEDIA'; budgetCredit = 10 }).data
Check '低预算 MEDIA 失败（硬刹车）' ($r5.status -eq 'FAILED')

if ($fail -eq 0) { "RESULT: ALL PASS  成片: $film"; exit 0 } else { "RESULT: $fail FAIL"; exit 1 }