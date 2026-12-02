#!/usr/bin/env bash
source "$(dirname "$0")/phase2_compose.sh"
for migration in 001_scd2_schema.sql 002_bronze_landing.sql 003_stream_observations.sql; do
    phase2_compose exec -T postgres sh -c \
        'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f "$1"' \
        sh "/docker-entrypoint-initdb.d/$migration"
done
