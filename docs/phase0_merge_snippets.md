# Phase 0 merge snippets

These snippets are merge instructions. The target files are not replaced.

## docs/ASSUMPTIONS.md

Append the following section:

```markdown
## Phase 0 collection assumptions (2026-12-02)

1. Product prices require a store context, supplied as `filter.locationId`. Product
   search uses `filter.term`, `filter.limit` and `filter.start`. The official
   Kroger Public APIs collection documents these names and the location requirement:
   https://www.postman.com/kroger/the-kroger-co-s-public-workspace/request/cx3ttq9/product-list
   The crawler retains its existing one-based start convention (unverified).
   The developer portal product reference could not be read in this environment:
   https://developer.kroger.com/reference/products (unverified public API details).
2. ZIP discovery uses `GET https://api.kroger.com/v1/locations` with
   `filter.zipCode.near` and `filter.limit`, as shown in Kroger's official
   Knowledge Check Answers collection on Postman. It returns a bounded discovery
   list, not an exhaustive census of nearby stores. Radius and location pagination
   parameters are unverified and are not sent.
3. Product OAuth requests retain `product.compact` (scope unverified against
   readable official documentation). Locations reuse that bearer
   token. Whether Locations requires an additional scope is unverified:
   https://developer.kroger.com/reference/locations
   https://developer.kroger.com/documentation/public/security/guides-oauth
   No invented `location.*` scope is requested.
4. Products and Locations numeric rate limits and reset semantics are unverified
   against readable official documentation:
   https://developer.kroger.com/reference/api-basics
   HTTP 429 fails the affected category. There is no automatic retry loop.
   Each store has at most five pages per category by default. This is a bounded
   sample, not complete catalog coverage. A single authorization retry can repeat
   those pages.
5. Permission to retain history and publish derived results is unverified:
   https://developer.kroger.com/documentation/public/acceptable-use
   https://developer.kroger.com/reference/acceptable-use
   Implementation does not establish permission under the developer agreement.
6. Bronze bodies are observation envelopes containing unchanged product records
   plus source, category, region and fetched_at. Including store and observation
   time prevents equal product lists at different stores or on different days
   from collapsing under the required SHA-256 primary key. Replaying the exact
   same envelope remains idempotent. byte_size counts uncompressed UTF-8 bytes.
7. Local landing precedes the database transaction. Each category transaction
   inserts its bronze envelope and increments the run's committed counters.
   Run status is success, partial, failed or running. A worker killed before
   finalization can leave a running record; committed batch counts survive.
8. Kafka replay preserves the original fetched_at and region. It is at least
   once. Consumers must deduplicate using source_sha256 and event identity.
9. psycopg uses the existing compatible range `psycopg[binary]>=3.2,<4.0`.
   The lower-bound release exists on PyPI:
   https://pypi.org/project/psycopg/3.2.0/
   Transaction behavior is documented by the project:
   https://www.psycopg.org/psycopg3/docs/basic/transactions.html
   No new exact package pins are introduced.
```

## docs/DATA_CONTRACT.md

Merge these rows into the Kafka event field table:

```markdown
| `region` | string | No | Defaults to `unknown`; store observations use `kroger:<locationId>`. |
| `is_synthetic` | boolean | No | Defaults to `false`; synthetic generators must set `true`. |
```

Append this note to the Kafka event section:

```markdown
Bronze replay preserves the observation timestamp and provenance. The digest
identifies the uncompressed observation envelope, whose gzipped bytes are stored
in bronze_raw_payloads.body_gz. Delivery is at least once. Downstream consumers
must distinguish stores and deduplicate exact event replays. Kafka keys remain
external_sku for compatibility.
```

## pyproject.toml

Merge this dependency into the existing ingestion extra. It is already present
in the api extra, so the daily workflow works before this merge:

```toml
    "psycopg[binary]>=3.2,<4.0",
```
