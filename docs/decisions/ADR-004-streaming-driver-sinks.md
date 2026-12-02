# ADR 004: Driver-side storage writes with a durable observation ledger

## Decision

Spark reads explicit-schema JSON, applies the existing normalizer as a UDF and
passes bounded batches to synchronous Python storage drivers in foreachBatch.
Postgres serializes product creation and SCD2 transitions. Migration 003 records
observation identities and fingerprints. Cassandra writes use prepared statements
and deterministic write timestamps. Redis receives only calculated features.

All implementations are original project code. No reference library source is
copied. The design uses ideas from these official references:

* [Spark foreachBatch](https://downloads.apache.org/spark/docs/3.5.3/structured-streaming-programming-guide.html)
* [Kafka integration](https://downloads.apache.org/spark/docs/3.5.3/structured-streaming-kafka-integration.html)
* [DataStax prepared statements](https://docs.datastax.com/en/developer/python-driver/3.29/getting_started/index.html)
* [Postgres row locks](https://www.postgresql.org/docs/16/explicit-locking.html)
* [Redis scripting](https://redis.io/docs/latest/develop/programmability/eval-intro/)
* [datasketch MinHash implementation](https://github.com/ekzhu/datasketch/blob/master/datasketch/minhash.py)
* [datasketch LSH implementation](https://github.com/ekzhu/datasketch/blob/master/datasketch/lsh.py)
* [Count-Min lecture reference](https://www.cs.cornell.edu/courses/cs4850/2025sp/handouts/randalgs.pdf)
* [DataTalks streaming references](https://datatalksclub.github.io/docs/courses/data-engineering-zoomcamp/resources/)

The DataTalks streaming directory could not be read directly during implementation;
its official resources page was available. No claim about running its examples is made.

## Consequences

The Spark Cassandra connector is unnecessary, avoiding a second JVM connector
compatibility boundary. Driver I/O is simple to fake in unit tests, and one
replayed batch repairs downstream writes after a partial failure. The tradeoff
is synchronous driver throughput and active-window feature recomputation. This
demo processes at most 500 source offsets per trigger and uses one writer.

There is no cross-database transaction or exactly-once broker guarantee. A batch
failure stops progress; restarting the same checkpoint retries the data. Invalid
contracts and conflicting observations go to DLQ. SCD2 does not backfill older
package versions. Conflicting SKU variants require upstream identity resolution.

Entity resolution is an independently callable approximate job. It does not
automatically merge products. The stream writes no leaderboard, macro feature,
forecast or unavailable ML value. Synthetic data requires an explicit isolated
demo opt-in.
