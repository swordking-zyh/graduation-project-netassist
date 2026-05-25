@echo off
chcp 65001 >nul
title 批量评测
color 0E
cd /d "%~dp0"

echo.
echo  ┌──────────────────────────────────────────────────────────────┐
echo  │  批量评测 — 使用 eval\dialog_cases.json                     │
echo  │  确保服务已在 http://127.0.0.1:8000 运行（先启动.bat启动）  │
echo  └──────────────────────────────────────────────────────────────┘
echo.

if not exist ".venv\Scripts\activate.bat" (
    echo  [错误] 虚拟环境不存在，请先运行「启动.bat」完成初始化
    pause & exit /b 1
)

call .venv\Scripts\activate.bat
set PYTHONPATH=%cd%

python scripts\run_eval.py

echo.
pause
