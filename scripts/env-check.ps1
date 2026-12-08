# 环境自检：逐项验证工具链，输出 PASS/FAIL；全部 PASS 退出码 0
# 用法：pwsh -File scripts/env-check.ps1
$ErrorActionPreference = 'SilentlyContinue'
$checks = @(
  @{ Name='java';   Cmd='D:\dev\sdk\jdk17\bin\java.exe';             Args=@('-version') },
  @{ Name='mvn';    Cmd='D:\dev\sdk\apache-maven-3.9.4\bin\mvn.cmd'; Args=@('-version') },
  @{ Name='git';    Cmd='C:\Program Files\Git\cmd\git.exe';          Args=@('--version') },
  @{ Name='python'; Cmd='D:\dev\sdk\python-3.14.6\python.exe';       Args=@('--version') },
  @{ Name='uv';     Cmd="$env:USERPROFILE\.local\bin\uv.exe";        Args=@('--version') },
  @{ Name='node';   Cmd='node';                                      Args=@('--version') },
  @{ Name='ffmpeg'; Cmd='D:\dev\software\FFmpeg\ffmpeg.exe';         Args=@('-version') },
  @{ Name='ffprobe';Cmd='D:\dev\software\FFmpeg\ffprobe.exe';        Args=@('-version') }
)
$fail = 0
foreach ($c in $checks) {
  # 先确认命令真实存在，再执行；不信任残留 $LASTEXITCODE
  $resolved = if (Test-Path -LiteralPath $c.Cmd) { $c.Cmd } else { (Get-Command $c.Cmd -ErrorAction SilentlyContinue).Source }
  if (-not $resolved) {
    "FAIL  {0,-8} 未找到: {1}" -f $c.Name, $c.Cmd
    $fail++
    continue
  }
  $out = & $resolved @($c.Args) 2>&1 | Select-Object -First 1
  $ok = $?
  if ($ok -and $out) {
    "PASS  {0,-8} {1}" -f $c.Name, $out
  } else {
    "FAIL  {0,-8} 存在但执行异常: {1}" -f $c.Name, $resolved
    $fail++
  }
}
$env:JAVA_HOME = 'D:\dev\sdk\jdk17'
"INFO  JAVA_HOME=$env:JAVA_HOME"
if ($fail -eq 0) { "RESULT: ALL PASS"; exit 0 } else { "RESULT: $fail FAIL"; exit 1 }