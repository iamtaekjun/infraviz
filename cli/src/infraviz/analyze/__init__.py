"""`infraviz analyze` (SPEC §7): paths, then rules -> findings and analysis coverage.

Pure with respect to its input: same snapshot in, byte-identical paths out.
"""

from __future__ import annotations

from typing import Any

from infraviz.analyze.context import DEFAULT_EPHEMERAL, DEFAULT_MAX_PATHS, AnalysisContext, Note
from infraviz.analyze.paths import PathPlanner, build_path
from infraviz.analyze.planners.ec2_inbound import Ec2Inbound
from infraviz.analyze.planners.lb_inbound import LbInbound
from infraviz.analyze.planners.rds_inbound import RdsInbound
from infraviz.analyze.rules import run_rules
from infraviz.schema.models import Snapshot

PLANNERS: tuple[PathPlanner, ...] = (Ec2Inbound(), LbInbound(), RdsInbound())


def compute_paths(
    snap: Snapshot,
    max_paths: int = DEFAULT_MAX_PATHS,
    ephemeral: tuple[int, int] = DEFAULT_EPHEMERAL,
) -> tuple[list[dict[str, Any]], list[Note]]:
    ctx = AnalysisContext.build(snap, max_paths=max_paths, ephemeral=ephemeral)
    paths = [build_path(ctx, c) for planner in PLANNERS for c in planner.candidates(ctx)]
    unique = {p["id"]: p for p in paths}
    return [unique[k] for k in sorted(unique)], ctx.notes


def analyze(snap: Snapshot, max_paths: int = DEFAULT_MAX_PATHS) -> tuple[Snapshot, list[Note]]:
    paths, notes = compute_paths(snap, max_paths)
    doc = snap.model_dump(mode="json")
    doc["paths"] = paths
    with_paths = Snapshot.model_validate(doc)
    findings, coverage = run_rules(AnalysisContext.build(with_paths, max_paths=max_paths), notes)
    doc["findings"] = findings
    doc["analysis_coverage"] = coverage
    return Snapshot.model_validate(doc), notes
