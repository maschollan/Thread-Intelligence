$ErrorActionPreference = 'Stop'

$projectRoot = $PSScriptRoot
$backendDir = Join-Path $projectRoot 'backend'
$frontendDir = Join-Path $projectRoot 'frontend'
$pidDir = Join-Path $projectRoot 'logs\pids'
$logDir = Join-Path $projectRoot 'logs'
$backendPidFile = Join-Path $pidDir 'backend.pid'
$frontendPidFile = Join-Path $pidDir 'frontend.pid'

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
    $pythonPath = ($pythonOutput | Where-Object { $_ -match '^[A-Za-z]:\\.*python\.exe$' } | Select-Object -Last 1).Trim()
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
    Invoke-CheckedCommand -FilePath $pythonPath -Arguments @('-m', 'pip', 'install', '-r', 'requirements.txt') -WorkingDirectory $backendDir

    Write-Host '[4/6] Menjalankan migrasi database Alembic...'
    Invoke-CheckedCommand -FilePath $pythonPath -Arguments @('-m', 'alembic', '-c', 'migrations/alembic.ini', 'upgrade', 'head') -WorkingDirectory $backendDir

    Write-Host '[5/6] Memulai FastAPI...'
    $backendPid = Get-RunningPid -PidFile $backendPidFile
    if ($backendPid) {
        Write-Host "   FastAPI sudah berjalan (PID $backendPid)."
    }
    else {
        & (Join-Path $projectRoot 'backend\start_backend.ps1') -PythonPath $pythonPath -WorkingDirectory $backendDir -Port 8000 -PidFile $backendPidFile -StdoutLog (Join-Path $logDir 'backend.log') -StderrLog (Join-Path $logDir 'backend-error.log')
        $backendPid = Get-RunningPid -PidFile $backendPidFile
        if (-not $backendPid) { throw "Proses FastAPI tidak aktif. Periksa logs\backend-error.log" }
        Write-Host "   FastAPI PID: $backendPid"
    }

    Write-Host '   Menunggu FastAPI siap...'
    $backendReady = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if (-not (Get-Process -Id $backendPid -ErrorAction SilentlyContinue)) { break }
        try {
            $null = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health' -TimeoutSec 2
            $backendReady = $true
            break
        }
        catch { Start-Sleep -Seconds 1 }
    }
    if (-not $backendReady) { throw "FastAPI tidak siap di http://127.0.0.1:8000/health. Periksa logs\backend-error.log" }

    Write-Host '[6/6] Memulai frontend Vite...'
    $frontendPid = Get-RunningPid -PidFile $frontendPidFile
    if ($frontendPid) {
        Write-Host "   Frontend sudah berjalan (PID $frontendPid)."
    }
    else {
        & (Join-Path $projectRoot 'frontend\start_frontend.ps1') -NodePath $nodePath -WorkingDirectory $frontendDir -Port 5173 -PidFile $frontendPidFile -ViteEntry (Join-Path $frontendDir 'node_modules\vite\bin\vite.js') -StdoutLog (Join-Path $logDir 'frontend.log') -StderrLog (Join-Path $logDir 'frontend-error.log')
        $frontendPid = Get-RunningPid -PidFile $frontendPidFile
        if (-not $frontendPid) { throw "Proses frontend tidak aktif. Periksa logs\frontend-error.log" }
        Write-Host "   Frontend PID: $frontendPid"
    }

    $frontendReady = $false
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        if (-not (Get-Process -Id $frontendPid -ErrorAction SilentlyContinue)) { break }
        try {
            $null = Invoke-WebRequest -Uri 'http://127.0.0.1:5173/' -TimeoutSec 2
            $frontendReady = $true
            break
        }
        catch { Start-Sleep -Seconds 1 }
    }
    if (-not $frontendReady) { throw "Frontend tidak siap di http://127.0.0.1:5173/. Periksa logs\frontend-error.log" }

    Write-Host ''
    Write-Host 'Aplikasi berjalan:'
    Write-Host '  Frontend:  http://localhost:5173'
    Write-Host '  Backend:   http://127.0.0.1:8000'
    Write-Host '  API docs:  http://127.0.0.1:8000/docs'
    Write-Host '  Health:    http://127.0.0.1:8000/health'
}
catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
