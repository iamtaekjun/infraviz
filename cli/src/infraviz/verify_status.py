"""VERIFY item status as data for analysis (SPEC §7.2 CONF-UNVERIFIED).

Mirrors docs/VERIFY.md; a test keeps the two in sync. Only a human changes a status to
verified, in both places (SPEC §0 rule 9).
"""

from __future__ import annotations

STATUS: dict[str, str] = {
    **{f"V-{i:03d}": "unverified" for i in range(1, 20)},
    "V-005": "verified",
    "V-006": "verified",
    "V-018": "verified",
}


def unverified(ids: tuple[str, ...]) -> list[str]:
    return [i for i in ids if STATUS.get(i) != "verified"]
