# One-time setup: Python virtual environment + packages, and .env from the example.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root
try {
    if (-not (Test-Path ".venv")) { py -3 -m venv .venv }
    & .\.venv\Scripts\python.exe -m pip install --upgrade pip
    & .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    if (-not (Test-Path ".env")) {
        Copy-Item .env.example .env
        Write-Host "Created .env - put your ANTHROPIC_API_KEY in it." -ForegroundColor Yellow
    }
    if (Test-Path "web\package.json") { Push-Location web; npm install; Pop-Location }
    Write-Host "Setup done." -ForegroundColor Green
} finally { Pop-Location }
