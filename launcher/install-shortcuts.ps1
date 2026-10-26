# One-time setup: builds launcher\cv-manager.ico from the app logo and creates
# "CV Manager" and "Stop CV Manager" shortcuts on the Desktop.
$ErrorActionPreference = 'Stop'

$launcher = $PSScriptRoot
$root = Split-Path -Parent $launcher
$logo = Join-Path $root 'frontend\public\logo.png'
$icon = Join-Path $launcher 'cv-manager.ico'

# Resize the logo to 256x256 and wrap the PNG in an .ico container (supported since Windows Vista).
Add-Type -AssemblyName System.Drawing
$source = [System.Drawing.Image]::FromFile($logo)
$bitmap = New-Object System.Drawing.Bitmap 256, 256
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$graphics.DrawImage($source, 0, 0, 256, 256)
$png = New-Object System.IO.MemoryStream
$bitmap.Save($png, [System.Drawing.Imaging.ImageFormat]::Png)
$graphics.Dispose(); $bitmap.Dispose(); $source.Dispose()

$pngBytes = $png.ToArray()
$ico = New-Object System.IO.MemoryStream
$writer = New-Object System.IO.BinaryWriter $ico
$writer.Write([UInt16]0); $writer.Write([UInt16]1); $writer.Write([UInt16]1)   # header: icon, 1 image
$writer.Write([byte]0); $writer.Write([byte]0)                                  # 0 means 256 px
$writer.Write([byte]0); $writer.Write([byte]0)                                  # no palette, reserved
$writer.Write([UInt16]1); $writer.Write([UInt16]32)                             # planes, bits per pixel
$writer.Write([UInt32]$pngBytes.Length); $writer.Write([UInt32]22)              # size, offset
$writer.Write($pngBytes)
$writer.Flush()
[System.IO.File]::WriteAllBytes($icon, $ico.ToArray())

$desktop = [Environment]::GetFolderPath('Desktop')
$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$shell = New-Object -ComObject WScript.Shell

function New-Shortcut([string]$name, [string]$script, [string]$iconLocation, [string]$description) {
    $shortcut = $shell.CreateShortcut((Join-Path $desktop "$name.lnk"))
    $shortcut.TargetPath = $powershell
    $shortcut.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`""
    $shortcut.WorkingDirectory = $root
    $shortcut.IconLocation = $iconLocation
    $shortcut.Description = $description
    $shortcut.WindowStyle = 7   # start minimized so no console flashes
    $shortcut.Save()
}

New-Shortcut 'CV Manager' (Join-Path $launcher 'start.ps1') "$icon,0" 'Start CV Manager and open it in the browser'
New-Shortcut 'Stop CV Manager' (Join-Path $launcher 'stop.ps1') "$env:SystemRoot\System32\shell32.dll,27" 'Stop the CV Manager servers'

Write-Output "Shortcuts created on $desktop"
