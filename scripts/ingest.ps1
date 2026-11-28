# Floor 1: crawl the data room -> out/inventory.json, out/doc_control.json, coverage report.
. "$PSScriptRoot\_common.ps1"
Invoke-Step "ingest" "step 2"
