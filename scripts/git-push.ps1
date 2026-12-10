# 推送 main：只探测用户 clash 内核是否已在运行，绝不代起/代杀 clash 任何进程。
# 用法: pwsh -File scripts/git-push.ps1   （内核没开时提示用户自行开启，不占用不接管）
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$git = 'C:\Program Files\Git\cmd\git.exe'
$proxyUp = (Test-NetConnection 127.0.0.1 -Port 7897 -WarningAction SilentlyContinue).TcpTestSucceeded
if (-not $proxyUp) {
  Write-Output 'SKIP  clash 内核未运行（7897 不通）。请在 Clash Verge 里自行开启后复跑本脚本；不代起内核。'
  exit 2
}
& $git -C $root -c http.proxy=http://127.0.0.1:7897 -c https.proxy=http://127.0.0.1:7897 push origin master:main
exit $LASTEXITCODE