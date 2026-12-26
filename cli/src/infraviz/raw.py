"""Collector output shared with normalize. Kept free of AWS SDK imports (SPEC §12)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class _NotConfigured:
    """S3 'configuration does not exist' answer (V-008). Distinct from a failed call."""

    def __repr__(self) -> str:
        return "NOT_CONFIGURED"


NOT_CONFIGURED = _NotConfigured()


@dataclass
class RawData:
    """Sanitized API results. `regional[region][key]`; keys are `service:Operation`."""

    account_id: str = ""
    partition: str = "aws"
    regions: list[str] = field(default_factory=list)
    regional: dict[str, dict[str, Any]] = field(default_factory=dict)
    global_: dict[str, Any] = field(default_factory=dict)

    def region(self, region: str) -> dict[str, Any]:
        return self.regional.setdefault(region, {})
