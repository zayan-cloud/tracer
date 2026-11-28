# Floor 2: facts + claims -> checks -> trails/blast radius -> readiness. Then copy JSON to web/data.
. "$PSScriptRoot\_common.ps1"
Invoke-Step "extract" "step 3"
Invoke-Step "checks" "step 4"
Invoke-Step "trails" "step 4"
$src = Join-Path $Root "out"; $dst = Join-Path $Root "web\data"
if (Test-Path (Join-Path $Root "web\package.json")) {
    New-Item -ItemType Directory -Force $dst | Out-Null
    Get-ChildItem $src -Filter *.json | Copy-Item -Destination $dst
    Write-Host "Copied out/*.json to web/data." -ForegroundColor Green
}
