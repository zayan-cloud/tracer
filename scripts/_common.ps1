# Shared helpers for the Tracer scripts. Dot-sourced by the others.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    Write-Host "No virtual environment yet. Run: .\scripts\setup.ps1" -ForegroundColor Yellow
    exit 1
}
function Invoke-Step($Module, $StepName) {
    $file = Join-Path $Root ("pipeline\" + $Module + ".py")
    if (-not (Test-Path $file)) {
        Write-Host "pipeline\$Module.py is not built yet ($StepName)." -ForegroundColor Yellow
        return
    }
    Push-Location $Root
    try { & $Py -m ("pipeline." + $Module) @args; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } }
    finally { Pop-Location }
}
