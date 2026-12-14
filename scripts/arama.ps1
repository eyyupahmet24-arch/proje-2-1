param(
    [string]$Python,
    [string]$Index,
    [ValidateRange(0, 65535)]
    [int]$ModelPort = 0,
    [switch]$ModelFirst,
    [switch]$TurkishSft,
    [switch]$PythonAssist,
    [switch]$NoSkips
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
if (!$Index) {
    $Index = Join-Path $project '.local/trwiki-2026-11-01/full-index'
}
$Index = (Resolve-Path -LiteralPath $Index).Path

Push-Location -LiteralPath $project
try {
    $OutputEncoding = [Text.UTF8Encoding]::new($false)
    if (!$Python) {
        $venvPython = Join-Path $project '.venv/Scripts/python.exe'
        $Python = if (Test-Path -LiteralPath $venvPython) { $venvPython } else { 'python' }
    }
    Write-Host 'Arama dizini aciliyor...'
    $options = @('-X', 'utf8', '-m', 'arama21.wiki', 'console', $Index)
    if (!$NoSkips) { $options += '--skips' }
    if ($ModelPort) { $options += @('--model-port', $ModelPort) }
    if ($ModelFirst) { $options += '--model-first' }
    if ($TurkishSft) { $options += '--turkish-sft' }
    if ($PythonAssist) { $options += '--python-assist' }
    if ($MyInvocation.ExpectingInput) {
        $input | & $Python @options
    } else {
        & $Python @options
    }
    $global:LASTEXITCODE = $LASTEXITCODE
} finally {
    Pop-Location
}
