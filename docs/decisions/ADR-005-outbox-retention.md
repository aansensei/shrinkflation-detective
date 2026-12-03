# ADR 005: Content identity and recoverable outbox retention

Status: Proposed. Isolated helpers implemented. Collector integration requires approval.

## Context

The local state measured 408436736 bytes on December 3, 2026. Its 516 acknowledged
batches contain 35400814 compressed body bytes. Removing those bytes alone cannot
reduce the state to a small cursor. Catalog payloads and SQLite page allocation
remain. File size, allocated pages and compressed artifact size are distinct metrics.

The current SHA-256 covers the full uncompressed envelope, including fetched_at
and source_snapshot_sha256. BronzeSink verifies that exact hash. Rebuilding state
at a different fetch time can therefore archive the full catalog again.

## Decision

Keep the existing bronze hash as the transport identity. Introduce a separate
versioned content identity over source, kind, license and ordered analytical changes.
Ignore fetched_at, export packaging and provider refresh clocks. Preserve record
IDs, operations, fact values, repeated operations and order. Batch boundaries remain
significant. This does not deduplicate differently partitioned exports.

Content equality is not event equality. A price moving from A to B and back to A
must retain all three occurrences in an ordered manifest. Never suppress an event
merely because its content hash has appeared before. A production migration needs
a manifest mapping every occurrence, snapshot, fetch time and content identity to
its original bronze envelope hash. Existing acknowledged batches must not be
rehashed or resent as a migration side effect.

Pruning requires a recovery store independent of the expiring Actions artifact:

1. Copy each acknowledged compressed envelope under its original bronze digest.
2. Read it back, decompress it and verify its SHA-256.
3. Verify remote presence, category and byte size for the same digest.
4. Record the recovery locator and verification in the manifest transaction.
5. Only then remove the SQLite body, retaining hash, kind, fetch time, byte size,
   record count, delivery state and recovery locator.
6. If the database later lacks a batch, restore and verify its original envelope
   before marking it pending. Never fabricate a replacement from the current catalog.

A local recovery folder demonstrates the contract but is not a durable backup
for hosted runs. If it is uploaded inside the same state artifact, total artifact
storage does not decrease. Durable storage selection and retention need approval.
The current NOT NULL body column needs an explicit reviewed schema migration.
No schema migration, body pruning, collector change or remote write occurs here.

## Recovery cases and write budget

| Case | Expected behavior | Additional bronze payload writes |
| --- | --- | --- |
| First run, no state or manifest | Full catalog import | Measured local baseline: 516 batches |
| New branch, valid shared state | Restore newest state, queue factual changes | Zero for an unchanged export |
| State expired, manifest survives | Reconstruct state and consult occurrence mappings | Zero duplicate payloads after approved reconciliation |
| State and manifest expired | Stop for reviewed rebuild | Up to a full catalog; do not silently assume zero |
| Remote failure before acknowledgment | Keep body pending | Retry identical hash, at most one insertion |
| Remote batch missing after pruning | Verify recovery object and resend original hash | One per genuinely missing batch |
| Recovery copy missing or corrupt | Fail recovery and preserve evidence | Zero |

These estimates concern bronze payloads, not run accounting rows or future daily
growth. Daily growth depends on observed changes and has not been measured yet.
The existing workflow still rebuilds on expired state. The stop behavior above is
a proposal and requires an approved workflow and collector increment.

## Alternatives

Discarding acknowledged bodies prevents resend when the database loses a batch.
Rebuilding bodies from current_records cannot reproduce older edits or retirements.
Replacing bronze hashes with semantic hashes violates the current checksum contract
and can erase repeated transitions. All three alternatives are rejected.

## Verification

Fixture tests cover clock independence, changed facts, event ordering, original-hash
recovery, missing objects, tampering and invalid object names. Production integration
is intentionally absent. The helpers alone do not change storage growth.
