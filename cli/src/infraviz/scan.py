"""`infraviz scan` pipeline: identity -> regions -> collect -> normalize -> snapshot (SPEC §5)."""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import infraviz
from infraviz.allowlist import ALLOWLIST
from infraviz.collectors import ec2, ecs, elbv2, lambda_, rds, s3, sts
from infraviz.collectors.base import CallFailed, Clock, CollectContext, iso
from infraviz.normalize import normalize, prefix_lists
from infraviz.schema.enums import CollectionStatus, ErrorClass, NodeType
from infraviz.schema.models import CollectionOperation, CollectionSummary, Snapshot
from infraviz.session import GuardedSession, sdk_versions

log = logging.getLogger("infraviz.scan")

SERVICES = ("ec2", "elbv2", "rds", "ecs", "lambda", "s3")
REGIONAL_COLLECTORS = {
    "ec2": ec2.collect,
    "elbv2": elbv2.collect,
    "rds": rds.collect,
    "ecs": ecs.collect,
    "lambda": lambda_.collect,
}
# Collection summary -> node types that depend on it (SPEC §4.9 affected_node_types).
AFFECTED_NODE_TYPES: dict[str, list[NodeType]] = {
    "ec2": [
        NodeType.VPC,
        NodeType.AZ,
        NodeType.SUBNET,
        NodeType.INTERNET_GATEWAY,
        NodeType.EGRESS_ONLY_INTERNET_GATEWAY,
        NodeType.NAT_GATEWAY,
        NodeType.VPC_ENDPOINT,
        NodeType.ROUTE_TABLE,
        NodeType.NETWORK_ACL,
        NodeType.SECURITY_GROUP,
        NodeType.ENI,
        NodeType.EC2_INSTANCE,
    ],
    "elbv2": [NodeType.LOAD_BALANCER, NodeType.TARGET_GROUP],
    "rds": [NodeType.RDS_INSTANCE],
    "ecs": [NodeType.ECS_CLUSTER, NodeType.ECS_SERVICE],
    "lambda": [NodeType.LAMBDA_FUNCTION],
    "s3": [NodeType.S3_BUCKET],
    "s3control": [NodeType.ACCOUNT],
    "sts": [],
}
OPTED_IN = ("opt-in-not-required", "opted-in")
_PRIORITY = {
    CollectionStatus.FAILED: 4,
    CollectionStatus.PARTIAL: 3,
    CollectionStatus.SUCCESS: 2,
    CollectionStatus.NOT_APPLICABLE: 1,
    CollectionStatus.SKIPPED: 0,
}


class ScanError(RuntimeError):
    """Fatal scan failure (exit 2)."""


@dataclass
class ScanOptions:
    regions: list[str] | None = None  # None = session region; ["all"] = every enabled region
    services: list[str] = field(default_factory=lambda: list(SERVICES))
    vpc_ids: list[str] = field(default_factory=list)
    tags: dict[str, str] = field(default_factory=dict)
    max_workers: int = 4


def summarize_status(statuses: list[CollectionStatus]) -> CollectionStatus:
    """failed > partial > success > not_applicable > skipped; skipped/n.a. only when alone."""
    real = [
        s for s in statuses if s not in (CollectionStatus.SKIPPED, CollectionStatus.NOT_APPLICABLE)
    ]
    pool = real or statuses
    return max(pool, key=lambda s: _PRIORITY[s])


def summarize(ops: list[CollectionOperation]) -> list[CollectionSummary]:
    groups: dict[tuple[str, str | None], list[CollectionStatus]] = {}
    for op in ops:
        groups.setdefault((op.service, op.region), []).append(op.status)
    return [
        CollectionSummary(
            service=svc,
            region=region,
            status=summarize_status(statuses),
            affected_node_types=AFFECTED_NODE_TYPES.get(svc, []),
        )
        for (svc, region), statuses in sorted(
            groups.items(), key=lambda k: (k[0][0], k[0][1] or "")
        )
    ]


def _ops_of(service: str) -> list[str]:
    return [a.operation for a in ALLOWLIST if a.service == service]


def _identity(ctx: CollectContext, home: str) -> tuple[str, str]:
    result = sts.caller_identity(ctx, home)
    if isinstance(result, CallFailed):
        raise ScanError(f"sts:GetCallerIdentity failed ({result.error_code})")
    return result


