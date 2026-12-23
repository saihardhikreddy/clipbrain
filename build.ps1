# Builds dist\ClipBrain\ClipBrain.exe (no console window) with the search model inside.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install -q -r requirements.txt pyinstaller
# Fetch the 22 MB MiniLM model once so the exe works offline from the first launch.
$m = "models\all-MiniLM-L6-v2"
New-Item -ItemType Directory -Force $m | Out-Null
$base = "https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/main"
if (-not (Test-Path "$m\model_quantized.onnx")) { curl.exe -L --fail -o "$m\model_quantized.onnx" "$base/onnx/model_quantized.onnx" }
if (-not (Test-Path "$m\tokenizer.json")) { curl.exe -L --fail -o "$m\tokenizer.json" "$base/tokenizer.json" }
.\.venv\Scripts\python -c "from clipbrain.app import make_icon; make_icon(256).save('clipbrain.ico', sizes=[(16,16),(32,32),(48,48),(64,64),(256,256)])"
# Some Python installs can't find their own Tcl/Tk, which makes PyInstaller drop tkinter.
$base = (.\.venv\Scripts\python -c "import sys; print(sys.base_prefix)").Trim()
if (-not $env:TCL_LIBRARY -and (Test-Path "$base\tcl\tcl8.6")) {
  $env:TCL_LIBRARY = "$base\tcl\tcl8.6"; $env:TK_LIBRARY = "$base\tcl\tk8.6"
}
.\.venv\Scripts\pyinstaller --noconfirm --clean --windowed --name ClipBrain --icon clipbrain.ico `
  --hidden-import pystray._win32 --hidden-import tkinter --add-data "models;models" ClipBrain.pyw
Write-Host "Built dist\ClipBrain\ClipBrain.exe. Run install.ps1 to install it."
