# Security policy

infraviz reads AWS accounts and writes files that describe them, so two kinds of problems matter most:

- **The tool does something it promises not to**: calls an AWS API outside the allowlist, writes a value that should have been removed (environment variables, secrets), leaves something unredacted at the level you chose, or listens on an address other than 127.0.0.1.
- **The analysis says something is not reachable when it is** (a false "blocked").

## Reporting

Report privately through **GitHub → Security → Report a vulnerability** on this repository. Please do not open a public issue for these.

**Never attach a real snapshot.** Snapshots describe your network. Reproduce the problem with the fake-AWS test builder (`cli/tests/worlds.py`), or describe the configuration in words. If a real file is unavoidable, redact it with `--redact strict` first and check it yourself.

You can expect an acknowledgement within a week. This is a personal project maintained in spare time, so fixes may take longer; reports are credited unless you ask otherwise.

## Supported versions

Only the latest release. infraviz is alpha software and has not yet been verified against real AWS accounts (see `docs/VERIFY.md`).
