# Contributing

Thanks for looking. A few things are different from most projects because infraviz touches AWS accounts.

## Ground rules

- **No new AWS API calls without discussion.** The allowlist (`cli/src/infraviz/allowlist.py`) is the single source of truth for what can be called and for the IAM policy. Open an issue first.
- **No guessing relationships.** If something cannot be established from API fields, record it as `unresolved` instead of matching names or descriptions. Uncertain analysis returns `unknown`, never `pass`.
- **No real account data anywhere**: not in tests, fixtures, issues or screenshots. `make no-real-data` runs in CI and fails on non-fixture account IDs and access keys.
- The design spec is `docs/SPEC.md`; open design questions and decisions are in `docs/QUESTIONS.md` (both in Korean). Behaviour that the spec leaves open gets a question entry, not a silent choice.

## Development

```bash
make setup
cd viewer && pnpm exec playwright install chromium && cd ..
make ci
```

`make ci` must pass: generated-file drift (`make schema`, `make policy`), botocore model check, ruff, mypy (strict for schema/normalize/analyze), oxlint and prettier, Python and viewer tests, Playwright, the size-S performance guard and a pipx install check.

- Scenario tests are named after the spec's scenario IDs (`test_t13_...`) and pin their output with golden files. After an intended change: `cd cli && INFRAVIZ_UPDATE_GOLDEN=1 ../.venv/bin/pytest tests/golden tests/unit`, then read the diff.
- Commits follow Conventional Commits.

## AI assistance

Most of the code was written with Claude Code. Contributions written with AI tools are welcome; you are responsible for understanding and testing what you submit.