def _target_regions(ctx: CollectContext, home: str, wanted: list[str] | None) -> list[str]:
    info = ec2.describe_regions(ctx, home)
    if info is None:
        if wanted == ["all"]:
            log.warning("DescribeRegions failed; scanning only %s", home)
            return [home]
        return wanted or [home]
    enabled = sorted(r["RegionName"] for r in info if r.get("OptInStatus") in OPTED_IN)
    disabled = {r["RegionName"] for r in info if r.get("OptInStatus") not in OPTED_IN}
    requested = enabled if wanted == ["all"] else (wanted or [home])
    if wanted == ["all"]:
        skipped = sorted(disabled)
    else:
        skipped = sorted(r for r in requested if r in disabled)
    for region in skipped:
        for svc in REGIONAL_COLLECTORS:
            for op in _ops_of(svc):
                ctx.mark(
                    svc,
                    region,
                    op,
                    CollectionStatus.SKIPPED,
                    detail="region is not opted in",
                    error_class=ErrorClass.REGION_DISABLED,
                )
    return [r for r in requested if r not in disabled]


def _collect_region(ctx: CollectContext, region: str, services: list[str]) -> None:
    for svc, fn in REGIONAL_COLLECTORS.items():
        if svc in services:
            fn(ctx, region)


def run_scan(
    session: GuardedSession,
    options: ScanOptions,
    clock: Clock | None = None,
    dump_dir: Path | None = None,
    timings: dict[str, float] | None = None,
) -> Snapshot:
    """`timings`, when given, receives seconds spent per phase (perf measurement, §10.5)."""
    t0 = time.perf_counter()
    ctx = CollectContext(session, clock=clock, dump_dir=dump_dir)
    home = session.region_name
    if not home:
        raise ScanError("no region configured; pass --regions or set AWS_REGION")
    started = ctx.clock()
    account, partition = _identity(ctx, home)
    regions = _target_regions(ctx, home, options.regions)
    raw = ctx.raw
    raw.account_id, raw.partition, raw.regions = account, partition, regions

    for svc in SERVICES:
        if svc in options.services:
            continue
        for region in [None] if svc == "s3" else regions:
            for op in _ops_of(svc):
                ctx.mark(svc, region, op, CollectionStatus.SKIPPED, detail="excluded by --services")

    with ThreadPoolExecutor(max_workers=options.max_workers) as pool:
        futures = [pool.submit(_collect_region, ctx, r, options.services) for r in regions]
        for f in futures:
            f.result()  # re-raises ForbiddenOperationError and programming errors
    if "s3" in options.services:
        s3.collect(ctx, home, regions)
        s3.collect_account_bpa(ctx, home, account)

    t1 = time.perf_counter()
    graph = normalize(raw, ctx.collected_at, ctx.status_of)
    for service, region, op, text in graph.notes:
        ctx.note(service, region, op, text)
    ops = ctx.operations()
    doc: dict[str, Any] = {
        "schema_version": "2.0",
        "metadata": {
            "tool_version": infraviz.__version__,
            "generated_at": iso(started),
            "account_id": account,
            "partition": partition,
            "redaction": {"level": "none", "salt_fingerprint": None, "notes": []},
            "sdk": sdk_versions(),
            "scope": {
                "pre_collection": {"regions": regions, "services": sorted(options.services)},
                "default_view": {"vpc_ids": sorted(options.vpc_ids), "tags": options.tags},
                "trimmed": False,
            },
        },
        "collection": {
            "operations": [o.model_dump(mode="json") for o in ops],
            "summary": [s.model_dump(mode="json") for s in summarize(ops)],
        },
        "nodes": [graph.nodes[k] for k in sorted(graph.nodes)],
        "relationships": [graph.rels[k] for k in sorted(graph.rels)],
        "unresolved": [graph.unresolved[k] for k in sorted(graph.unresolved)],
        "prefix_lists": prefix_lists(raw),
    }
    snap = Snapshot.model_validate(doc)
    if timings is not None:
        timings["collect"] = t1 - t0
        timings["normalize"] = time.perf_counter() - t1
    return snap


def exit_code(snap: Snapshot) -> int:
    bad = (CollectionStatus.FAILED, CollectionStatus.PARTIAL)
    return 1 if any(op.status in bad for op in snap.collection.operations) else 0


def failure_hints(snap: Snapshot) -> list[str]:
    """Post-scan guidance (SPEC §4.9)."""
    hints = []
    failed = [
        o
        for o in snap.collection.operations
        if o.error_class is not None
        and o.status in (CollectionStatus.FAILED, CollectionStatus.PARTIAL)
    ]
    if any(o.error_class == ErrorClass.NETWORK for o in failed):
        hints.append("Some collection failed due to network errors; re-running is recommended.")
    actions = sorted(
        {
            o.required_iam_action
            for o in failed
            if o.error_class == ErrorClass.PERMISSION and o.required_iam_action
        }
    )
    if actions:
        hints.append("Missing IAM permissions: " + ", ".join(actions))
    return hints
