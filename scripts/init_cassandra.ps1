. "$PSScriptRoot/phase2_compose.ps1"
Invoke-Phase2Compose -Arguments @('exec', '-T', 'cassandra', 'cqlsh', '-f', '/opt/cql/001_price_timeseries.cql')
