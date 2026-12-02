# Phase 2 merge snippets

## pyproject.toml

Merge these entries into the existing extras. Keep unrelated dependencies intact.
For the local image, use Spark 3.5.3 exactly so the Python and JVM releases agree.

```toml
ingestion = [
    "kafka-python-ng>=2.2,<3.0",
    "psycopg[binary]>=3.2,<4.0",
]
streaming = [
    "pyspark==3.5.3",
    "datasketch==1.6.5",
    "psycopg[binary]>=3.2,<4.0",
    "cassandra-driver==3.29.2",
    "redis>=5.0,<6.0",
    "kafka-python-ng==2.2.3",
]
```

The override image installs requirements.txt without a second PySpark copy;
spark-submit supplies the Spark image's bundled Python library. Pure tests need
only the additional requirements-test.txt, not Spark or the Cassandra driver.

## .github/workflows/ci.yml

Merge after the existing Python dependency installation step:

```yaml
      - name: Install entity resolution test dependency
        run: pip install -r services/streaming/requirements-test.txt
```

Without that merge the two real-datasketch tests report skipped if datasketch is
absent. A passing partial suite does not satisfy their acceptance requirement.

## tests/test_ingestion_and_api.py

Applied as a narrow merge: remove the import of run_kafka_to_polyglot_stream and
its entry in test_unimplemented_phase_stubs_raise_not_implemented. The remaining
ML stub assertions stay intact. The streaming function has explicit error and
pipeline tests in test_streaming_pipeline.py.

## docs/ASSUMPTIONS.md

Append this section:

```markdown
## Phase 2 streaming assumptions

1. The Kafka connector is org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.3.
   Apache's 3.5.3 guide specifies that coordinate. The official Spark Docker
   versions manifest maps 3.5.3-python3 to the Scala 2.12 image. The runtime
   additionally checks both versions before starting the query.
2. The streaming image extends apache/spark:3.5.3-python3 and explicitly installs
   a managed Python 3.11 using uv. The uv image uses the mutable latest tag.
   Container build and remote artifact resolution are unverified until built.
3. SCD2 remains global to retailer/SKU because migration 001 has no region
   dimension. Cross-store package disagreements at the same millisecond go to
   DLQ. Older observations are retained in the price ledger and Cassandra but
   do not rewrite SCD2 history before its current valid_from.
4. Event times are normalized to UTC milliseconds to match Cassandra timestamp
   identity. Distinct payloads at the same product/region/millisecond are
   conflicts. Product item variants need distinct upstream SKU identities;
   ambiguous variants cannot silently overwrite one another.
5. Migration 003 adds an idempotent observation ledger. Repricing is recomputed
   from the 30 UTC day buckets plus one prior anchor per store. Store prices are
   compared independently; counts aggregate across stores for a product's
   existing Redis key. as_of_utc is the latest observed event time, not wall time.
6. One streaming writer and one durable checkpoint are supported per demo stack.
   The bounded 500-offset batches use synchronous driver-side I/O. Feature
   refresh scans the active history window, so this is not a high-scale design.
7. Exact replays redo Cassandra and Redis writes after Postgres ledger deduplication
   to repair partial failures. There is no distributed transaction across stores.
   External database failures fail the batch. Restart the same checkpoint to retry.
8. Redis writes only as_of_utc and known weight_delta_pct and cms_reprice_30d.
   Missing values are omitted, not fabricated as zero. A measured zero is valid.
   Owned missing fields are deleted to avoid retaining stale known values.
   Updates are atomic and ignore older as_of_utc values. TTL is 86400 seconds.
9. Synthetic rows are rejected unless ALLOW_SYNTHETIC=true. Enable that only in
   a disposable stack. The local override requires a separate STREAM_DATABASE_URL
   to distinguish demo storage from the Neon history connection.
10. MinHash uses fixed seed 42, word unigrams and bigrams after removing size and
    pack expressions, stable SKU ordering and minimum-SKU union-find roots.
    LSH can miss qualifying pairs. Matches are candidates, not product identity
    proof. No entity links or leaderboard entries are fabricated by the stream.
11. Count-Min bounds use independent affine hashes over digested keys. Digest
    collisions are assumed negligible. Window estimates combine buckets before
    taking row minima. Statistical tests are empirical, not a proof for all seeds.
12. Pin existence was checked on PyPI for pyspark 3.5.3, datasketch 1.6.5,
    cassandra-driver 3.29.2 and kafka-python-ng 2.2.3. Psycopg and Redis compatible
    ranges retain verified lower-bound releases. DataStax driver 3.29.2 supports
    Python through 3.12; the image uses 3.11. The host 3.14 is not a supported
    Cassandra-driver runtime. See PHASE2_OPERATIONS.md for official source links.
```

## docs/DATA_CONTRACT.md

Append to the Kafka and SCD2 sections:

```markdown
Streaming normalizes event timestamps to UTC milliseconds. Observations are
identified by product_id, region and that timestamp. Exact replays are idempotent;
conflicting payloads at the same identity go to retail-events-dlq with a reason
and source topic/partition/offset. Package history remains global to retailer/SKU.
Late observations can extend price history without rewinding current SCD2 state.
```
