# Security and dependencies, December 15, 2026

Scope: tracked workflows, ingestion failure reporting, streaming report output,
artifact paths and dependency audit availability. Local secret files were not
opened. This is a source review, not penetration testing or certification.

| Severity | Finding and evidence | Outcome |
| --- | --- | --- |
| Low | Default checkout persisted workflow tokens in several jobs. Workflow steps now explicitly set persist-credentials: false | Fixed. tests/test_workflow_credentials.py enforces all workflow checkouts |
| Medium | Node runtime action migration is incomplete. Release pages for actions/cache could not be verified | BLOCKED. Version changes withheld as required; see ACTIONS_RUNTIME_REVIEW.md |
| Informational | Workflow permissions are contents: read by default. Artifact restoration adds actions: read; only the Pages deploy job has pages: write and id-token: write | Reviewed. No write-all permissions or third-party action was found |
| Informational | Trusted workflow_run paths check the repository, main branch and successful upstream status before restoring artifacts | Reviewed in ml_readiness.yml, publish_web.yml and live_web.yml. No gate relaxed |
| Informational | Daily collection artifacts name public state, public raw records and analytical exports. Streaming artifacts allow only result.json and summary.md, excluding environment files and service logs | Reviewed. Raw public price payloads are not credential files; filesystem secret values were not inspected |
| Informational | Live streaming errors report exception class only. DLQ diagnostics retain fixed reason codes and counts, excluding raw payload and arbitrary reason text | Fixed diagnostics include sanitization tests. Browser HTTP callbacks retain URL paths, excluding query strings |
| Informational | .env.example contains key names with empty values | Verified by a local check without printing values |
| Unknown | Python advisory scan cannot execute: pip_audit is not installed in the available environment; external package resolution is unavailable | BLOCKED. No claim of zero Python vulnerabilities |
| Unknown | npm audit cannot contact registry.npmjs.org and returns ENOTFOUND | BLOCKED. No npm dependency or lockfile was changed |

The optional Kroger job still requires explicit enablement. Its zero-event path
now fails loudly, preserving the distinction between a disabled integration and
a successful collection. No credentials were echoed or copied to review artifacts.
The report does not assert that every possible runtime log is secret-free.

Run the missing advisory checks in an environment with package-registry access:

```powershell
python -m pip_audit
npm --prefix apps/web audit --json
```

Keep npm remediation outside this batch as requested. Any dependency remediation
must preserve scientific reproducibility and pass the original readiness gates.
