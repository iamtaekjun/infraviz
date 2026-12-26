"""Fail if a tracked file looks like it contains real AWS data (CI guard).

Real scan output may be saved under any name with `--out`, so .gitignore alone is not enough.
Allowed account IDs are the fictional ones used by fixtures, moto and docs.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ALLOWED_ACCOUNTS = {"123456789012", "000000000000"}
# Standalone 12-digit runs only: a run inside a hex hash ("f03d855640380113") is not an account.
ACCOUNT_RE = re.compile(r"(?<![\w.])\d{12}(?![\w.])")
ACCESS_KEY_RE = re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")
SKIP_SUFFIXES = (".lock", "pnpm-lock.yaml", ".png", ".svg")


def main() -> int:
    files = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    problems = []
    for path in files:
        if path.endswith(SKIP_SUFFIXES):
            continue
        try:
            text = Path(path).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        for m in ACCOUNT_RE.finditer(text):
            if m.group() not in ALLOWED_ACCOUNTS:
                line = text.count("\n", 0, m.start()) + 1
                problems.append(f"{path}:{line}: 12-digit number {m.group()} (AWS account ID?)")
        for m in ACCESS_KEY_RE.finditer(text):
            problems.append(f"{path}: access key pattern {m.group()[:8]}...")
    for p in problems:
        print(p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
