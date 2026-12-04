param(
    [switch]$InstallDeps
)

$ErrorActionPreference = 'Stop'

$projectRoot = $PSScriptRoot
$backendDir = Join-Path $projectRoot 'backend'
$frontendDir = Join-Path $projectRoot 'frontend'
$pidDir = Join-Path $projectRoot 'logs\pids'
$logDir = Join-Path $projectRoot 'logs'
$backendPidFile = Join-Path $pidDir 'backend.pid'
$frontendPidFile = Join-Path $pidDir 'frontend.pid'
$backendStdoutLog = Join-Path $logDir 'backend.log'
$backendStderrLog = Join-Path $logDir 'backend-error.log'
$frontendStdoutLog = Join-Path $logDir 'frontend.log'
$frontendStderrLog = Join-Path $logDir 'frontend-error.log'

New-Item -ItemType Directory -Force -Path (Join-Path $projectRoot 'data\database'), $pidDir, $logDir | Out-Null

function Invoke-CheckedCommand {
    param([string]$FilePath, [string[]]$Arguments, [string]$WorkingDirectory)

    Push-Location $WorkingDirectory
    try {
        & $FilePath @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "Command gagal (exit code $LASTEXITCODE): $FilePath $($Arguments -join ' ')"
        }
    }
    finally {
        Pop-Location
    }
}

