"""Generate schema/snapshot.schema.json and schema/topology.json from the Pydantic models.

Usage: python tools/gen_schema.py [--check]
--check exits 1 if the committed files differ from the generated output (CI drift guard).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from infraviz.schema.diff import SnapshotDiff
from infraviz.schema.models import Snapshot
from infraviz.schema.topology import export_topology

ROOT = Path(__file__).resolve().parent.parent


def _strip_field_titles(node: object) -> object:
    """Drop per-field `title`s (Pydantic adds one per field); model titles stay.

    Field titles carry no information and make generated TS types emit one alias per field.
    """
    if isinstance(node, dict):
        out = {k: _strip_field_titles(v) for k, v in node.items()}
        props = out.get("properties")
        if isinstance(props, dict):
            for prop in props.values():
                if isinstance(prop, dict):
                    prop.pop("title", None)
        return out
    if isinstance(node, list):
        return [_strip_field_titles(v) for v in node]
    return node


def snapshot_schema() -> object:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://infraviz.dev/schema/snapshot-2.0.json",
        **_strip_field_titles(Snapshot.model_json_schema(mode="serialization")),  # type: ignore[dict-item]
    }


def diff_schema() -> object:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://infraviz.dev/schema/diff-1.0.json",
        **_strip_field_titles(SnapshotDiff.model_json_schema(mode="serialization")),  # type: ignore[dict-item]
    }


OUTPUTS = {
    ROOT / "schema" / "snapshot.schema.json": snapshot_schema,
    ROOT / "schema" / "diff.schema.json": diff_schema,
    ROOT / "schema" / "topology.json": export_topology,
}


def render(obj: object) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main() -> int:
    check = "--check" in sys.argv
    drift = []
    for path, build in OUTPUTS.items():
        text = render(build())
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                drift.append(path.relative_to(ROOT))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    if drift:
        print("generated files out of date (run `make schema`):", *drift, sep="\n  ")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
