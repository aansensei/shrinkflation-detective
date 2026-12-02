. "$PSScriptRoot/phase2_compose.ps1"
foreach ($migration in @('001_scd2_schema.sql', '002_bronze_landing.sql', '003_stream_observations.sql')) {
    $sqlCommand = 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /docker-entrypoint-initdb.d/' + $migration
    Invoke-Phase2Compose -Arguments @('exec', '-T', 'postgres', 'sh', '-c', $sqlCommand)
}
