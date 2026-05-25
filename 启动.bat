@echo off
chcp 65001 >nul 2>&1
title NetAssist - Network Config Assistant
color 0A

cd /d "%~dp0"

echo.
echo  ===================================================
echo     NetAssist  -  Network Config Assistant
echo     LLM-Enhanced Network Automation System
echo  ===================================================
echo.

:: 1. Python
echo [1/5] Check Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo  [ERROR] Python not found. Install Python 3.10+
    pause
    exit /b 1
)
for /f "tokens=2 delims= " %%v in ('python --version 2^>^&1') do set PYVER=%%v
echo        Python %PYVER%  OK

:: 2. venv
echo [2/5] Check venv...
if not exist ".venv\Scripts\activate.bat" goto :CREATE_VENV
call .venv\Scripts\activate.bat
echo        venv ready  OK
goto :CHECK_ENV

:CREATE_VENV
echo        First run, creating venv ...
python -m venv .venv
if errorlevel 1 (
    echo  [ERROR] Failed to create venv
    pause
    exit /b 1
)
echo        Installing dependencies, please wait ...
call .venv\Scripts\activate.bat
pip install -r requirements.txt -q --disable-pip-version-check
if errorlevel 1 (
    echo  [ERROR] pip install failed
    pause
    exit /b 1
)
echo        Dependencies installed  OK

:CHECK_ENV
:: 3. .env
echo [3/5] Check .env...
if not exist ".env" (
    copy .env.example .env >nul
    echo.
    echo  First run - please fill in LLM_API_KEY in .env
    echo  Save and close Notepad to continue.
    echo.
    echo  Press any key to open .env ...
    pause >nul
    notepad .env
    echo  .env saved, continuing...
)

:: Check API Key
findstr /r "^LLM_API_KEY=..*" .env >nul 2>&1
if errorlevel 1 (
    echo  [WARN] LLM_API_KEY appears empty in .env
    echo  Press any key to open .env, or Enter to skip...
    pause >nul
    notepad .env
)
echo        .env  OK

:: 4. Knowledge base
echo [4/5] Check knowledge base...
if not exist "data\chroma_db" goto :BUILD_KB
echo        Knowledge base exists  OK
goto :START_SERVER

:BUILD_KB
echo        Building RAG knowledge base ...
set PYTHONPATH=%cd%
python scripts\ingest_knowledge.py
if errorlevel 1 (
    echo  [WARN] Knowledge base build failed, RAG will be empty
) else (
    echo        Knowledge base  OK
)

:START_SERVER
:: 5. Launch
echo [5/5] Starting server...
echo.
echo  ===================================================
echo     Server starting!
echo     URL:     http://127.0.0.1:8000
echo     Swagger: http://127.0.0.1:8000/docs
echo     Close this window to stop the server
echo  ===================================================
echo.

set PYTHONPATH=%cd%

start "" cmd /c "timeout /t 2 >nul && start http://127.0.0.1:8000"

uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

echo.
echo  Server stopped. Press any key to exit...
pause >nul
