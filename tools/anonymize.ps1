param(
    [Parameter(Mandatory=$true)][string]$In,
    [Parameter(Mandatory=$true)][string]$Out
)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$base = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $base "envs\vasc\Scripts\dicom-anonymizer.exe"

if (-not (Test-Path $exe)) {
    throw "未找到 dicom-anonymizer.exe: $exe"
}
if (-not (Test-Path $In)) {
    throw "输入目录不存在: $In"
}
New-Item -ItemType Directory -Force -Path $Out | Out-Null

Write-Host "正在匿名化 DICOM: $In -> $Out"
& $exe $In $Out
if ($LASTEXITCODE -ne 0) {
    throw "DICOM 匿名化失败 (exit $LASTEXITCODE)"
}
Write-Host "匿名化完成: $Out"
