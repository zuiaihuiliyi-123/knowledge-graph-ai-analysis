@echo off
chcp 65001 >nul
cd /d "%~dp0.."

rem 对外演示一键启动（后端单端口 + Cloudflare 隧道）
rem 实际逻辑在 scripts\start_public_demo.ps1；本文件只负责双击入口。

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_public_demo.ps1" %*
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" echo [脚本退出码 %RC%] 请查看上方错误信息。
pause
exit /b %RC%