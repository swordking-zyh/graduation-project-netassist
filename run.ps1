# 在项目根目录「毕业设计」下运行:  .\run.ps1
# 使用说明见 README.md
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\Activate.ps1")) {
    Write-Host "请先创建虚拟环境并安装依赖，详见 README.md「安装与启动」。"
    Write-Host "  python -m venv .venv"
    Write-Host "  .\.venv\Scripts\Activate.ps1"
    Write-Host "  pip install -r requirements.txt"
    exit 1
}
$env:PYTHONPATH = (Get-Location).Path
& .\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
