"""Evidence construction and derivation rule IDs (SPEC §4.4, docs/DERIVATION_RULES.md)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

# Derivation rules registered in normalize/. Must match docs/DERIVATION_RULES.md one-to-one.
DERIVE_MAIN_RT = "DERIVE-MAIN-RT"
DERIVE_RDS_SINGLE_SUBNET_AZ = "DERIVE-RDS-SINGLE-SUBNET-AZ"
DERIVE_IP_TARGET_ENI = "DERIVE-IP-TARGET-ENI"
DERIVE_ECS_SERVICE_VPC = "DERIVE-ECS-SERVICE-VPC"

NORMALIZE_DERIVATION_RULES = (
    DERIVE_MAIN_RT,
    DERIVE_RDS_SINGLE_SUBNET_AZ,
    DERIVE_IP_TARGET_ENI,
    DERIVE_ECS_SERVICE_VPC,
)

# (service, region, Operation) -> ISO time the operation started, or None.
WhenFn = Callable[[str, str | None, str], str | None]


class EvidenceFactory:
    def __init__(self, when: WhenFn) -> None:
        self._when = when

    def api(self, operation: str, field_path: str, region: str | None) -> dict[str, Any]:
        """`operation` is `service:Operation`, e.g. `ec2:DescribeVpcs`."""
        service, op = operation.split(":", 1)
        return {
            "type": "api_field",
            "operation": operation,
            "field_path": field_path,
            "region": region,
            "collected_at": self._when(service, region, op),
            "rule_id": None,
            "premises": [],
        }

    @staticmethod
    def derive(rule_id: str, region: str | None, premises: list[dict[str, Any]]) -> dict[str, Any]:
        if not premises:
            raise ValueError(f"{rule_id}: derivation evidence needs premises")
        return {
            "type": "derivation",
            "operation": None,
            "field_path": None,
            "region": region,
            "collected_at": None,
            "rule_id": rule_id,
            "premises": premises,
        }

    @staticmethod
    def node_premise(node_id: str, field: str) -> dict[str, Any]:
        return {"ref_type": "node_property", "id": node_id, "field": field}

    @staticmethod
    def rel_premise(rel_id: str) -> dict[str, Any]:
        return {"ref_type": "relationship", "id": rel_id, "field": None}
