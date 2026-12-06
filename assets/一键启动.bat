@echo off
chcp 65001 >nul
title 千图拼一帧：把 2026 拼成你 - 本地启动器
cd /d "%~dp0"

echo 正在启动《千图拼一帧：把 2026 拼成你》...
echo.

python -c "import sys; assert sys.version_info[0]>=3" >nul 2>&1
if %errorlevel%==0 (
    python "%~dp0server.py"
    goto :end
)

py -3 -c "import sys; assert sys.version_info[0]>=3" >nul 2>&1
if %errorlevel%==0 (
    py -3 "%~dp0server.py"
    goto :end
)

echo 未检测到 Python，正在使用 Windows 内置 PowerShell 启动本地服务...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0server.ps1"

:end
pause
