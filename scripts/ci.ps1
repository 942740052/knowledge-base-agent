# 本地 CI 模拟（v1.28.0）
# 与 .github/workflows/ci.yml 同口径：后端 pytest + 前端 build。
# 用法：powershell -ExecutionPolicy Bypass -File scripts/ci.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "== [1/2] backend: pytest =="
$env:PYTHONIOENCODING = "utf-8"
$env:DEEPSEEK_API_KEY = ""
$env:SILICONFLOW_API_KEY = ""
& ".\.venv\Scripts\python.exe" -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "pytest failed ($LASTEXITCODE)" }

Write-Host "== [2/2] frontend: npm run build =="
Push-Location frontend
try {
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "frontend build failed ($LASTEXITCODE)" }
} finally {
    Pop-Location
}

Write-Host "== CI OK =="
