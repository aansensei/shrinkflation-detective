#!/usr/bin/env bash
set -euo pipefail
phase2_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
phase2_compose() {
    docker compose --project-directory "$phase2_root" -f "$phase2_root/docker-compose.yml" \
        -f "$phase2_root/docker-compose.streaming.override.yml" --profile streaming "$@"
}
