#!/usr/bin/env bash
set -euo pipefail

PROFILE="${1:-core}"

if [ ! -f ".env" ]; then
  echo "Missing .env file. Copy .env.example to .env and fill required values."
  exit 1
fi

docker compose --profile "$PROFILE" up -d
docker compose --profile "$PROFILE" ps
