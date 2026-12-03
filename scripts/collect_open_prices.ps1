$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $repoRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'The existing project Python environment was not found. No packages were installed.'
}

Push-Location -LiteralPath $repoRoot
try {
    & $pythonPath -m services.ingestion.run_open_prices --archive-only
    if ($LASTEXITCODE -ne 0) {
        throw 'Collection failed. Inspect data/exports/open_prices/collection_report.json.'
    }
    Write-Output 'Collection finished. Data remains local and no Git operation was performed.'
    Write-Output (Join-Path $repoRoot 'data/exports/open_prices/collection_report.json')
}
finally {
    Pop-Location
}
