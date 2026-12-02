# Owner Engineering and Style Rules (CLAUDE.md)

Every contributor and AI coding tool working in this repository must follow these rules.

## Comments and Prose

- No decorative comments. Never use divider lines such as `# ===`, `# ---`, `# ***`, or any repeated character as a separator.
- Comments must carry meaning. Explain why, not what the next line obviously does.
- Describe present behavior, never edit history. Avoid before and after or old and new phrasing. Write `# drops rows whose unit cannot be parsed`, not `# changed to drop bad rows`.
- No em dashes and no dashes used as punctuation in any prose: code comments, commit messages, docs, README, UI copy, ADRs, and replies. Use a period, comma, colon, or parentheses. Hyphens inside compound words and ranges written as "2 to 3" are acceptable.
- No emoji anywhere: not in the UI, chart labels, README, docs, commit messages, or code. No unicode pictographs either (U+1F000 to U+1FAFF, U+2600 to U+27BF, U+FE0F). Run `node scripts/check_no_emoji.mjs` before finishing.

## Security

- Never hardcode secrets, API keys, tokens, or credentials. Read them from environment variables or a secret manager.
- Never echo a secret in a reply, log, scratch file, fixture, or artifact. If a value looks sensitive, do not display or persist it.
- Keep `.env.example` strictly to key names with empty values.

## Engineering Discipline

- Think before coding. State assumptions. When two interpretations exist, pick one, document why, and record it in `docs/ASSUMPTIONS.md`.
- Simplicity first. Avoid unrequested features, abstractions, or configuration. Avoid error handling for impossible cases.
- Surgical ports. Port legacy logic faithfully and keep unrelated code untouched. Mention dead code instead of deleting it silently.
- Goal driven. Every ported or new core function gets a test that fails without it and passes with it.
- Typed stubs over fake implementations. Unimplemented phases must define full signatures, Pydantic or dataclass types, contract docstrings, reference pointers, and `raise NotImplementedError("phase N: ...")`. Never return fake numbers from a stub.
- Sample data honesty. Fictional brands only in mock UI data, paired with a persistent "Sample data" banner until the real API is connected.

## Git Conventions

- The sole author of commits is An Nguyen. Never add `Co-Authored-By` or any AI co-author line.
- Always ask the repo owner before committing or pushing.
- Read the author email from local git config. Never hardcode an email address anywhere in the repository.

## Journey Log

`JOURNEY.md` at the repo root is a private, git ignored log of how the project evolved. Keep it up to date automatically, without being asked.

- After every finished task, append an entry before ending the turn. This covers each decision (what was chosen, why, what was rejected), each change of direction, and each error found and fixed.
- For an error, record the symptom, the root cause, the fix, and how the fix was verified. This includes wrong forecasts, bad numbers, failed tests, data bugs, and leakage findings.
- Entries are appended at the bottom under a date heading. Use the fields `Type`, `What`, `Why`, `Result`. Keep each entry short and factual.
- Claims that came from an outside tool and were not verified locally must be marked as unverified.
- Never put secrets, keys, or personal data in the log. The same prose rules as the rest of this file apply: no em dashes, no emoji.
- `JOURNEY.md` is never committed. If it appears in `git status`, fix `.gitignore`.
