$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $repoRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'The existing project Python environment was not found.'
}

Push-Location -LiteralPath $repoRoot
try {
    & $pythonPath -m services.ingestion.prepare_bronze_database
    if ($LASTEXITCODE -ne 0) {
        throw 'Database preparation failed. No collection state was discarded.'
    }
    & $pythonPath -m services.ingestion.run_open_prices --deliver-only --require-database
    if ($LASTEXITCODE -ne 0) {
        throw 'Delivery was incomplete. The local outbox can be retried safely.'
    }
    Write-Output 'Delivery verified against the existing database archive. No Git operation was performed.'
    Write-Output (Join-Path $repoRoot 'data/exports/open_prices/collection_report.json')
}
finally {
    Pop-Location
}
