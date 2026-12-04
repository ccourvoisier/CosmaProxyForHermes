@echo off
setlocal
cd /d "%~dp0" || exit /b 1

if not exist ".venv\Scripts\python.exe" (
    echo Create the Python environment and install dependencies as described in README.md.
    exit /b 1
)

".venv\Scripts\python.exe" -u "cosma_proxy.py"
exit /b %errorlevel%
