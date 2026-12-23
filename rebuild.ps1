# 一键重建：数据 → 单文件应用
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
python scripts/build_data.py
if ($LASTEXITCODE -ne 0) { throw 'build_data.py failed' }
python scripts/build_app.py
if ($LASTEXITCODE -ne 0) { throw 'build_app.py failed' }
Write-Host 'Done. Open cet4-wordflow.html in a browser.' -ForegroundColor Green