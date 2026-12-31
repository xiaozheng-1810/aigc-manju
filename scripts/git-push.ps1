# 推送 main：只探测用户代理是否已在运行，绝不代起/代杀 clash 任何进程。
# 用法: pwsh -File scripts/git-push.ps1   （代理没开时提示用户自行开启，不占用不接管）
# 端口优先级：7897（Clash Verge 默认）→ 系统代理 ProxyServer（用户换梯子时自动跟随，如 7892）。
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$git = 'C:\Program Files\Git\cmd\git.exe'
function Port-Up([int]$p) {
  (Test-NetConnection 127.0.0.1 -Port $p -WarningAction SilentlyContinue).TcpTestSucceeded
}
$port = 7897
if (-not (Port-Up $port)) {
  $sys = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue)
  if ($sys.ProxyEnable -eq 1 -and $sys.ProxyServer -match '^(?:http=)?(?:https?://)?([\w.\-]+):(\d+)') {
    $cand = [int]$Matches[2]
    if ((Port-Up $cand)) { $port = $cand }
  }
}
if (-not (Port-Up $port)) {
  Write-Output 'SKIP  代理未运行（7897 与系统代理端口都不通）。请自行开启梯子后复跑本脚本；不代起内核。'
  exit 2
}
Write-Output "INFO  经 127.0.0.1:$port 推送"
& $git -C $root -c http.proxy=http://127.0.0.1:$port -c https.proxy=http://127.0.0.1:$port push origin master:main
exit $LASTEXITCODE