. "$PSScriptRoot/phase2_compose.ps1"
$sparkCommand = @('/opt/spark/bin/spark-submit', '--master', 'local[2]', '--driver-memory', '768m', '--packages', 'org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.3', '--conf', 'spark.jars.ivy=/tmp/ivy', '--conf', 'spark.sql.shuffle.partitions=2', '/opt/app/services/streaming/run_stream.py')
Invoke-Phase2Compose -Arguments (@('run', '--rm', '--no-deps', 'spark') + $sparkCommand)