function Get-RunningPid {
    param([string]$PidFile)

    if (-not (Test-Path $PidFile)) { return $null }
    $rawPid = (Get-Content $PidFile -Raw).Trim()
    $parsedPid = 0
    if ([int]::TryParse($rawPid, [ref]$parsedPid) -and (Get-Process -Id $parsedPid -ErrorAction SilentlyContinue)) {
        return $parsedPid
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
    return $null
}

function Get-PortOwnerPid {
    param([int]$Port)

    $connection = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($connection) { return [int]$connection.OwningProcess }
    return $null
}

function Stop-ProcessTree {
    param([int]$ProcessId, [string]$PidFile)

    if (-not $ProcessId) { return }
    if (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue) {
        & taskkill.exe /PID $ProcessId /T /F | Out-Null
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}

$backendPid = $null
$frontendPid = $null
$backendStartedHere = $false
$frontendStartedHere = $false
$exitCode = 0

try {
    Write-Host '[1/6] Memeriksa Conda dan environment threads-env...'
    $condaCommand = Get-Command conda -ErrorAction Stop
    $conda = $condaCommand.Source
    if (-not $conda) { $conda = $condaCommand.Definition }
    & $conda env list | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Conda tidak dapat dijalankan.' }
    & $conda run -n threads-env python -c 'import sys; print(sys.executable)' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Environment Conda 'threads-env' tidak ditemukan atau Python tidak tersedia." }
    $pythonOutput = @(& $conda run --no-capture-output -n threads-env python -c 'import sys; print(sys.executable)')
    if ($LASTEXITCODE -ne 0) { throw "Tidak dapat membaca lokasi Python dari environment 'threads-env'." }
    $pythonLine = $pythonOutput | Where-Object { $_ -match '^[A-Za-z]:\\.*python\.exe$' } | Select-Object -Last 1
    if (-not $pythonLine) { throw 'Tidak dapat menemukan path python.exe dari environment threads-env.' }
    $pythonPath = $pythonLine.Trim()
    if (-not (Test-Path $pythonPath)) { throw "Interpreter Python environment tidak ditemukan: $pythonPath" }
    Write-Host "   Python: $pythonPath"

    Write-Host '[2/6] Memeriksa Node.js dan dependensi frontend...'
    $nodeCommand = Get-Command node.exe -ErrorAction Stop
    $nodePath = $nodeCommand.Source
    $npmCommand = Get-Command npm.cmd -ErrorAction Stop
    if (-not (Test-Path (Join-Path $frontendDir 'node_modules\vite\bin\vite.js'))) {
        Invoke-CheckedCommand -FilePath $npmCommand.Source -Arguments @('install') -WorkingDirectory $frontendDir
    }

    Write-Host '[3/6] Menyiapkan dependensi backend...'
    if ($InstallDeps) {
        Write-Host '   -InstallDeps aktif: memasang ulang requirements...'
        Invoke-CheckedCommand -FilePath $pythonPath -Arguments @('-m', 'pip', 'install', '-r', 'requirements.txt') -WorkingDirectory $backendDir
    }
    else {
        & $pythonPath -c 'import fastapi, uvicorn, alembic, sqlalchemy, pydantic_settings, apscheduler, sklearn, cryptography, httpx, networkx, Sastrawi, pytz, multipart'
        if ($LASTEXITCODE -ne 0) {
            Write-Host '   Ada dependency yang belum terpasang; menjalankan pip install...'
            Invoke-CheckedCommand -FilePath $pythonPath -Arguments @('-m', 'pip', 'install', '-r', 'requirements.txt') -WorkingDirectory $backendDir
        }
        else {
            Write-Host '   Dependency backend sudah tersedia.'
        }
    }

    Write-Host '[4/6] Menjalankan migrasi database Alembic...'
    Push-Location $backendDir
    try {
        $databaseLine = @(& $pythonPath -c 'from app.core.config import settings; print(settings.DATABASE_URL)')
        if ($LASTEXITCODE -ne 0) { throw 'Tidak dapat membaca konfigurasi database.' }
        $databaseUrl = ($databaseLine | Select-Object -Last 1).Trim()
        Write-Host "   Database: $databaseUrl"
    }
    finally {
        Pop-Location
    }

    Invoke-CheckedCommand -FilePath $pythonPath -Arguments @('-m', 'alembic', '-c', 'migrations/alembic.ini', 'upgrade', 'head') -WorkingDirectory $backendDir
    Invoke-CheckedCommand -FilePath $pythonPath -Arguments @('-m', 'app.database.seed') -WorkingDirectory $backendDir

    Write-Host '[5/6] Memulai FastAPI...'
    $backendPid = Get-RunningPid -PidFile $backendPidFile
    if ($backendPid) {
        Write-Host "   FastAPI sudah berjalan (PID $backendPid)."
    }
    else {
        $portOwner = Get-PortOwnerPid -Port 8000
        if ($portOwner) {
            throw "Port 8000 sudah dipakai proses lain (PID $portOwner). Hentikan proses tersebut atau ubah port."
        }
        & (Join-Path $projectRoot 'backend\start_backend.ps1') -PythonPath $pythonPath -WorkingDirectory $backendDir -Port 8000 -PidFile $backendPidFile -StdoutLog $backendStdoutLog -StderrLog $backendStderrLog
        $backendStartedHere = $true
        $backendPid = Get-RunningPid -PidFile $backendPidFile
        if (-not $backendPid) { throw "Proses FastAPI tidak aktif. Periksa $backendStderrLog" }
        Write-Host "   FastAPI PID: $backendPid"
    }

    Write-Host '   Menunggu FastAPI siap...'
    $backendReady = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if (-not (Get-Process -Id $backendPid -ErrorAction SilentlyContinue)) { break }
        try {
            $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health' -TimeoutSec 2
            if ($health.schema_version -and $health.schema_version -ne 'unknown') {
                $backendReady = $true
                break
            }
        }
        catch { Start-Sleep -Seconds 1 }
    }
    if (-not $backendReady) { throw "FastAPI tidak siap atau schema database tidak terbaca di http://127.0.0.1:8000/health. Periksa $backendStderrLog" }

    Write-Host '[6/6] Memulai frontend Vite...'
    $frontendPid = Get-RunningPid -PidFile $frontendPidFile
    if ($frontendPid) {
        Write-Host "   Frontend sudah berjalan (PID $frontendPid)."
    }
    else {
        $portOwner = Get-PortOwnerPid -Port 5173
        if ($portOwner) {
            throw "Port 5173 sudah dipakai proses lain (PID $portOwner). Hentikan proses tersebut atau ubah port."
        }
        & (Join-Path $projectRoot 'frontend\start_frontend.ps1') -NodePath $nodePath -WorkingDirectory $frontendDir -Port 5173 -PidFile $frontendPidFile -ViteEntry (Join-Path $frontendDir 'node_modules\vite\bin\vite.js') -StdoutLog $frontendStdoutLog -StderrLog $frontendStderrLog
        $frontendStartedHere = $true
        $frontendPid = Get-RunningPid -PidFile $frontendPidFile
        if (-not $frontendPid) { throw "Proses frontend tidak aktif. Periksa $frontendStderrLog" }
        Write-Host "   Frontend PID: $frontendPid"
    }

    $frontendReady = $false
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        if (-not (Get-Process -Id $frontendPid -ErrorAction SilentlyContinue)) { break }
        try {
            $null = Invoke-WebRequest -Uri 'http://127.0.0.1:5173/' -TimeoutSec 2 -UseBasicParsing
            $frontendReady = $true
            break
        }
        catch { Start-Sleep -Seconds 1 }
    }
    if (-not $frontendReady) { throw "Frontend tidak siap di http://127.0.0.1:5173/. Periksa $frontendStderrLog" }

    Write-Host ''
    Write-Host 'Aplikasi berjalan:'
    Write-Host '  Frontend:  http://localhost:5173'
    Write-Host '  Backend:   http://127.0.0.1:8000'
    Write-Host '  API docs:  http://127.0.0.1:8000/docs'
    Write-Host '  Health:    http://127.0.0.1:8000/health'
}
catch {
    $exitCode = 1
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Log backend: $backendStderrLog"
    Write-Host "Log frontend: $frontendStderrLog"
}
finally {
    if ($exitCode -ne 0) {
        if ($frontendStartedHere -and $frontendPid) {
            Write-Host "Menghentikan frontend yang baru dimulai (PID $frontendPid)..."
            Stop-ProcessTree -ProcessId $frontendPid -PidFile $frontendPidFile
        }
        if ($backendStartedHere -and $backendPid) {
            Write-Host "Menghentikan backend yang baru dimulai (PID $backendPid)..."
            Stop-ProcessTree -ProcessId $backendPid -PidFile $backendPidFile
        }
    }
}

exit $exitCode
