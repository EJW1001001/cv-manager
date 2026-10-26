# Stops the CV Manager servers started by start.ps1 (anything listening on :8000 and :5173).
$stopped = 0
foreach ($port in 8000, 5173) {
    Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique |
        ForEach-Object {
            try {
                Stop-Process -Id $_ -Force -ErrorAction Stop
                $stopped++
            } catch {}
        }
}

Add-Type -AssemblyName PresentationFramework
$message = if ($stopped -gt 0) { 'CV Manager was stopped.' } else { 'CV Manager was not running.' }
[System.Windows.MessageBox]::Show($message, 'CV Manager', 'OK', 'Information') | Out-Null
