. "$PSScriptRoot/phase2_compose.ps1"
$topicScript = 'for topic in groceries household personal-care retail-events-dlq; do /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --create --if-not-exists --topic "${RETAIL_TOPIC_PREFIX}${topic}" --partitions 3 --replication-factor 1; done'
Invoke-Phase2Compose -Arguments @('exec', '-T', 'kafka', 'sh', '-ec', $topicScript)
