# R8-T1 真实冒烟：即梦 IMAGE+VIDEO 真供应商 1 镜（赶积分窗口版）
# 用法: pwsh -File scripts/e2e-real-smoke.ps1   （需即梦已授权；VIDEO 10 积分/5s + IMAGE 3/张 + AUDIO 1/句 + 锚点 3 ≈ 17；非 VIP 锚点用 Lite 避 5006）
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$uv = "$env:USERPROFILE\.local\bin\uv.exe"
$gw = 'http://127.0.0.1:8001'
$pass = 0
function Assert($cond, $msg) { if ($cond) { $script:pass++; "PASS  $msg" } else { "FAIL  $msg"; exit 1 } }

function Stop-Gw {
  $c = Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue
  if ($c) { Stop-Process -Id $c.OwningProcess -Force; Start-Sleep 2 }
}
function Start-Gw([string]$mode) {
  Stop-Gw
  $launcher = "$env:TEMP\gw-launch-$mode.ps1"
  $envline = if ($mode -eq 'jimeng') { '$env:HUANMU_PROVIDER_IMAGE="jimeng"; $env:HUANMU_PROVIDER_VIDEO="jimeng"; $env:HUANMU_PROVIDER_AUDIO="jimeng"' } else { 'Remove-Item Env:HUANMU_PROVIDER_IMAGE,Env:HUANMU_PROVIDER_VIDEO,Env:HUANMU_PROVIDER_AUDIO -ErrorAction SilentlyContinue' }
  $text = @"
$envline
Set-Location '$root\media-gateway'
& '$uv' run uvicorn media_gateway.app:app --port 8001 *> "`$env:TEMP\gw-$mode.log"
"@
  Set-Content $launcher -Value $text -Encoding UTF8
  Start-Process pwsh -ArgumentList '-NoProfile', '-File', $launcher -WindowStyle Hidden
  for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep 1
    try { $h = Invoke-RestMethod "$gw/health" -TimeoutSec 2; if ($h.ok) { return $h } } catch {}
  }
  throw "gateway 启动失败 mode=$mode"
}

$h = Start-Gw 'jimeng'
Assert ($h.mode -eq 'real') "网关切 real：$($h.providers.IMAGE)/$($h.providers.VIDEO)/$($h.providers.AUDIO)"
$bal = (dreamina-canvas auth account --format json | ConvertFrom-Json).data.availableCredits
if ([int]$bal -lt 17) { "FAIL  积分余额 $bal < 17（图 3 + 视频 10 + 配音 1 + 锚点 3），先充值再跑；本次不提交不扣费"; exit 1 }

$run = 'R8REAL-' + (Get-Date -Format 'HHmmss')
$k1 = "$run-img"; $k2 = "$run-vid"; $k3 = "$run-aud"
$body = @{ runNo = $run; mode = 'FULL'; shots = @(@{ shotNo = 1; durationSec = 4; sceneLabel = '山门石阶'; charsLabel = '白衣剑修持令牌'; dialogue = @{ speaker = '@CHR_沈青梧'; line = '令牌在此，谁敢上前。' } }); keys = @{ '1:IMAGE' = $k1; '1:VIDEO' = $k2; '1:AUDIO' = $k3 } } | ConvertTo-Json -Depth 5
$s = Invoke-RestMethod "$gw/media/submit" -Method Post -ContentType 'application/json' -Body $body
Assert ($s.tasks.Count -eq 3) 'submit 落三笔 PENDING（IMAGE/VIDEO/AUDIO）'

