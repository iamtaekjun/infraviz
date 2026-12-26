"""Rule contract (SPEC §7.8). Rules are pure: no AWS, no I/O, no clock, no randomness.

The engine owns everything rules must not get wrong: coverage per region, confidence,
stable finding IDs, sorting, and the `produces` check.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Protocol

from infraviz.analyze.confidence import ConfidenceInput
from infraviz.analyze.context import AnalysisContext
from infraviz.schema.enums import Category, DecisionBasis, ExposureType, NodeType, Severity
from infraviz.schema.models import Path

LIMIT_CONFIG = (
    "Configuration-based result: OS firewalls, listening processes and application "
    "authentication are not checked."
)
LIMIT_POLICY = "Object-level permissions and KMS key policies are not evaluated."


@dataclass(frozen=True)
class RuleSpec:
    rule_id: str
    version: int
    title: str
    requires_operations: tuple[tuple[str, str], ...]
    requires_node_types: tuple[NodeType, ...]
    uses_planners: tuple[str, ...]
    produces: tuple[tuple[Category, ExposureType], ...]
    verify_dependencies: tuple[str, ...]


@dataclass
class Draft:
    """What a rule returns; the engine turns it into a Finding."""

    category: Category
    exposure_type: ExposureType
    severity: Severity
    resource_ids: list[str]
    title: str
    basis: DecisionBasis
    region: str | None
    path: Path | None = None
    description: str = ""
    decisive_hops: list[str] = field(default_factory=list)
    unknown_hops: list[str] = field(default_factory=list)
    failed_hops: list[str] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    missing_data: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    confidence: ConfidenceInput = field(default_factory=ConfidenceInput)


class Rule(Protocol):
    spec: RuleSpec

    def evaluate(self, ctx: AnalysisContext) -> list[Draft]: ...


class ProducesViolation(AssertionError):
    """A rule emitted a (category, exposure_type) it did not declare (SPEC §7.8-5)."""


def finding_id(spec: RuleSpec, d: Draft) -> str:
    # Category is part of the key: one path can yield an exposure (pass ports) and a potential
    # exposure (unknown ports) with otherwise identical inputs (docs/QUESTIONS.md Q-027).
    raw = json.dumps(
        [
            spec.rule_id,
            spec.version,
            d.exposure_type.value,
            d.category.value,
            sorted(d.resource_ids),
            d.path.id if d.path else None,
        ],
        separators=(",", ":"),
    )
    return "finding:" + hashlib.sha256(raw.encode()).hexdigest()[:16]


def lower(severity: Severity) -> Severity:
    order = [Severity.HIGH, Severity.MEDIUM, Severity.LOW, Severity.INFO]
    return order[min(order.index(severity) + 1, len(order) - 1)]
