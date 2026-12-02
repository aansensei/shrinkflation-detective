param(
    [ValidateSet("core", "streaming", "full")]
    [string]$Profile = "core"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path ".env")) {
    Write-Host "Missing .env file. Copy .env.example to .env and fill required values."
    exit 1
}

docker compose --profile $Profile up -d
docker compose --profile $Profile ps
