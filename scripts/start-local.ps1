﻿# 本地一键启动（v1.35.0，纯本地进程，无容器）
#
# 职责：检查 .env 必需密钥 → 构建前端 dist → 启动后端 uvicorn；
#       前端 dist 由后端 SPAStaticFiles 直接托管（/api 与页面同源，无需反向代理）。
#
# 用法（PowerShell 5.1）：
#   .\scripts\start-local.ps1                 # 默认 8000：检查 → 构建 → 启动，前台等待健康检查后返回
#   .\scripts\start-local.ps1 -Port 8010      # 自定义端口
#   .\scripts\start-local.ps1 -SkipBuild      # 跳过前端构建（dist 已是最新）
#   .\scripts\start-local.ps1 -Stop           # 停止本脚本启动的服务
#   .\scripts\start-local.ps1 -Logs           # 查看最近日志（out + err）
#
# 日志：logs/local-server.out.log / logs/local-server.err.log
# PID： logs/local-server.pid
param(
    [int]$Port = 8000,
    [switch]$SkipBuild,
    [switch]$Stop,
    [switch]$Logs
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root ".venv\Scripts\python.exe"
$logDir = Join-Path $root "logs"
$pidFile = Join-Path $logDir "local-server.pid"
$outLog = Join-Path $logDir "local-server.out.log"
$errLog = Join-Path $logDir "local-server.err.log"
$baseUrl = "http://127.0.0.1:$Port"

function Get-RunningPid {
    if (-not (Test-Path $pidFile)) { return $null }
    $raw = Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $raw) { return $null }
    $procId = 0
    if (-not [int]::TryParse($raw.Trim(), [ref]$procId)) { return $null }
    $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
    if ($proc) { return $procId }
    return $null
}

function Stop-LocalServer {
    $procId = Get-RunningPid
    if (-not $procId) {
        Write-Host "未发现本脚本启动的服务（$pidFile 不存在或进程已退出）"
        if (Test-Path $pidFile) { Remove-Item $pidFile -Force }
        return
    }
    Stop-Process -Id $procId -Force
    Start-Sleep -Milliseconds 500
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
    Write-Host "已停止服务（PID $procId）"
}

function Show-Logs {
    if (-not (Test-Path $outLog) -and -not (Test-Path $errLog)) {
        Write-Host "暂无日志：$outLog"
        return
    }
    Write-Host "== $outLog（末 80 行）=="
    if (Test-Path $outLog) { Get-Content $outLog -Tail 80 }
    Write-Host "== $errLog（末 40 行）=="
    if (Test-Path $errLog) { Get-Content $errLog -Tail 40 }
}

if ($Stop) { Stop-LocalServer; exit 0 }
if ($Logs) { Show-Logs; exit 0 }

# 1. 前置检查：.env 必需密钥
$envFile = Join-Path $root ".env"
if (-not (Test-Path $envFile)) {
    throw "缺少 .env：请先 Copy-Item .env.example .env，并填入 DEEPSEEK_API_KEY / SILICONFLOW_API_KEY"
}
$envText = Get-Content $envFile -Raw
foreach ($key in @("DEEPSEEK_API_KEY", "SILICONFLOW_API_KEY")) {
    $m = [regex]::Match($envText, "(?m)^\s*$key\s*=\s*(.+?)\s*$")
    $val = if ($m.Success) { $m.Groups[1].Value.Trim().Trim('"').Trim("'") } else { "" }
    # .env 未写时允许使用系统环境变量（本项目实际部署即如此）
    if (-not $val -or $val -match "x{6,}") {
        $val = [Environment]::GetEnvironmentVariable($key)
    }
    if (-not $val -or $val -match "x{6,}") {
        throw ".env 或系统环境变量中 $key 未配置（或仍是模板占位值），请填入真实 Key 后重试"
    }
}
if (-not (Test-Path $py)) {
    throw "未找到项目 venv 解释器：$py（请先创建 .venv 并安装 requirements.txt）"
}

# 2. 已在运行则拒绝重复启动
$existing = Get-RunningPid
if ($existing) {
    throw "服务已在运行（PID $existing，日志 $outLog）。先执行 .\scripts\start-local.ps1 -Stop，或访问 $baseUrl"
}

# 3. 端口占用检查
$occupied = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($occupied) {
    throw "端口 $Port 已被占用（PID $($occupied[0].OwningProcess)），请用 -Port 换一个端口"
}

# 4. 构建前端 dist（退出码非 0 直接失败，不带着旧产物启动）
if (-not $SkipBuild) {
    Write-Host "== [1/3] 构建前端 dist =="
    Push-Location (Join-Path $root "frontend")
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "前端构建失败（npm run build 退出码 $LASTEXITCODE）" }
    } finally {
        Pop-Location
    }
    if (-not (Test-Path (Join-Path $root "frontend\dist\index.html"))) {
        throw "前端构建产物缺失：frontend\dist\index.html"
    }
} else {
    Write-Host "== [1/3] 跳过前端构建（-SkipBuild）=="
    if (-not (Test-Path (Join-Path $root "frontend\dist\index.html"))) {
        throw "frontend\dist\index.html 不存在，不能跳过构建"
    }
}

# 5. 启动后端（dist 由 src/api/app.py 的 SPAStaticFiles 托管）
Write-Host "== [2/3] 启动后端 uvicorn（127.0.0.1:$Port）=="
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$proc = Start-Process -FilePath $py `
    -ArgumentList @("-m", "uvicorn", "api.app:app", "--app-dir", "src", "--host", "127.0.0.1", "--port", "$Port") `
    -WorkingDirectory $root `
    -RedirectStandardOutput $outLog `
    -RedirectStandardError $errLog `
    -WindowStyle Hidden `
    -PassThru
Set-Content -Path $pidFile -Value $proc.Id -Encoding ASCII

# 6. 健康检查（最多 60s）
Write-Host "== [3/3] 等待 /api/health =="
$health = $null
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    if ($proc.HasExited) {
        Write-Host "---- stderr（末 40 行）----"
        if (Test-Path $errLog) { Get-Content $errLog -Tail 40 }
        throw "后端启动失败（退出码 $($proc.ExitCode)），详见 $errLog"
    }
    try {
        $health = Invoke-RestMethod -Uri "$baseUrl/api/health" -TimeoutSec 2
        break
    } catch {
        $health = $null
    }
}
if (-not $health) {
    Write-Host "---- stderr（末 40 行）----"
    if (Test-Path $errLog) { Get-Content $errLog -Tail 40 }
    throw "60s 内 /api/health 未就绪，详见 $errLog"
}

Write-Host ""
Write-Host "启动完成："
Write-Host "  首页      $baseUrl"
Write-Host "  健康检查  $baseUrl/api/health  → status=$($health.status) offline=$($health.offline)"
Write-Host "  API 文档  $baseUrl/docs"
Write-Host "  查看日志  .\scripts\start-local.ps1 -Logs"
Write-Host "  停止服务  .\scripts\start-local.ps1 -Stop"
Write-Host "  PID       $($proc.Id)（$pidFile）"
