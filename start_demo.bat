@echo off
cd /d "%~dp0"
if not exist "frontend-vue\dist\index.html" (
    pushd frontend-vue
    call npm.cmd run build
    if errorlevel 1 exit /b 1
    popd
)
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" start_demo.py
) else (
    python start_demo.py
)
pause
