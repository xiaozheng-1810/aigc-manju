# 积分窗口收尾：余量经网关 AUDIO 真通道（TTS 1 积分/句）贪心花到 0，顺带端到端实测 AUDIO。
# 用法: pwsh -File scripts/real-spend-rest.ps1   （前置：即梦已授权；IMAGE/VIDEO 保持 mock 不扣费）
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$gw = 'http://127.0.0.1:8001'
function Bal { [int](dreamina-canvas auth account --format json | ConvertFrom-Json).data.availableCredits }
function Stop-Gw {
  $c = Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue
  if ($c) { Stop-Process -Id $c.OwningProcess -Force; Start-Sleep 2 }
}
function Start-Gw([string]$mode) {
  Stop-Gw
  $launcher = "$env:TEMP\gw-launch-$mode.ps1"
  $envline = if ($mode -eq 'audio-real') { '$env:HUANMU_PROVIDER_AUDIO="jimeng"; Remove-Item Env:HUANMU_PROVIDER_IMAGE,Env:HUANMU_PROVIDER_VIDEO -ErrorAction SilentlyContinue' } else { 'Remove-Item Env:HUANMU_PROVIDER_IMAGE,Env:HUANMU_PROVIDER_VIDEO,Env:HUANMU_PROVIDER_AUDIO -ErrorAction SilentlyContinue' }
  $text = @"
$envline
Set-Location '$root\media-gateway'
& '$env:USERPROFILE\.local\bin\uv.exe' run uvicorn media_gateway.app:app --port 8001 *> "`$env:TEMP\gw-$mode.log"
"@
  Set-Content $launcher -Value $text -Encoding UTF8
  Start-Process pwsh -ArgumentList '-NoProfile', '-File', $launcher -WindowStyle Hidden
  for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep 1
    try { $h = Invoke-RestMethod "$gw/health" -TimeoutSec 2; if ($h.ok) { return $h } } catch {}
  }
  throw "gateway 启动失败 mode=$mode"
}

$h = Start-Gw 'audio-real'
if ($h.providers.AUDIO -ne 'jimeng-audio') { throw "AUDIO 未切真：$($h.providers.AUDIO)" }
"INFO  AUDIO 真通道就绪，起始余额=$(Bal)"
$lines = @('令牌在此，谁敢上前。', '青霄宗弟子，听令行事。', '这一剑，为宗门而拔。', '山门之内，不容放肆。', '退下，莫要自误。', '今日之事，到此为止。', '剑在人在，剑亡人亡。', '明日辰时，山门集合。', '此令一出，莫敢不从。', '风起了，该回宗了。')
$i = 0
while ((Bal) -ge 1 -and $i -lt $lines.Count) {
  $run = 'R8AUD-' + (Get-Date -Format 'HHmmss')
  $body = @{ runNo = $run; mode = 'FULL'; shots = @(@{ shotNo = 1; durationSec = 4; sceneLabel = '山门石阶'; charsLabel = '白衣剑修持令牌'; dialogue = @{ speaker = '@CHR_沈青梧'; line = $lines[$i] } }); keys = @{ '1:IMAGE' = "$run-img"; '1:VIDEO' = "$run-vid"; '1:AUDIO' = "$run-aud" } } | ConvertTo-Json -Depth 5
  Invoke-RestMethod "$gw/media/submit" -Method Post -ContentType 'application/json' -Body $body > $null
  $aud = $null
  for ($k = 0; $k -lt 150; $k++) {
    Start-Sleep 2
    $q = Invoke-RestMethod "$gw/media/query" -Method Post -ContentType 'application/json' -Body (@{ runNo = $run } | ConvertTo-Json)
    $aud = $q.tasks | Where-Object { $_.channel -eq 'AUDIO' }
    if ($aud.status -in @('SUCCEEDED', 'FAILED')) { break }
  }
  if ($aud.status -ne 'SUCCEEDED') { throw "AUDIO 真渲染失败: $($aud | ConvertTo-Json -Compress)" }
  $wav = "$root\data\runs\$run\media\shot1.wav"
  if (-not (Test-Path $wav)) { throw "配音未落盘: $wav" }
  if ($aud.actualCredit -ne 1 -or $aud.jimengCredits -ne 1) { throw "积分口径不符: actual=$($aud.actualCredit) jimeng=$($aud.jimengCredits)" }
  "PASS  $run 真配音落盘（est=$($aud.estCredit) actual=$($aud.actualCredit) jimeng=$($aud.jimengCredits) 时长=$($aud.durationSec)s）"
  $i++
}
Start-Gw 'mock' > $null
"RESULT  收尾完成，剩余余额=$(Bal)"