"""Rule engine (SPEC §7.8): coverage per region, confidence, stable IDs, `produces` check."""

from __future__ import annotations

import dataclasses
from typing import Any

from infraviz.analyze.confidence import assess
from infraviz.analyze.context import AnalysisContext, Note
from infraviz.analyze.rules.base import (
    LIMIT_CONFIG,
    Draft,
    ProducesViolation,
    Rule,
    RuleSpec,
    finding_id,
)
from infraviz.analyze.rules.network import Net001, Net002, Net003, Net004, Net005, Net006, Net007
from infraviz.analyze.rules.s3 import S3001, S3002
from infraviz.schema.enums import (
    Category,
    CollectionStatus,
    CoverageReason,
    CoverageStatus,
    ExposureType,
)
from infraviz.verify_status import unverified

RULES: tuple[Rule, ...] = (
    Net001(),
    Net002(),
    Net003(),
    Net004(),
    Net005(),
    Net006(),
    Net007(),
    S3001(),
    S3002(),
)

# Never evaluated, whatever the account looks like (SPEC §7.10 fixed_scope).
FIXED_SCOPE: tuple[tuple[str, str], ...] = (
    ("SCOPE-LAMBDA-URL", "Lambda function URLs"),
    ("SCOPE-API-GATEWAY", "API Gateway"),
    ("SCOPE-CLOUDFRONT", "CloudFront"),
    ("SCOPE-RESOURCE-POLICY", "Resource-policy access (SQS, SNS, KMS, ...)"),
    ("SCOPE-S3-ACCESS-POINT", "S3 Access Points"),
    ("SCOPE-BEYOND-TGW", "Paths beyond VPC peering or Transit Gateway"),
    ("SCOPE-GWLB", "Gateway Load Balancer inspection paths"),
    ("SCOPE-OS-APP", "Operating system and application layer"),
    ("SCOPE-CLB", "Classic Load Balancer"),
    ("SCOPE-RDS-IPV6", "RDS IPv6 paths"),
    ("SCOPE-RULE-SHADOWING", "Listener rule priority shadowing"),
    ("SCOPE-NLB-ATTRIBUTES", "NLB cross-zone and client IP preservation"),
    ("SCOPE-OTHER-PATH-TYPES", "Internet outbound, internal and service path types"),
)
# Planner notes -> the rule whose coverage they affect.
NOTE_RULE = {
    "unsupported_protocol": "NET-001",
    "path_limit": "NET-002",
    "fixed_scope": "NET-002",
    "unsupported_resource": "NET-003",
}
_RANK = {
    CoverageStatus.EVALUATED: 0,
    CoverageStatus.PARTIALLY_EVALUATED: 1,
    CoverageStatus.NOT_EVALUATED: 2,
}


def _op_status(
    ctx: AnalysisContext, service: str, region: str | None, operation: str
) -> CollectionStatus:
    for key in ((service, region, operation), (service, None, operation)):
        if key in ctx.status:
            return ctx.status[key]
    return CollectionStatus.NOT_APPLICABLE


def region_coverage(
    ctx: AnalysisContext, spec: RuleSpec, region: str | None
) -> tuple[CoverageStatus, CoverageReason | None, str | None]:
    failed, partial = [], []
    for service, op in spec.requires_operations:
        st = _op_status(ctx, service, region, op)
        if st == CollectionStatus.FAILED:
            failed.append(f"{service}:{op}")
        elif st == CollectionStatus.PARTIAL:
            partial.append(f"{service}:{op}")
    if failed:
        return (
            CoverageStatus.NOT_EVALUATED,
            CoverageReason.REQUIRED_OPERATION_FAILED,
            f"{', '.join(failed)} failed",
        )
    if partial:
        return (
            CoverageStatus.PARTIALLY_EVALUATED,
            CoverageReason.REQUIRED_OPERATION_PARTIAL,
            f"{', '.join(partial)} partially collected",
        )
    return CoverageStatus.EVALUATED, None, None


