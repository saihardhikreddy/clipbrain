# Installs Clip Brain for the current user: %LOCALAPPDATA%\Programs\ClipBrain, a Start menu
# entry, and start-with-Windows (set by the app on first launch; toggle it from the tray).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$dest = Join-Path $env:LOCALAPPDATA "Programs\ClipBrain"
if (-not (Test-Path dist\ClipBrain\ClipBrain.exe)) { throw "Run build.ps1 first." }
Get-Process ClipBrain -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep 1
New-Item -ItemType Directory -Force $dest | Out-Null
robocopy dist\ClipBrain $dest /MIR /NFL /NDL /NJH /NJS | Out-Null
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut((Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Clip Brain.lnk"))
$lnk.TargetPath = Join-Path $dest "ClipBrain.exe"
$lnk.WorkingDirectory = $dest
$lnk.Description = "Clip Brain: clipboard history you search by meaning"
$lnk.Save()
Start-Process (Join-Path $dest "ClipBrain.exe")
Write-Host "Installed to $dest and started. Press Ctrl+Alt+V to search your clips."
