param(
    [string]$Python,
    [string]$Index,
    [switch]$TurkishSft,
    [switch]$NoPythonSupport,
    [switch]$CpuOnly,
    [switch]$NoSkips
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$modelDirectory = Join-Path $project '.local/faz-6a'
if ($NoPythonSupport -and !$TurkishSft) { throw '-NoPythonSupport icin -TurkishSft gerekli.' }
if ($turkishSft) {
    $model = (Resolve-Path -LiteralPath (Join-Path $modelDirectory 'Qwen3.5-4B-Turkish-SFT-Q4_K_M.gguf')).Path
} else {
    $model = (Resolve-Path -LiteralPath (Join-Path $modelDirectory 'Qwen3.5-4B-Q4_K_M.gguf')).Path
}

$listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
$listener.Start()
try {
    $port = $listener.LocalEndpoint.Port
} finally {
    $listener.Stop()
}

$log = Join-Path $modelDirectory "arama-qwen-$port"
$arguments = @('-m', ('"{0}"' -f $model), '--alias', 'arama21-local',
    '--host', '127.0.0.1', '--port', $port, '--no-webui', '--no-mmproj',
    '--reasoning', 'off', '--ctx-size', 1024, '--parallel', 1, '--threads', 6)

function Stop-LocalModel($running) {
    if ($null -eq $running) { return }
    $running.Refresh()
    if (!$running.HasExited) {
        Stop-Process -Id $running.Id
        $running.WaitForExit()
    }
    $running.Dispose()
}

function Start-LocalModel($runtime, $runtimeArgs, $logPrefix) {
    $server = (Resolve-Path -LiteralPath (Join-Path $modelDirectory "$runtime/llama-server.exe")).Path
    $running = Start-Process -FilePath $server -ArgumentList ($arguments + $runtimeArgs) -WindowStyle Hidden -PassThru `
        -WorkingDirectory (Split-Path -Parent $server) -RedirectStandardOutput "$logPrefix.out" -RedirectStandardError "$logPrefix.err"
    try {
        $deadline = [DateTime]::UtcNow.AddMinutes(2)
        while ([DateTime]::UtcNow -lt $deadline) {
            $running.Refresh()
            if ($running.HasExited) { throw "Qwen baslatilamadi. Gunluk: $logPrefix.err" }
            try {
                $health = Invoke-RestMethod -Uri "http://127.0.0.1:$port/health" -TimeoutSec 2
                if ($health.status -eq 'ok') { return $running }
            } catch {}
            Start-Sleep -Milliseconds 500
        }
        throw "Qwen hazir olmadi. Gunluk: $logPrefix.err"
    } catch {
        Stop-LocalModel $running
        throw
    }
}

Write-Host "Yerel model baslatiliyor: $(Split-Path -Leaf $model)"
$process = $null
try {
    if (!$CpuOnly) {
        try {
            $process = Start-LocalModel 'llama-vulkan' @('--device', 'Vulkan1', '--gpu-layers', 'auto', '--fit-target', '384') $log
        } catch {
            Write-Host "GPU baslatilamadi, CPU ile tekrar deneniyor. $($_.Exception.Message)"
        }
    }
    if ($null -eq $process) {
        Write-Host 'Qwen CPU ile baslatiliyor...'
        $process = Start-LocalModel 'llama-cpu' @('--gpu-layers', '0') "$log-cpu"
    }

    $options = @{ ModelPort = $port; ModelFirst = $true }
    if ($turkishSft) {
        $options.TurkishSft = $true
        if (!$NoPythonSupport) { $options.PythonAssist = $true }
    }
    if ($NoSkips) { $options.NoSkips = $true }
    if ($Python) { $options.Python = $Python }
    if ($Index) { $options.Index = $Index }
    $console = Join-Path $PSScriptRoot 'arama.ps1'
    if ($MyInvocation.ExpectingInput) { $input | & $console @options }
    else { & $console @options }
    if ($LASTEXITCODE) { throw "Arama konsolu $LASTEXITCODE koduyla kapandi." }
} finally {
    Stop-LocalModel $process
}
