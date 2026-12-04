param(
    [Parameter(Mandatory = $true)][string]$NodePath,
    [Parameter(Mandatory = $true)][string]$WorkingDirectory,
    [Parameter(Mandatory = $true)][int]$Port,
    [Parameter(Mandatory = $true)][string]$PidFile,
    [Parameter(Mandatory = $true)][string]$ViteEntry,
    [Parameter(Mandatory = $true)][string]$StdoutLog,
    [Parameter(Mandatory = $true)][string]$StderrLog
)

$ErrorActionPreference = 'Stop'
$process = Start-Process -FilePath $NodePath `
    -ArgumentList @('"' + $ViteEntry + '"', '--host', '127.0.0.1', '--port', "$Port") `
    -WorkingDirectory $WorkingDirectory `
    -WindowStyle Hidden `
    -RedirectStandardOutput $StdoutLog `
    -RedirectStandardError $StderrLog `
    -PassThru

$process.Id | Set-Content -Path $PidFile -Encoding ascii
