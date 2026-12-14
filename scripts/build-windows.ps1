param(
    [Parameter(Mandatory)][string]$Python,
    [string]$Index = '.local/trwiki-2026-11-01/full-index',
    [string]$Output = 'dist',
    [string]$BuildRoot = '.local/windows-installer',
    [string]$Compiler = "$env:LOCALAPPDATA/Programs/Inno Setup 6/ISCC.exe"
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $project
try {
    $indexDirectory = (Resolve-Path -LiteralPath $Index).Path
    $compilerPath = (Resolve-Path -LiteralPath $Compiler).Path
    $outputDirectory = (New-Item -ItemType Directory -Force -Path $Output).FullName
    $buildDirectory = (New-Item -ItemType Directory -Force -Path $BuildRoot).FullName
    $brandDirectory = Join-Path $buildDirectory 'brand'
    $bundleDirectory = Join-Path $buildDirectory 'bundle'
    $pythonLicense = & $Python -c 'import sys; from pathlib import Path; print(Path(sys.base_prefix) / "LICENSE.txt")'
    if ($LASTEXITCODE) { throw "Python lisans dosyasının konumu alınamadı." }
    & $Python scripts/windows-brand.py $brandDirectory
    if ($LASTEXITCODE) { throw "Kurulum görselleri oluşturulamadı. Kod $LASTEXITCODE." }
    & $Python -m PyInstaller --onedir --windowed --noconfirm --name Arama21 `
        --paths $project --specpath "$BuildRoot/spec" --workpath "$BuildRoot/work" `
        --distpath $bundleDirectory --add-data "$indexDirectory;data" `
        --copy-metadata PySide6-Essentials --copy-metadata shiboken6 --copy-metadata PyStemmer `
        --copy-metadata lxml --copy-metadata mwparserfromhell --copy-metadata zstandard `
        --copy-metadata Pillow --copy-metadata PyInstaller `
        --icon (Join-Path $brandDirectory 'Arama21.ico') arama21/desktop.py
    if ($LASTEXITCODE) { throw "Windows paketi oluşturulamadı. PyInstaller kodu $LASTEXITCODE." }
    $bundle = Join-Path $bundleDirectory 'Arama21'
    Copy-Item -LiteralPath 'DAGITIM-NOTLARI.md' -Destination $bundle
    Copy-Item -LiteralPath 'licenses' -Destination $bundle -Recurse
    Copy-Item -LiteralPath $pythonLicense -Destination (Join-Path $bundle 'licenses/Python-LICENSE.txt')
    & $compilerPath "/DBundleRoot=$bundle" "/DBrandRoot=$brandDirectory" "/O$outputDirectory" scripts/windows-installer.iss
    if ($LASTEXITCODE) { throw "Windows kurulum dosyası oluşturulamadı. Inno Setup kodu $LASTEXITCODE." }
} finally {
    Pop-Location
}
