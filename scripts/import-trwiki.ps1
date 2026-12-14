param(
    [string]$Date = '2026-11-01',
    [string]$Python = 'python',
    [int]$Workers = 6,
    [long]$ExpectedBytes = 0
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

if ($Date -notmatch '^\d{4}-\d{2}-\d{2}$') { throw 'Döküm tarihi YYYY-MM-DD biçiminde olmalı.' }
$root = Join-Path (Get-Location) ".local/trwiki-$Date"
New-Item -ItemType Directory -Path $root -Force | Out-Null
$base = "https://dumps.wikimedia.org/other/mediawiki_content_current/trwiki/$Date/xml/bzip2"
$agent = 'arama21/0.1 (Turkish Wikipedia inverted-index coursework)'

$checksums = curl.exe --fail --silent --show-error --max-time 30 --user-agent $agent "$base/SHA256SUMS"
if ($LASTEXITCODE -ne 0) { throw 'Wikimedia SHA256SUMS listesi alınamadı.' }
$entries = @($checksums | Where-Object { $_ -match '\S' })
if ($entries.Count -ne 1 -or $entries[0] -notmatch '^([0-9a-f]{64})\s+(trwiki-[0-9-]+-p[0-9]+p[0-9]+\.xml\.bz2)$') {
    throw 'Bu yerel işlem tek dosyalı trwiki dökümü bekliyor.'
}
$hash = $Matches[1]
$name = $Matches[2]
$raw = Join-Path $root $name
$uri = "$base/$name"
if (!(Test-Path -LiteralPath $raw)) {
    if ($ExpectedBytes -eq 0) {
        $headers = curl.exe --fail --silent --show-error --head --location --max-time 30 --user-agent $agent $uri
        if ($LASTEXITCODE -ne 0) { throw 'Kaynak dosya boyutu alınamadı.' }
        foreach ($header in $headers) {
            if ($header -match '^Content-Length:\s*(\d+)$') { $ExpectedBytes = [long]$Matches[1] }
        }
    }
    if ($ExpectedBytes -lt 3) { throw 'Kaynak dosya boyutu belirsiz. ExpectedBytes parametresiyle tekrar deneyin.' }
    $staging = "$raw.assembling"
    & $Python -X utf8 scripts/resume_trwiki.py $uri $raw $ExpectedBytes $staging
    if ($LASTEXITCODE -ne 0) { throw "Döküm inemedi. Python çıkışı $LASTEXITCODE" }
    if ((Get-FileHash -LiteralPath $staging -Algorithm SHA256).Hash -ne $hash) {
        throw "Döküm SHA-256 doğrulamasını geçmedi. Geçici dosya $staging"
    }
    Move-Item -LiteralPath $staging -Destination $raw
}

$indexPath = Join-Path $root 'full-index'
$reportPath = Join-Path $root 'benchmark-full.json'
Write-Output "Kurulum · $raw"
& $Python -X utf8 -m arama21.wiki build $raw $indexPath --sha256 $hash --workers $Workers --codec vb --document-codec zstd
if ($LASTEXITCODE -ne 0) { throw "Dizin kurulamadı. Python çıkışı $LASTEXITCODE" }

& $Python -X utf8 -m arama21.wiki_benchmark $indexPath $reportPath --codec vb --repeats 5
if ($LASTEXITCODE -ne 0) { throw "Tam koleksiyon testi başarısız. Python çıkışı $LASTEXITCODE" }
Write-Output "Tam koleksiyon doğrulandı. Sonuçlar $reportPath"
