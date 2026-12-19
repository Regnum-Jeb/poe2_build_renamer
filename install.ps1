# Installs PoE2 Build Renamer into "Documents\PoE2 Build Renamer" and adds it to
# the Start menu, so typing its name into Windows Search finds and launches it.
#
#   .\install.ps1              build if the sources changed, then install
#   .\install.ps1 -Uninstall   remove the installed program and its Start menu entry
param([switch]$Uninstall)

$ErrorActionPreference = 'Stop'
$appName = 'PoE2 Build Renamer'
$installDir = Join-Path ([Environment]::GetFolderPath('MyDocuments')) $appName
$exe = Join-Path $installDir "$appName.exe"
$shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) "$appName.lnk"

if ($Uninstall) {
    Remove-Item -LiteralPath $shortcut -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $exe -ErrorAction SilentlyContinue
    if ((Test-Path $installDir) -and -not (Get-ChildItem $installDir -Force)) { Remove-Item $installDir }
    Write-Host "Removed $appName."
    return
}

# Rebuild when there's no exe yet or a source file is newer than it.
$built = Join-Path $PSScriptRoot "dist\$appName.exe"
$sources = Get-ChildItem $PSScriptRoot -Filter *.py
if (-not (Test-Path $built) -or ($sources | Where-Object { $_.LastWriteTime -gt (Get-Item $built).LastWriteTime })) {
    & (Join-Path $PSScriptRoot 'build.ps1')
    if (-not (Test-Path $built)) { throw 'The build did not produce an exe.' }
}

New-Item -ItemType Directory -Force -Path $installDir | Out-Null
Copy-Item -LiteralPath $built -Destination $exe -Force

$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($shortcut)
$link.TargetPath = $exe
$link.WorkingDirectory = $installDir
$link.IconLocation = "$exe,0"
$link.Description = 'Rename Path of Exile 2 build planner files by package and section'
$link.Save()

Write-Host "Installed:  $exe"
Write-Host "Start menu: $shortcut"
