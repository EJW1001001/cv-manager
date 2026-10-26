# Starts the CV Manager backend (FastAPI :8000) and frontend (Vite :5173) without console
# windows, then opens the app in the browser. Safe to run twice: running servers are reused.
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$logs = Join-Path $root 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$appUrl = 'http://localhost:5173'

function Test-Port([int]$port) {
    [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
}

function Show-Error([string]$message) {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($message, 'CV Manager', 'OK', 'Error') | Out-Null
}

try {
    if (-not (Test-Port 8000)) {
        Start-Process -FilePath 'python' -WorkingDirectory $root -WindowStyle Hidden `
            -ArgumentList '-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1', '--port', '8000' `
            -RedirectStandardOutput (Join-Path $logs 'backend.out.log') `
            -RedirectStandardError (Join-Path $logs 'backend.log')
    }

    if (-not (Test-Port 5173)) {
        Start-Process -FilePath 'npm.cmd' -WorkingDirectory (Join-Path $root 'frontend') -WindowStyle Hidden `
            -ArgumentList 'run', 'dev' `
            -RedirectStandardOutput (Join-Path $logs 'frontend.log') `
            -RedirectStandardError (Join-Path $logs 'frontend.err.log')
    }

    # Wait (up to ~60s) until both servers answer before opening the browser.
    $ready = $false
    for ($i = 0; $i -lt 60; $i++) {
        try {
            Invoke-WebRequest 'http://127.0.0.1:8000/api/health' -UseBasicParsing -TimeoutSec 2 | Out-Null
            Invoke-WebRequest $appUrl -UseBasicParsing -TimeoutSec 2 | Out-Null
            $ready = $true
            break
        } catch {
            Start-Sleep -Seconds 1
        }
    }

    if (-not $ready) {
        Show-Error "CV Manager did not start within 60 seconds.`n`nCheck the logs in:`n$logs"
        exit 1
    }

    Start-Process $appUrl
} catch {
    Show-Error "CV Manager could not start:`n`n$($_.Exception.Message)`n`nLogs: $logs"
    exit 1
}
