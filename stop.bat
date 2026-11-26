@echo off
chcp 65001 >nul
echo ========================================
echo  Menghentikan Threads Local Social Listening
echo ========================================
echo.

echo Menghentikan proses backend (uvicorn)...
taskkill /f /im uvicorn.exe >nul 2>&1
taskkill /f /im python.exe >nul 2>&1

echo Menghentikan proses frontend (vite / node)...
taskkill /f /im node.exe >nul 2>&1

echo.
echo Proses selesai dihentikan.
pause
