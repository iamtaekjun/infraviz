"""Deterministic confidence (SPEC §7.2).

Start at high, apply every matching rule, keep the lowest result.
"""

from __future__ import annotations

from dataclasses import dataclass

from infraviz.schema.enums import Confidence

CONF_DERIVED_EVIDENCE = "CONF-DERIVED-EVIDENCE"
CONF_UNKNOWN_1 = "CONF-UNKNOWN-1"
CONF_UNKNOWN_N = "CONF-UNKNOWN-N"
CONF_PARTIAL_COLLECTION = "CONF-PARTIAL-COLLECTION"
CONF_APPLIANCE_ROUTE = "CONF-APPLIANCE-ROUTE"
CONF_TRIMMED = "CONF-TRIMMED"
CONF_UNVERIFIED = "CONF-UNVERIFIED"
CONF_ATTRIBUTE_UNKNOWN = "CONF-ATTRIBUTE-UNKNOWN"

RULES: dict[str, Confidence] = {
    CONF_DERIVED_EVIDENCE: Confidence.MEDIUM,
    CONF_UNKNOWN_1: Confidence.MEDIUM,
    CONF_UNKNOWN_N: Confidence.LOW,
    CONF_PARTIAL_COLLECTION: Confidence.MEDIUM,
    CONF_APPLIANCE_ROUTE: Confidence.LOW,
    CONF_TRIMMED: Confidence.LOW,
    CONF_UNVERIFIED: Confidence.MEDIUM,
    CONF_ATTRIBUTE_UNKNOWN: Confidence.MEDIUM,
}
_ORDER = [Confidence.HIGH, Confidence.MEDIUM, Confidence.LOW]


@dataclass(frozen=True)
class ConfidenceInput:
    derived_decisive_evidence: bool = False
    unknown_hops: int = 0
    partial_collection: bool = False
    appliance_route: bool = False
    trimmed: bool = False
    unverified: bool = False
    attribute_unknown: bool = False


def assess(i: ConfidenceInput) -> tuple[Confidence, list[str]]:
    applied = []
    if i.derived_decisive_evidence:
        applied.append(CONF_DERIVED_EVIDENCE)
    if i.unknown_hops == 1:
        applied.append(CONF_UNKNOWN_1)
    if i.unknown_hops >= 2:
        applied.append(CONF_UNKNOWN_N)
    if i.partial_collection:
        applied.append(CONF_PARTIAL_COLLECTION)
    if i.appliance_route:
        applied.append(CONF_APPLIANCE_ROUTE)
    if i.trimmed:
        applied.append(CONF_TRIMMED)
    if i.unverified:
        applied.append(CONF_UNVERIFIED)
    if i.attribute_unknown:
        applied.append(CONF_ATTRIBUTE_UNKNOWN)
    level = max((RULES[a] for a in applied), key=_ORDER.index, default=Confidence.HIGH)
    return level, applied
