# Floor 3: run the website locally at http://localhost:3000
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Web = Join-Path $Root "web"
if (-not (Test-Path (Join-Path $Web "package.json"))) {
    Write-Host "The website is not built yet (step 5)." -ForegroundColor Yellow
    exit 0
}
Push-Location $Web
try {
    if (-not (Test-Path "node_modules")) { npm install }
    npm run dev
} finally { Pop-Location }
