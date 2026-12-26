"""Snapshot schema migration chain (SPEC §4.10).

Each step is a pure function `migrate_{from}_{to}(doc) -> doc` registered in STEPS.
1.0 -> 2.0 is intentionally absent: 1.0 was never released (§13-4).
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

from infraviz.schema.enums import SCHEMA_VERSION

Doc = dict[str, Any]
Step = Callable[[Doc], Doc]

# (from_version, to_version) -> step. Add entries here when the schema changes.
STEPS: dict[tuple[str, str], Step] = {}


class MigrationError(ValueError):
    pass


def major(version: str) -> int:
    return int(version.split(".", 1)[0])


def migrate(doc: Doc, to: str = SCHEMA_VERSION) -> Doc:
    """Return a migrated copy of `doc`. The input is never mutated."""
    current = str(doc.get("schema_version", ""))
    if not current:
        raise MigrationError("schema_version missing")
    out = copy.deepcopy(doc)
    while current != to:
        step = next(((f, t) for (f, t) in STEPS if f == current), None)
        if step is None:
            raise MigrationError(f"no migration path from {current} to {to}")
        out = STEPS[step](out)
        current = step[1]
        out["schema_version"] = current
    return out
