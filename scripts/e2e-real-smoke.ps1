# 默认只读预检。实际执行需要 -Execute 和明确批准的 -MaxCredits。
param([switch]$Execute, [int]$MaxCredits = 0)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$arguments = @("$PSScriptRoot/real_smoke.py", "--max-credits", $MaxCredits)
if ($Execute) { $arguments += "--execute" }
& "$root/media-gateway/.venv/Scripts/python.exe" @arguments
if ($LASTEXITCODE -ne 0) { throw "真实冒烟未通过，退出码 $LASTEXITCODE" }
