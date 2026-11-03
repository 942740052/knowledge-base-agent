# P2 浏览器 E2E 一键执行（Windows PowerShell）
# 前置：后端 127.0.0.1:8000（在线库，不带 --reload）+ 前端 127.0.0.1:5173。
# 用法：.\tests\e2e\run_e2e.ps1
#      $env:E2E_BASE_URL='http://127.0.0.1:5173' 可覆盖入口。

$ErrorActionPreference = 'Stop'
$root = Resolve-Path "$PSScriptRoot\..\.."
$py = Join-Path $root '.venv\Scripts\python.exe'

if (-not $env:E2E_BASE_URL) { $env:E2E_BASE_URL = 'http://127.0.0.1:5173' }
$env:E2E_ARTIFACTS = Join-Path $PSScriptRoot 'artifacts'
New-Item -ItemType Directory -Force -Path $env:E2E_ARTIFACTS | Out-Null

Write-Host "E2E_BASE_URL=$env:E2E_BASE_URL"
Write-Host "E2E_ARTIFACTS=$env:E2E_ARTIFACTS"

& $py -m pytest $PSScriptRoot -v --junitxml="$env:E2E_ARTIFACTS\junit.xml" @args
exit $LASTEXITCODE
