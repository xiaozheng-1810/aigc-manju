# 一键起前端：studio-web Vite dev :5173（/api→8080、/gw→8001 代理，需后端先起）。
# 用法: pwsh -File scripts/start-frontend.ps1 [-Restart] [-Open]
#   缺 node_modules 自动 npm install（.npmrc 已指 npmmirror）；端口已在跑则复用。
#   -Open：就绪后自动开浏览器；就绪自检含 /api 与 /gw 两条代理（mock/real 徽章同源）。
param([switch]$Restart, [switch]$Open)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$web = "$root\studio-web"
$url = 'http://localhost:5173'

if (-not (Test-Path "$web\node_modules")) {
  "INFO  安装前端依赖（npmmirror）…"
  Push-Location $web; npm install --no-audit --no-fund 2>&1 | Select-Object -Last 2; Pop-Location
}
$o = (Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1).OwningProcess
if ($o -and -not $Restart) {
  "INFO  :5173 已在运行（PID $o），复用"
} else {
  if ($o) { Stop-Process -Id $o -Force; Start-Sleep 2 }
  $launcher = "$env:TEMP\start-studio.ps1"
  Set-Content $launcher -Value @"
Set-Location '$web'
npm run dev *> "`$env:TEMP\studio-dev.log"
"@ -Encoding UTF8
  Start-Process pwsh -ArgumentList '-NoProfile', '-File', $launcher -WindowStyle Hidden
  $up = $false
  for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep 2
    try { $r = Invoke-WebRequest $url -TimeoutSec 2 -UseBasicParsing; if ($r.StatusCode -eq 200) { $up = $true; break } } catch {}
  }
  if (-not $up) { throw "Vite 启动超时，看 $env:TEMP\studio-dev.log" }
  "PASS  studio-web :5173 就绪（日志 $env:TEMP\studio-dev.log）"
}
try {
  Invoke-RestMethod "$url/api/flow/templates" -TimeoutSec 3 > $null
  "PASS  vite 代理 /api → :8080 通"
} catch { "WARN  代理不通：后端没起？先跑 pwsh -File scripts/start-backend.ps1" }
try {
  $g = Invoke-RestMethod "$url/gw/health" -TimeoutSec 3
  "PASS  vite 代理 /gw → :8001 通 mode=$($g.mode)"
} catch { "WARN  /gw 代理不通：网关没起？先跑 pwsh -File scripts/start-backend.ps1" }
if ($Open) { Start-Process $url }
"RESULT  前端就绪：$url（17 路由；真 API 需后端在跑）"