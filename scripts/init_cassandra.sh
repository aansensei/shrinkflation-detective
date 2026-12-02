#!/usr/bin/env bash
source "$(dirname "$0")/phase2_compose.sh"
phase2_compose exec -T cassandra cqlsh -f /opt/cql/001_price_timeseries.cql
