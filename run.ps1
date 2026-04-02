# Run from project root: .\run.ps1
# See README.md for setup.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$activate = Join-Path $PSScriptRoot ".venv\Scripts\Activate.ps1"
if (-not (Test-Path $activate)) {
    Write-Host "Virtual env missing. Create it first:"
    Write-Host "  python -m venv .venv"
    Write-Host "  .\.venv\Scripts\Activate.ps1"
    Write-Host "  pip install -r requirements.txt"
    exit 1
}

$env:PYTHONPATH = (Get-Location).Path
& $activate
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
