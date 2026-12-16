# GitHub Actions runtime review, December 15, 2026

Status: BLOCKED. No action version was changed. The batch explicitly requires
release-page verification for every action before the coordinated migration.
The actions/cache release index, latest-release URL and versioned v5.0.0 and
v6.0.0 release pages were inaccessible through web retrieval. Its README was
available, but it does not replace the requested release-page verification.

| Action | Existing major | Major discovered in its own repository | Release evidence |
| --- | --- | --- | --- |
| checkout | 4 | 7 | [v7.0.0](https://github.com/actions/checkout/releases/tag/v7.0.0) |
| setup-python | 5 | 7 | [v7.0.0](https://github.com/actions/setup-python/releases/tag/v7.0.0) |
| setup-node | 4 | 7 | [v7.0.0](https://github.com/actions/setup-node/releases/tag/v7.0.0) |
| upload-artifact | 4 | 7 | [v7.0.0](https://github.com/actions/upload-artifact/releases/tag/v7.0.0) |
| cache | 4 | 6 in README; release unverified | [README](https://github.com/actions/cache), release pages inaccessible |
| deploy-pages | 4 | 5 | [v5.0.0](https://github.com/actions/deploy-pages/releases/tag/v5.0.0) |
| upload-pages-artifact | 4 | 5 | [v5.0.0](https://github.com/actions/upload-pages-artifact/releases/tag/v5.0.0) |

The opened checkout release blocks checking out fork PRs on pull_request_target
and workflow_run and migrates to ESM. setup-python removes pip-install and
migrates to ESM. setup-node adds cache-key outputs and removes a dummy token
export. None of those inputs is used here. Artifact v7 adds optional direct
single-file uploads: archive=false ignores the supplied artifact name and fails
on multiple files. A migration must preserve ZIP archives and the names used by
state restoration. Pages artifact v5 uses artifact v7 and adds hidden-file
configuration. Pages deploy v5 uses Node 24. Hidden-file behavior and Pages
compatibility need a complete migration check before editing versions.

Release retrieval is external evidence, not local workflow execution. Checkout
credential persistence was hardened separately as part of the security review;
that change does not claim the blocked runtime migration is complete.
