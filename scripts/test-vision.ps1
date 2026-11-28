# Send ONE image to the Backboard vision model and print the transcript (no full ingest).
# Usage: .\scripts\test-vision.ps1 [relative\path\in\data\room.jpg]
. "$PSScriptRoot\_common.ps1"
Push-Location $Root
try { & $Py -m pipeline.vision_test @args } finally { Pop-Location }
