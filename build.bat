@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo  Building AutoHotkey Localizer (single-file C# version)
echo ============================================================

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_single.ps1"
if errorlevel 1 (
    echo [ERROR] Build failed.
    pause
    exit /b 1
)

echo.
echo [DONE] Output folder:
echo   %~dp0dist\
echo.
pause