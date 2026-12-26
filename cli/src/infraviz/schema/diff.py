"""Snapshot diff file (SPEC §8.8). The spec leaves the format open; this model is the contract
between `infraviz diff` and the viewer (docs/QUESTIONS.md Q-030)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

DIFF_VERSION = "1.0"


class ChangeClass(StrEnum):
    """Priority order of SPEC §8.8 (exposure changes first)."""

    EXPOSURE_CHANGE = "exposure_change"
    RESOURCE_ADDED = "resource_added"
    RESOURCE_REMOVED = "resource_removed"
    CONTAINMENT_CHANGED = "containment_changed"
    ATTACHMENT_CHANGED = "attachment_changed"
    TRAFFIC_CHANGED = "traffic_changed"
    RULE_CHANGED = "rule_changed"
    PROPERTY_CHANGED = "property_changed"


class _M(BaseModel):
    model_config = ConfigDict(extra="ignore")


class SnapshotRef(_M):
    account_id: str
    generated_at: str
    schema_version: str
    redaction_level: str
    salt_fingerprint: str | None
    # Two scans in the same second share generated_at; counts tell them apart for the viewer.
    node_count: int
    relationship_count: int


class Change(_M):
    id: str
    classification: ChangeClass
    subject: str  # node, relationship, finding or path id
    node_type: str | None = None
    summary: str
    before: Any = None
    after: Any = None
    impact: list[str] = Field(default_factory=list)  # 1-hop affected node ids (SPEC §8.8)
    volatile: bool = False


class ReplacementCandidate(_M):
    """Removed + added resources that look like a replacement. Display grouping only."""

    removed: str
    added: str
    node_type: str
    name: str
    heuristic: bool = True


class SnapshotDiff(_M):
    diff_version: str = DIFF_VERSION
    old: SnapshotRef
    new: SnapshotRef
    changes: list[Change] = Field(default_factory=list)
    volatile_changes: list[Change] = Field(default_factory=list)
    replacement_candidates: list[ReplacementCandidate] = Field(default_factory=list)
