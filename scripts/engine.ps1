# Floor 2: facts + claims -> checks -> trails/blast radius -> readiness. Then copy JSON to web/data.
. "$PSScriptRoot\_common.ps1"
Invoke-Step "extract" "step 3"
Invoke-Step "checks" "step 4"
Invoke-Step "trails" "step 4"
Invoke-Step "readiness" "step 5"
Invoke-Step "equipment" "equipment view"
Invoke-Step "actions" "gap-to-action plan and drafts"
Invoke-Step "alerts" "living evidence alerts"
# The website only needs these derived files (short quotes, no raw text).
$src = Join-Path $Root "out"; $dst = Join-Path $Root "web\data"
if (Test-Path (Join-Path $Root "web\package.json")) {
    New-Item -ItemType Directory -Force $dst | Out-Null
    foreach ($f in "inventory.json", "doc_control.json", "coverage.json", "findings.json", "trails.json", "readiness.json", "equipment.json", "actions.json", "alerts.json") {
        if (Test-Path (Join-Path $src $f)) { Copy-Item (Join-Path $src $f) $dst -Force }
    }
    Write-Host "Copied derived JSON to web/data." -ForegroundColor Green
}
