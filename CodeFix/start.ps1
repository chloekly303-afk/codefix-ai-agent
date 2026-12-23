# CodeFix 一键启动（Windows PowerShell）
# 用法：双击 start.bat，或在终端执行  powershell -ExecutionPolicy Bypass -File .\start.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

Write-Host ""
Write-Host "  CodeFix · AI 代码诊断智能体" -ForegroundColor Cyan
Write-Host "  支付宝 PAYATHON 2026 · Skill Pay" -ForegroundColor DarkGray
Write-Host ""

$venvPython = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "[1/4] 未检测到虚拟环境，正在创建..." -ForegroundColor Yellow
    python -m venv (Join-Path $root ".venv")
    $venvPython = Join-Path $root ".venv\Scripts\python.exe"
    & $venvPython -m pip install --upgrade pip
}

& $venvPython -c "import fastapi, uvicorn, httpx" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[2/4] 安装后端依赖..." -ForegroundColor Yellow
    & $venvPython -m pip install -r (Join-Path $root "backend\requirements.txt")
} else {
    Write-Host "[2/4] 后端依赖已就绪"
}

$frontend = Join-Path $root "frontend"
if (-not (Test-Path (Join-Path $frontend "node_modules"))) {
    Write-Host "[3/4] 安装前端依赖..." -ForegroundColor Yellow
    Push-Location $frontend
    npm install
    Pop-Location
}
Write-Host "[3/4] 构建前端..." -ForegroundColor Yellow
Push-Location $frontend
npm run build
Pop-Location

$health = $null
try {
    $health = Invoke-RestMethod "http://127.0.0.1:8000/api/health" -TimeoutSec 2
} catch {
    $health = $null
}
if ($health) {
    Write-Host ""
    Write-Host "服务已在运行：http://127.0.0.1:8000" -ForegroundColor Green
    Start-Process "http://127.0.0.1:8000"
    exit 0
}

Write-Host "[4/4] 启动服务：http://127.0.0.1:8000" -ForegroundColor Green
Write-Host "      按 Ctrl + C 停止服务" -ForegroundColor DarkGray
Write-Host ""
Start-Process "http://127.0.0.1:8000"
Set-Location (Join-Path $root "backend")
& $venvPython main.py
