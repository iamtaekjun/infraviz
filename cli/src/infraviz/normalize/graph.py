"""In-memory graph assembled by the normalizers, validated into the Snapshot model at the end."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from infraviz.normalize import ids
from infraviz.normalize.evidence import EvidenceFactory
from infraviz.schema.enums import CollectionStatus, RelationshipKind
from infraviz.schema.topology import RELATIONSHIP_RULES


def tag_dict(tags: list[dict[str, Any]] | None) -> dict[str, str]:
    return {t["Key"]: t.get("Value", "") for t in tags or []}


def display_name(tags: dict[str, str], *fallbacks: str | None) -> str:
    """Name tag > resource name > resource ID (SPEC §4.2)."""
    if tags.get("Name"):
        return tags["Name"]
    return next(f for f in fallbacks if f)


@dataclass
class Graph:
    account: str
    partition: str
    ev: EvidenceFactory
    status: Any  # Callable[[service, region, Operation], CollectionStatus]
    nodes: dict[str, dict[str, Any]] = field(default_factory=dict)
    rels: dict[str, dict[str, Any]] = field(default_factory=dict)
    unresolved: dict[str, dict[str, Any]] = field(default_factory=dict)
    notes: list[tuple[str, str | None, str, str]] = field(default_factory=list)
    # (region, short id) -> node id. Lets lookups survive ARN owner differences.
    short: dict[tuple[str | None, str], str] = field(default_factory=dict)

    def ok(self, service: str, region: str | None, operation: str) -> bool:
        return bool(self.status(service, region, operation) == CollectionStatus.SUCCESS)

    def lookup(self, region: str | None, short_id: str | None) -> str | None:
        if not short_id:
            return None
        return self.short.get((region, short_id))

    def add_node(
        self,
        node_id: str,
        node_type: str,
        name: str,
        region: str | None,
        parent: str | None,
        evidence: list[dict[str, Any]],
        properties: dict[str, Any],
        source_operations: list[str],
        tags: dict[str, str] | None = None,
        certainty: str = "confirmed",
        short_id: str | None = None,
        account: str | None = None,
    ) -> str:
        if node_id in self.nodes:
            return node_id
        self.nodes[node_id] = {
            "id": node_id,
            "type": node_type,
            "name": name,
            "account_id": account or self.account,
            "region": region,
            "tags": tags or {},
            "properties": properties,
            "containment": {"parent": parent, "certainty": certainty, "evidence": evidence},
            "source_operations": source_operations,
            "console_url": None,
            "out_of_scope": False,
        }
        if short_id:
            self.short[(region, short_id)] = node_id
        return node_id

    def add_rel(
        self,
        kind: RelationshipKind,
        source: str,
        target: str,
        evidence: list[dict[str, Any]],
        certainty: str = "confirmed",
        discriminator: str | None = None,
        properties: dict[str, Any] | None = None,
    ) -> str:
        category = RELATIONSHIP_RULES[kind][0].value
        rel_id = ids.relationship(category, kind.value, source, target, discriminator)
        if rel_id not in self.rels:
            self.rels[rel_id] = {
                "id": rel_id,
                "category": category,
                "kind": kind.value,
                "source": source,
                "target": target,
                "certainty": certainty,
                "evidence": evidence,
                "properties": properties or {},
            }
        return rel_id

    def add_unresolved(
        self,
        subject: str,
        expected_kind: str,
        reason: str,
        detail: str,
        candidates: list[str] | None = None,
        discriminator: str | None = None,
    ) -> None:
        uid = ids.unresolved(subject, expected_kind, discriminator)
        self.unresolved[uid] = {
            "id": uid,
            "subject": subject,
            "expected_kind": expected_kind,
            "reason": reason,
            "candidates": sorted(candidates or []),
            "detail": detail,
        }

    def note(self, service: str, region: str | None, operation: str, text: str) -> None:
        self.notes.append((service, region, operation, text))

    def ensure_managed_network(self, region: str) -> str:
        return self.add_node(
            ids.managed_network_node(region),
            "aws_managed_network",
            "AWS managed (outside VPC)",
            region,
            ids.region_node(region),
            [],
            {},
            [],
        )
