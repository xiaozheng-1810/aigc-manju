# 一键起后端：control-plane :8080（Java）+ media-gateway :8001（默认 mock，不烧积分）。
# 用法: pwsh -File scripts/start-backend.ps1 [-Restart]
#   不带参数：端口已在跑则复用（网关若残留 real 模式会自动回 mock，防误扣积分）
#   -Restart：强制重启两端口上的监听进程（只杀占这两个端口的进程，不碰其它）
# 就绪后附带探测真实样片账本（R8REAL-152628），供 /sample、/film 的真实样片区预览。
# 付费真链路仍待施工：充值后走 scripts/e2e-real-smoke.ps1，本脚本不切 real。
param([switch]$Restart)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$cp = 'http://127.0.0.1:8080'
$gw = 'http://127.0.0.1:8001'

function Port-Owner([int]$p) {
  (Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1).OwningProcess
}
function Wait-Http([string]$url, [int]$sec) {
  for ($i = 0; $i -lt [int]($sec / 2); $i++) {
    try { return (Invoke-RestMethod $url -TimeoutSec 2) } catch { Start-Sleep 2 }
  }
  throw "等待超时: $url（看日志排障）"
}
function Start-Hidden([string]$name, [string]$body) {
  $launcher = "$env:TEMP\start-$name.ps1"
  Set-Content $launcher -Value $body -Encoding UTF8
  Start-Process pwsh -ArgumentList '-NoProfile', '-File', $launcher -WindowStyle Hidden
}

# ---- control-plane :8080 ----
$o = Port-Owner 8080
if ($o -and -not $Restart) {
  "INFO  :8080 已在运行（PID $o），复用"
} else {
  if ($o) { Stop-Process -Id $o -Force; Start-Sleep 2 }
  Start-Hidden 'cp' @"
`$env:JAVA_HOME = 'D:\dev\sdk\jdk17'
Set-Location '$root\control-plane'
& 'D:\dev\sdk\apache-maven-3.9.4\bin\mvn.cmd' -s '$root\scripts\maven-settings.xml' spring-boot:run *> "`$env:TEMP\cp-live.log"
"@
  Wait-Http "$cp/api/flow/templates" 180 > $null
  "PASS  control-plane :8080 就绪（日志 $env:TEMP\cp-live.log）"
}

# ---- media-gateway :8001（mock）----
$mode = $null
try { $mode = (Invoke-RestMethod "$gw/health" -TimeoutSec 2).mode } catch {}
$o = Port-Owner 8001
if ($o -and -not $Restart -and $mode -eq 'mock') {
  "INFO  :8001 已在运行且为 mock，复用"
} else {
  if ($o) { Stop-Process -Id $o -Force; Start-Sleep 2 }
  Start-Hidden 'gw' @"
Remove-Item Env:HUANMU_PROVIDER_IMAGE,Env:HUANMU_PROVIDER_VIDEO,Env:HUANMU_PROVIDER_AUDIO,Env:HUANMU_PROVIDER_EDIT -ErrorAction SilentlyContinue
Set-Location '$root\media-gateway'
& '$env:USERPROFILE\.local\bin\uv.exe' run uvicorn media_gateway.app:app --port 8001 *> "`$env:TEMP\gw-mock.log"
"@
  $h = Wait-Http "$gw/health" 60
  if ($h.mode -ne 'mock') { throw "网关非 mock：$($h.mode)" }
  "PASS  media-gateway :8001 就绪 mode=mock（日志 $env:TEMP\gw-mock.log）"
}
"RESULT  后端就绪：$cp + $gw（mock，不烧积分）"
try {
  $rq = Invoke-RestMethod "$gw/media/query" -Method Post -ContentType 'application/json' -Body '{"runNo":"R8REAL-152628"}' -TimeoutSec 3
  "INFO  真实样片账本 R8REAL-152628：$(@($rq.tasks).Count) 条（前端 /sample、/film 真实样片区可预览）"
} catch { "WARN  真实样片账本读取失败（不影响 mock 链路）" }