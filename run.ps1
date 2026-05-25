#Requires -Version 5.1
<#
.SYNOPSIS
    NetAssist 一键启动脚本（PowerShell 版）
.DESCRIPTION
    自动完成：环境检查 → 虚拟环境创建 → 依赖安装 → .env 配置 → 知识库构建 → 启动服务 → 打开浏览器
    双击「启动.bat」效果相同，此脚本供 PowerShell 用户使用。
#>

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# ── 颜色输出工具 ──────────────────────────────────────────────────────
function Write-Step  { param($n,$msg) Write-Host "  [$n/5] $msg" -ForegroundColor Cyan }
function Write-OK    { param($msg)    Write-Host "         $msg  " -NoNewline; Write-Host "OK" -ForegroundColor Green }
function Write-Info  { param($msg)    Write-Host "         $msg" -ForegroundColor Gray }
function Write-Warn  { param($msg)    Write-Host "  [!] $msg" -ForegroundColor Yellow }
function Write-Err   { param($msg)    Write-Host "  [X] $msg" -ForegroundColor Red }
function Write-Box   {
    param([string[]]$lines)
    $width = ($lines | Measure-Object -Property Length -Maximum).Maximum + 4
    $border = "  " + "─" * $width
    Write-Host $border -ForegroundColor DarkGray
    foreach ($l in $lines) {
        $pad = " " * ($width - $l.Length - 2)
        Write-Host "  │ $l$pad │" -ForegroundColor DarkGray
    }
    Write-Host $border -ForegroundColor DarkGray
}

# ── Banner ────────────────────────────────────────────────────────────
Clear-Host
Write-Host ""
Write-Host "  ╔══════════════════════════════════════════════╗" -ForegroundColor Blue
Write-Host "  ║  NetAssist  网络配置智能助手                ║" -ForegroundColor Blue
Write-Host "  ║  大语言模型增强的网络自动化技术             ║" -ForegroundColor Blue
Write-Host "  ╚══════════════════════════════════════════════╝" -ForegroundColor Blue
Write-Host ""

# ── 1. 检查 Python ────────────────────────────────────────────────────
Write-Step 1 "检查 Python 环境"
try {
    $pyVer = (python --version 2>&1).ToString().Trim()
    Write-OK $pyVer
} catch {
    Write-Err "未找到 Python，请先安装 Python 3.10+"
    Write-Info "下载地址: https://www.python.org/downloads/"
    Read-Host "按 Enter 退出"
    exit 1
}

# ── 2. 虚拟环境 & 依赖 ────────────────────────────────────────────────
Write-Step 2 "检查虚拟环境与依赖"
$venvActivate = ".\.venv\Scripts\Activate.ps1"
$venvPython   = ".\.venv\Scripts\python.exe"

if (-not (Test-Path $venvPython)) {
    Write-Info "首次运行，创建虚拟环境..."
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) {
        Write-Err "创建虚拟环境失败"
        Read-Host "按 Enter 退出"
        exit 1
    }
    Write-Info "安装依赖包（首次约需 3-5 分钟，请耐心等待）..."
    & $venvActivate
    pip install -r requirements.txt -q --disable-pip-version-check
    if ($LASTEXITCODE -ne 0) {
        Write-Err "依赖安装失败，请检查网络连接"
        Read-Host "按 Enter 退出"
        exit 1
    }
    Write-OK "依赖安装完成"
} else {
    & $venvActivate
    Write-OK "虚拟环境已就绪"
}

# ── 3. 配置 .env ──────────────────────────────────────────────────────
Write-Step 3 "检查配置文件"
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host ""
    Write-Box @(
        "首次运行需要填写 API Key",
        "",
        "即将打开 .env 配置文件，请填写：",
        "  LLM_API_KEY=你的大模型API密钥",
        "",
        "保存并关闭记事本后程序将自动继续"
    )
    Write-Host ""
    Write-Host "  按任意键打开配置文件..." -ForegroundColor Yellow
    $null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
    Start-Process notepad ".env" -Wait
}

# 检查 API Key 是否已填写
$envContent = Get-Content ".env" -Raw
if ($envContent -match 'LLM_API_KEY\s*=\s*$' -or $envContent -match 'LLM_API_KEY\s*=\s*\r?\n') {
    Write-Warn "LLM_API_KEY 似乎为空，请在配置文件中填写"
    Write-Host "  按任意键打开配置文件（填写后保存关闭继续）..." -ForegroundColor Yellow
    $null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
    Start-Process notepad ".env" -Wait
}
Write-OK "配置文件就绪"

# ── 4. 知识库 ─────────────────────────────────────────────────────────
Write-Step 4 "检查 RAG 知识库"
$chromaPath = "data\chroma_db"
if (-not (Test-Path $chromaPath) -or (Get-ChildItem $chromaPath -ErrorAction SilentlyContinue | Measure-Object).Count -eq 0) {
    Write-Info "首次运行，正在构建知识库（Sentence-Transformers 首次加载可能较慢）..."
    $env:PYTHONPATH = (Get-Location).Path
    python scripts\ingest_knowledge.py
    if ($LASTEXITCODE -ne 0) {
        Write-Warn "知识库构建失败，系统仍可运行但 RAG 检索将为空"
    } else {
        Write-OK "知识库构建完成"
    }
} else {
    Write-OK "知识库已就绪"
}

# ── 5. 启动服务 ───────────────────────────────────────────────────────
Write-Step 5 "启动 Web 服务"
Write-Host ""
Write-Box @(
    "服务即将启动，浏览器将自动打开",
    "",
    "  主界面:  http://127.0.0.1:8000",
    "  API文档: http://127.0.0.1:8000/docs",
    "  健康检查: http://127.0.0.1:8000/api/health",
    "",
    "关闭此窗口即可停止服务"
)
Write-Host ""

$env:PYTHONPATH = (Get-Location).Path

# 2 秒后自动打开浏览器
Start-Job -ScriptBlock {
    Start-Sleep -Seconds 2
    Start-Process "http://127.0.0.1:8000"
} | Out-Null

uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
