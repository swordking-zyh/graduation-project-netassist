@echo off
chcp 65001 >nul
title 重建 RAG 知识库
color 0B
cd /d "%~dp0"

echo.
echo  ┌──────────────────────────────────────────┐
echo  │  重建 RAG 知识库                         │
echo  │  将读取 data\knowledge\ 下所有 .md 文件  │
echo  └──────────────────────────────────────────┘
echo.

set PYTHONPATH=%cd%

echo  正在构建知识库...
python scripts\ingest_knowledge.py

if errorlevel 1 (
    echo.
    echo  [错误] 知识库构建失败，请检查 data\knowledge\ 目录下是否有 .md 文件
) else (
    echo.
    echo  知识库重建完成！重启服务后生效。
)

echo.
pause
