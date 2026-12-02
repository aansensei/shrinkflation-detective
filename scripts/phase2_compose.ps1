$ErrorActionPreference = 'Stop'
$script:Phase2Root = Split-Path -Parent $PSScriptRoot

function Invoke-Phase2Compose {
    param([Parameter(Mandatory)][string[]]$Arguments)
    & docker compose --project-directory $script:Phase2Root -f "$script:Phase2Root/docker-compose.yml" -f "$script:Phase2Root/docker-compose.streaming.override.yml" --profile streaming @Arguments
    if ($LASTEXITCODE -ne 0) { throw 'Compose command failed.' }
}
