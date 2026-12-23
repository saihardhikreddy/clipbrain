# Builds dist\ClipBrain-<version>-win64.zip (exe + model, works offline out of the box).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
powershell -ExecutionPolicy Bypass -File build.ps1
$version = (.\.venv\Scripts\python -c "import clipbrain; print(clipbrain.__version__)").Trim()
Copy-Item README.md dist\ClipBrain\README.md
$zip = "dist\ClipBrain-$version-win64.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path dist\ClipBrain\* -DestinationPath $zip -CompressionLevel Optimal
Write-Host "Release zip: $zip ($([int]((Get-Item $zip).Length / 1MB)) MB)"
