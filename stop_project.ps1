$ErrorActionPreference = 'Continue'
$pidDir = Join-Path $PSScriptRoot 'logs\pids'

foreach ($service in @(
    @{ Name = 'FastAPI'; File = (Join-Path $pidDir 'backend.pid') },
    @{ Name = 'Frontend'; File = (Join-Path $pidDir 'frontend.pid') }
)) {
    if (-not (Test-Path $service.File)) {
        Write-Host "$($service.Name): tidak ada file PID."
        continue
    }

    $rawPid = (Get-Content $service.File -Raw).Trim()
    $processId = 0
    if ([int]::TryParse($rawPid, [ref]$processId) -and (Get-Process -Id $processId -ErrorAction SilentlyContinue)) {
        Write-Host "Menghentikan $($service.Name) (PID $processId)..."
        & taskkill.exe /PID $processId /T /F | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Host "Gagal menghentikan $($service.Name) (PID $processId)." -ForegroundColor Yellow
        }
    }
    else {
        Write-Host "$($service.Name): proses PID tidak lagi berjalan."
    }

    Remove-Item $service.File -Force -ErrorAction SilentlyContinue
}

Remove-Item (Join-Path $pidDir 'backend.port'), (Join-Path $pidDir 'frontend.port') -Force -ErrorAction SilentlyContinue
Write-Host 'Selesai.'
