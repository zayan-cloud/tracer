# Run the test suite (includes tests/test_traps.py once it exists).
. "$PSScriptRoot\_common.ps1"
Push-Location $Root
try { & $Py -m pytest -q @args } finally { Pop-Location }