def _finding(ctx: AnalysisContext, spec: RuleSpec, d: Draft, partial: bool) -> dict[str, Any]:
    trimmed = ctx.snap.metadata.scope.trimmed
    conf_in = dataclasses.replace(
        d.confidence,
        partial_collection=partial,
        trimmed=trimmed,
        unverified=bool(unverified(spec.verify_dependencies)),
    )
    confidence, applied = assess(conf_in)
    limitations = list(d.limitations)
    if (
        d.category == Category.CONFIGURATION_EXPOSURE
        and d.exposure_type == ExposureType.NETWORK_REACHABILITY
        and LIMIT_CONFIG not in limitations
    ):
        limitations.append(LIMIT_CONFIG)
    if trimmed:
        limitations.append("trimmed snapshot: computed on what is left after trimming")
    return {
        "id": finding_id(spec, d),
        "rule_id": spec.rule_id,
        "rule_version": spec.version,
        "category": d.category.value,
        "exposure_type": d.exposure_type.value,
        "severity": d.severity.value,
        "confidence": confidence.value,
        "resource_ids": sorted(set(d.resource_ids)),
        "path_id": d.path.id if d.path else None,
        "title": d.title,
        "description": d.description,
        "decision": {
            "basis": d.basis.value,
            "decisive_hops": d.decisive_hops,
            "unknown_hops": d.unknown_hops,
            "failed_hops": d.failed_hops,
            "confidence_rules_applied": applied,
        },
        "evidence": d.evidence,
        "missing_data": d.missing_data,
        "limitations": limitations,
    }


def run_rules(
    ctx: AnalysisContext, notes: list[Note], rules: tuple[Rule, ...] = RULES
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    regions: list[str | None] = list(ctx.snap.metadata.scope.pre_collection.regions) or [None]
    findings: dict[str, dict[str, Any]] = {}
    coverage: dict[tuple[str, str | None], dict[str, Any]] = {}
    for rule in rules:
        spec = rule.spec
        status = {r: region_coverage(ctx, spec, r) for r in [*regions, None]}
        for r in regions:
            st, reason, detail = status[r]
            coverage[(spec.rule_id, r)] = {
                "rule_id": spec.rule_id,
                "region": r,
                "status": st.value,
                "reason_code": reason.value if reason else None,
                "detail": detail,
            }
        for d in rule.evaluate(ctx):
            if (d.category, d.exposure_type) not in spec.produces:
                raise ProducesViolation(
                    f"{spec.rule_id} produced {d.category.value} x {d.exposure_type.value}"
                )
            if d.category == Category.CONFIGURATION_EXPOSURE and d.unknown_hops:
                raise ProducesViolation(f"{spec.rule_id}: exposure with unknown hops")
            st, _, _ = status.get(d.region, status[None])
            if st == CoverageStatus.NOT_EVALUATED:
                continue  # the rule does not run where its inputs failed (§7.8-4)
            f = _finding(ctx, spec, d, st == CoverageStatus.PARTIALLY_EVALUATED)
            findings[f["id"]] = f
    for note in notes:
        rule_id = NOTE_RULE.get(note.reason, "NET-001")
        key = (rule_id, note.region)
        entry = coverage.get(key)
        lowered = CoverageStatus.PARTIALLY_EVALUATED
        if entry is None or _RANK[CoverageStatus(entry["status"])] < _RANK[lowered]:
            coverage[key] = {
                "rule_id": rule_id,
                "region": note.region,
                "status": lowered.value,
                "reason_code": note.reason,
                "detail": note.detail,
            }
        else:
            entry["detail"] = "; ".join(x for x in (entry["detail"], note.detail) if x)
    for scope_id, label in FIXED_SCOPE:
        coverage[(scope_id, None)] = {
            "rule_id": scope_id,
            "region": None,
            "status": CoverageStatus.NOT_EVALUATED.value,
            "reason_code": CoverageReason.FIXED_SCOPE.value,
            "detail": label,
        }
    return (
        [findings[k] for k in sorted(findings)],
        [coverage[k] for k in sorted(coverage, key=lambda k: (k[0], k[1] or ""))],
    )
