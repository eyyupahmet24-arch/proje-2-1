param(
    [Parameter(Mandatory)][string]$Python,
    [Parameter(Mandatory)][string]$Server,
    [Parameter(Mandatory)][string]$Model,
    [Parameter(Mandatory)][string]$Label,
    [Parameter(Mandatory)][string]$Cases,
    [Parameter(Mandatory)][string]$Output,
    [ValidateSet('compact','examples','original','boolean','hybrid')][string]$Prompt = 'hybrid',
    [int]$MaxTokens = 96,
    [int]$Workers = 4,
    [int]$Port = 18171,
    [int]$Limit = 0,
    [string]$Device,
    [string]$GpuLayers = 'auto',
    [int]$ContextPerSlot = 768,
    [switch]$ComparePythonAssist
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$serverExe = (Resolve-Path -LiteralPath $Server).Path
$modelPath = (Resolve-Path -LiteralPath $Model).Path
$casePath = (Resolve-Path -LiteralPath $Cases).Path
$outputPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output)
$index = Join-Path $project '.local/trwiki-2026-11-01/full-index'
if ($ComparePythonAssist -and $Prompt -ne 'boolean') { throw 'Python karsilastirmasi -Prompt boolean gerektirir.' }
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $outputPath) | Out-Null

$arguments = @(
    '-m', ('"{0}"' -f $modelPath), '--alias', 'arama21-local',
    '--host', '127.0.0.1', '--port', $Port, '--no-webui',
    '--ctx-size', ($Workers * $ContextPerSlot), '--parallel', $Workers, '--threads', 6,
    '--no-mmproj', '--reasoning', 'off', '--gpu-layers', $GpuLayers
)
if ($Device) { $arguments += @('--device', $Device) }
if ($GpuLayers -eq 'auto') { $arguments += @('--fit-target', '384') }

$processOptions = @{
    FilePath = $serverExe
    ArgumentList = $arguments
    WindowStyle = 'Hidden'
    PassThru = $true
    WorkingDirectory = Split-Path -Parent $serverExe
    RedirectStandardOutput = "$outputPath.server.out"
    RedirectStandardError = "$outputPath.server.err"
}
$serverProcess = Start-Process @processOptions
Push-Location -LiteralPath $project
try {
    $ready = $false
    $deadline = [DateTime]::UtcNow.AddMinutes(4)
    while ([DateTime]::UtcNow -lt $deadline) {
        $serverProcess.Refresh()
        if ($serverProcess.HasExited) { throw "Model sunucusu kapandı. $outputPath.server.err" }
        try {
            $health = Invoke-RestMethod "http://127.0.0.1:$Port/health" -TimeoutSec 1
            if ($health.status -eq 'ok') { $ready = $true; break }
        } catch {}
        Start-Sleep -Milliseconds 500
    }
    if (!$ready) { throw "Model sunucusu hazır olmadı. $outputPath.server.err" }
    $options = @('--port', $Port, '--label', $Label, '--prompt', $Prompt, '--max-tokens', $MaxTokens, '--workers', $Workers)
    if ($ComparePythonAssist) {
        $options += @('--compare-python-assist', '--model-sha256', (Get-FileHash -LiteralPath $modelPath -Algorithm SHA256).Hash.ToLowerInvariant())
    }
    if ($Limit -gt 0) { $options += @('--limit', $Limit) }
    & $Python -X utf8 -m arama21.intent_long_benchmark $index $casePath $outputPath @options
    if ($LASTEXITCODE) { throw "Model deneyi $LASTEXITCODE koduyla durdu." }
} finally {
    Pop-Location
    $serverProcess.Refresh()
    if (!$serverProcess.HasExited) { Stop-Process -Id $serverProcess.Id }
}
