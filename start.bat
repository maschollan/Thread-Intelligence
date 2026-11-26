@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================
echo  Threads Local Social Listening
echo  Phase 1 - Project Foundation
echo ========================================
echo.

REM Check Python
echo [1/6] Memeriksa Python...
where python >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python tidak ditemukan. Silakan instal Python 3.12+.
    pause
    exit /b 1
)
echo    Python ditemukan.

REM Check Node.js
echo [2/6] Memeriksa Node.js...
where node >nul 2>&1
if errorlevel 1 (
    echo ERROR: Node.js tidak ditemukan. Silakan instal Node.js.
    pause
    exit /b 1
)
echo    Node.js ditemukan.

REM Create directories
if not exist "data\database" mkdir data\database
if not exist "logs" mkdir logs

REM Backend setup
echo [3/6] Menyiapkan backend (Python venv + dependencies)...
cd backend
if not exist ".venv" (
    python -m venv .venv
)
.venv\Scripts\activate.bat
if errorlevel 1 (
    echo ERROR: Gagal mengaktifkan virtual environment.
    pause
    exit /b 1
)
pip install -q --upgrade pip
pip install -q -r requirements.txt
if errorlevel 1 (
    echo ERROR: Gagal menginstal dependensi backend.
    pause
    exit /b 1
)
echo    Dependensi backend siap.

REM Database migration
echo [4/6] Memeriksa migrasi database (Alembic)...
alembic upgrade head >nul 2>&1
if errorlevel 1 (
    echo   Peringatan: alembic upgrade head gagal (mungkin belum ada migration). Melanjutkan...
)
echo    Database siap.

REM Start FastAPI backend
echo [5/6] Memulai FastAPI (http://localhost:8000)...
start "ThreadsBackend" /b .venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
cd ..

REM Wait briefly for backend to be ready
timeout /t 4 >nul

REM Frontend setup
echo [6/6] Menyiapkan dan memulai frontend Vue (http://localhost:5173)...
cd frontend
if not exist "node_modules" (
    npm install
)
if errorlevel 1 (
    echo ERROR: Gagal menginstal dependensi frontend.
    pause
    exit /b 1
)
start "ThreadsFrontend" /b npm run dev
cd ..

echo.
echo ========================================
echo  APLIKASI BERJALAN
echo  - Backend (FastAPI):  http://127.0.0.1:8000
echo  - API Docs:           http://127.0.0.1:8000/docs
echo  - Frontend (Vue):     http://localhost:5173
echo  - Health Check:       http://127.0.0.1:8000/health
echo ========================================
echo.
echo Ketik "stop.bat" untuk menghentikan aplikasi.
pause
