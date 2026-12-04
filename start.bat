@echo off
chcp 65001 >nul
set "PROJECT_ROOT=%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%PROJECT_ROOT%start_project.ps1"
if errorlevel 1 pause
exit /b %errorlevel%