$done = $null
for ($i = 0; $i -lt 150; $i++) {
  Start-Sleep 4
  $q = Invoke-RestMethod "$gw/media/query" -Method Post -ContentType 'application/json' -Body (@{ runNo = $run } | ConvertTo-Json)
  $done = $q.tasks | Where-Object { $_.status -in @('SUCCEEDED', 'FAILED') }
  if ($done.Count -eq 3) { break }
}
Assert ($done.Count -eq 3 -and @($done | Where-Object { $_.status -eq 'SUCCEEDED' }).Count -eq 3) '三笔真渲染 SUCCEEDED'
$img = $done | Where-Object { $_.channel -eq 'IMAGE' }; $vid = $done | Where-Object { $_.channel -eq 'VIDEO' }; $aud = $done | Where-Object { $_.channel -eq 'AUDIO' }
Assert ($vid.estCredit -eq 10 -and $vid.actualCredit -eq 10) "VIDEO 按时长计价 5s×2=10（1.0 Fast 下限 5s；est=$($vid.estCredit) actual=$($vid.actualCredit)）"
Assert ($img.estCredit -eq 3 -and $img.actualCredit -eq 3) 'IMAGE 按价表 3/张（Lite 非会员档）'
Assert ($vid.jimengCredits -eq 10) "即梦侧实扣快照=10（$($vid.jimengCredits)）"
$d = "$root\data\runs\$run\media"
Assert (Test-Path "$d\shot1.png") '真图落盘 shot1.png'
Assert (Test-Path "$d\shot1.mp4") '真片落盘 shot1.mp4'
Assert ($aud.estCredit -eq 1 -and $aud.actualCredit -eq 1) 'AUDIO TTS 1 积分/句'
Assert (Test-Path "$d\shot1.wav") '真配音落盘 shot1.wav'
$dur = & 'D:\dev\software\FFmpeg\ffprobe.exe' -v error -show_entries format=duration -of default=nw=1:nk=1 "$d\shot1.mp4"
Assert ([double]$dur -ge 4) "真片时长≥4s（$dur）"

# 免费出图第 2 次：真实角色锚点（供一致性校验吃真脸）
$proj = (dreamina-canvas canvas current --format json | ConvertFrom-Json).data.currentCanvas.canvas.projectId
$an = dreamina-canvas node create image --project-id $proj --mode t2i --model seedream_5.0_lite --ratio 3:4 --resolution 2K --count 1 --prompt '修仙漫剧角色设定图：白衣剑修青年正面立像，束发玉冠，白袍黑腰带，佩长剑，清冷气质，纯色背景，全身正面。' --title '真实锚点白衣剑修' --run --non-interactive --format json | ConvertFrom-Json
$aw = dreamina-canvas operation wait $an.data.submission.submitId --project-id $proj --format json | ConvertFrom-Json
$ares = $aw.data.resources[0].resourceId
dreamina-canvas resource download $ares --project-id $proj --output "$root\media-gateway\assets\faces\real_shenqingwu.jpg" --format json > $null
Assert (Test-Path "$root\media-gateway\assets\faces\real_shenqingwu.jpg") '真实锚点脸落盘'
$id = Invoke-RestMethod "$gw/media/identity" -Method Post -ContentType 'application/json' -Body (@{ runNo = $run; shotNo = 1; anchors = @('real_shenqingwu') } | ConvertTo-Json)
"INFO  真图一致性 verdict=$($id.verdict) cos=$($id.cos)（真锚点首跑，口径观察不硬断言）"

# 付费报价（只读）→ 回写价表（非 VIP 用 Lite，与网关兜底链终档一致）
$qn = dreamina-canvas node create image --project-id $proj --mode t2i --model seedream_5.0_lite --ratio 16:9 --resolution 2K --count 1 --prompt '询价草稿：山门远景。' --title '询价草稿' --non-interactive --format json | ConvertFrom-Json
$qq = dreamina-canvas node quote --node-id $qn.data.node.nodeId --project-id $proj --format json | ConvertFrom-Json
$paid = $qq.data.totalMaxCredits
"INFO  Seedream 5.0 Lite 2K 付费报价=$paid"
if ($paid -gt 0) { & 'D:\dev\sdk\python-3.14.6\python.exe' "$root\scripts\set-price.py" jimeng-image $paid }

Start-Gw 'mock' > $null
"RESULT: ALL PASS ($pass asserts)  runNo=$run"