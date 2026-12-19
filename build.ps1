# Builds "dist\PoE2 Build Renamer.exe", a single file that runs without Python installed.
# Each step is checked through $LASTEXITCODE: Windows PowerShell treats normal
# stderr output from these tools as an error under 'Stop'.
$ErrorActionPreference = 'Continue'
Set-Location $PSScriptRoot

if (-not (Test-Path .venv)) { python -m venv .venv }
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'

& $py -m pip install --quiet --disable-pip-version-check pyinstaller
if ($LASTEXITCODE -ne 0) { throw 'Installing PyInstaller failed' }

& $py -m unittest discover -s tests
if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }

& $py -m PyInstaller --noconfirm --clean --onefile --windowed --name 'PoE2 Build Renamer' app.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }

Write-Host "Built: $(Join-Path $PSScriptRoot 'dist\PoE2 Build Renamer.exe')"
