# NetAssist 毕业设计 — 首次推送到远程 Git 仓库
# 用法：
#   1. 在 GitHub / Gitee 创建空仓库（不要勾选 README）
#   2. 修改下方 $RemoteUrl
#   3. 在项目根目录执行: powershell -ExecutionPolicy Bypass -File scripts\git_push.ps1

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $ProjectRoot

$RemoteUrl = "https://github.com/swordking-zyh/graduation-project-netassist.git"

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "未检测到 Git。请先安装: https://git-scm.com/download/win" -ForegroundColor Red
    exit 1
}

if (Test-Path ".env") {
    $tracked = git ls-files --error-unmatch ".env" 2>$null
    if ($tracked) {
        Write-Host "警告: .env 已被 Git 跟踪，将尝试取消跟踪（不会删除本地文件）" -ForegroundColor Yellow
        git rm --cached .env
    }
}

Write-Host ">>> git status" -ForegroundColor Cyan
git status

Write-Host "`n>>> 添加并提交变更" -ForegroundColor Cyan
git add -A
$pending = git diff --cached --name-only
if ($pending) {
    git commit -m "chore: 完善 .gitignore，排除构建产物与本地模型缓存"
} else {
    Write-Host "无新变更需要提交" -ForegroundColor Green
}

if (-not (git remote get-url origin 2>$null)) {
    Write-Host "`n>>> 添加远程 origin: $RemoteUrl" -ForegroundColor Cyan
    git remote add origin $RemoteUrl
} else {
  $current = git remote get-url origin
  Write-Host "远程 origin 已存在: $current" -ForegroundColor Yellow
}

Write-Host "`n>>> 推送到 origin master" -ForegroundColor Cyan
git push -u origin master

Write-Host "`n完成。" -ForegroundColor Green
