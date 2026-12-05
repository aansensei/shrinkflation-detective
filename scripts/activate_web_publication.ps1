$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$repoRoot = Split-Path -Parent $PSScriptRoot
$repository = 'aansensei/shrinkflation-detective'
$workflowPath = '.github/workflows/publish_web.yml'

Push-Location -LiteralPath $repoRoot
try {
    $remoteHash = & gh api "repos/$repository/contents/$workflowPath`?ref=main" --jq .sha 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw 'The publication workflow is not accessible on remote main. Publish the reviewed files first.'
    }
    $localHash = & git hash-object --path $workflowPath $workflowPath
    if ($LASTEXITCODE -ne 0 -or $localHash.Trim() -ne $remoteHash.Trim()) {
        throw 'The remote publication workflow differs from the reviewed local file.'
    }
    $previous = & gh api "repos/$repository/pages" --jq '{build_type,source}' 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not read the existing Pages settings. Authenticate GitHub CLI as the repository owner.'
    }
    $record = @{
        previous = ($previous | ConvertFrom-Json)
        workflow = $workflowPath
        prepared_at = [DateTime]::UtcNow.ToString('o')
    }
    $reportPath = Join-Path $repoRoot 'raw_data/web_publication_setup.json'
    New-Item -ItemType Directory -Path (Split-Path -Parent $reportPath) -Force | Out-Null
    if ($record.previous.build_type -ne 'workflow' -or -not (Test-Path -LiteralPath $reportPath)) {
        $record | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $reportPath -Encoding utf8
    }

    # Changing only the build type preserves the site's domain and HTTPS settings.
    $null = & gh api "repos/$repository/pages" --method PUT -f build_type=workflow 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not enable workflow publication. The account needs Pages administration access.'
    }
    $null = & gh workflow run publish_web.yml --ref main --repo $repository 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw 'Pages uses workflow publication, but dispatch failed. Retry gh workflow run publish_web.yml --ref main.'
    }
    Write-Output 'Publication requested. Confirm the deployment result in GitHub Actions.'
    Write-Output "https://github.com/$repository/actions/workflows/publish_web.yml"
}
finally {
    Pop-Location
}
