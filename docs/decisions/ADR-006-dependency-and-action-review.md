# ADR 006: Dependency consolidation and action runtime proposal

Status: Proposed. No dependency or workflow change applied.

## Dependency review

Local source search finds no explicit SOCKS proxy configuration or proxy-specific
tests in services, scripts or tests. The base requirement currently enables
httpx[socks]. Recommend httpx with the same version range unless an owner-supplied
SOCKS deployment requirement justifies the extra. Environment-configured proxies
are possible, so absence of explicit code is not proof no user needs it.

Psycopg is already declared under api. Collection installation currently needs
both ingestion and api. Moving the same compatible psycopg range into ingestion
requires approval. The streaming container has a separate requirements file with
Spark-provided PySpark, whereas root extras use broader ranges. Do not silently
apply container pins to every host environment.

CI already installs services/streaming/requirements-test.txt. The local attempt
failed DNS resolution and installed nothing. One pure shingle test passed; two
actual datasketch tests remain skipped and unverified. This is not acceptance of
their real-library requirement. Production ML extras are absent as well.

## Draft action substitutions

Official action.yml files at these refs declare runs.using node24, checked read-only
on December 3, 2026. This is source verification, not an executed workflow test.
These are minimum reviewed major substitutions, not a claim they are latest.

| Current reference | Proposed reference | Official declaration |
| --- | --- | --- |
| actions/checkout@v4 | actions/checkout@v5 | [action.yml](https://github.com/actions/checkout/blob/v5/action.yml) |
| actions/setup-python@v5 | actions/setup-python@v6 | [action.yml](https://github.com/actions/setup-python/blob/v6/action.yml) |
| actions/setup-node@v4 | actions/setup-node@v5 | [action.yml](https://github.com/actions/setup-node/blob/v5/action.yml) |
| actions/upload-artifact@v4 | actions/upload-artifact@v6 | [action.yml](https://github.com/actions/upload-artifact/blob/v6/action.yml) |

The setup-node v5 draft should explicitly set package-manager-cache: false to keep
automatic caching from expanding the current behavior. Keep the configured Node 22
application version, Python 3.11, cron, workflow gates, permissions, state restoration,
artifact names, paths and retention values unchanged. The action runtime is distinct
from the installed application Node version. Confirm runner compatibility and resolve
reviewed immutable commit pins before applying a production change.

Review CI first in an approved branch without dispatching collection. A collector
smoke run requires separate authorization and a write budget. Retain restored state:
an unchanged catalog should queue zero payloads; missing state can queue the measured
516-batch baseline. Never trigger a full rebuild just to test the runtime warning.

## Documentation and removal request

Collection, simulation and streaming contracts are maintained in ASSUMPTIONS.md,
DATA_CONTRACT.md, OPERATIONS.md and PHASE2_OPERATIONS.md. The three phase merge
snippet files remain present pending permission to remove them. Dependency and
workflow snippets are proposals, not executed instructions or current configuration.

The tracked apps/web/tsconfig.tsbuildinfo is a generated build cache. Consider removing
it in an approved hygiene change. It is not part of the proposed source increment.
