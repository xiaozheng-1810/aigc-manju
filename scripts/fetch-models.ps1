# R4 视觉模型下载（data/models/ 被 gitignore，本脚本可复现）
# 用法：pwsh -File scripts/fetch-models.ps1 [-Proxy http://127.0.0.1:7897]
param([string]$Proxy = 'http://127.0.0.1:7897')
$ErrorActionPreference = 'Stop'
$dst = Join-Path $PSScriptRoot '..\data\models'
New-Item -ItemType Directory -Force -Path $dst | Out-Null
$models = @(
  @{ name = 'face_detection_yunet_2023mar.onnx'; url = 'https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx' },
  @{ name = 'face_recognition_sface_2021dec.onnx'; url = 'https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx' }
)
foreach ($m in $models) {
  $out = Join-Path $dst $m.name
  if ((Test-Path $out) -and (Get-Item $out).Length -gt 100000) { "SKIP $($m.name)"; continue }
  if ($Proxy) { Invoke-RestMethod -Proxy $Proxy -Uri $m.url -OutFile $out -TimeoutSec 300 }
  else { Invoke-RestMethod -Uri $m.url -OutFile $out -TimeoutSec 300 }
  "OK   $($m.name) $((Get-Item $out).Length) bytes"
}
# 人脸样本（media-gateway/assets/faces/，已入库）来源备忘：
#   chr_shenqingwu.jpg = opencv/opencv samples/data/lena.jpg
#   chr_zhaoheng.png   = ageitgey/face_recognition examples/alex-lacamoire.png
#   chr_zhanglao.png   = ageitgey/face_recognition examples/lin-manuel-miranda.png