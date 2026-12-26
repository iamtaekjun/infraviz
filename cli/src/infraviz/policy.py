"""IAM policy generation from ALLOWLIST (SPEC §9.3).

- wildcard: every action on "*", no conditions. `make policy` commits this one.
- verified: actions whose resource scope is verified get their ARN patterns; the rest stay "*".
- --restrict-regions: aws:RequestedRegion only on actions whose region condition is verified.
Unverified items never get narrowed silently; they are listed as warnings instead.
Output is deterministic: statements and actions are sorted.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from typing import Any, Literal

from infraviz.allowlist import ALLOWLIST, AllowedOperation

ScopeMode = Literal["wildcard", "verified"]
# Region may be "*" in a policy resource; account may be empty (S3).
ARN_RE = re.compile(r"^arn:[a-z-]+:[a-z0-9-]+:([a-z0-9-]+|\*)?:(\d{12})?:.+$")


class PolicyError(ValueError):
    pass


def render_pattern(pattern: str, partition: str, account: str, region: str = "*") -> str:
    return pattern.format(partition=partition, account=account, region=region)


def generate(
    scope_mode: ScopeMode = "wildcard",
    account: str | None = None,
    partition: str = "aws",
    restrict_regions: Iterable[str] = (),
    allowlist: Iterable[AllowedOperation] = ALLOWLIST,
) -> tuple[dict[str, Any], list[str]]:
    regions = sorted(set(restrict_regions))
    if scope_mode == "verified" and not (account and re.fullmatch(r"\d{12}", account)):
        raise PolicyError("--scope-mode verified needs --account with a 12-digit account ID")
    warnings: list[str] = []
    groups: dict[tuple[tuple[str, ...], str], set[str]] = {}
    for op in allowlist:
        if op.iam_action is None:
            continue
        resources: tuple[str, ...] = ("*",)
        if scope_mode == "verified":
            if op.resource_scope_status == "verified" and op.resource_arn_patterns:
                resources = tuple(
                    sorted(
                        render_pattern(p, partition, account or "")
                        for p in op.resource_arn_patterns
                    )
                )
            elif op.resource_scope_status == "unverified" and op.resource_arn_patterns:
                warnings.append(
                    f'{op.iam_action}: resource scope not verified; using "*" '
                    f"(candidate {', '.join(op.resource_arn_patterns)})"
                )
        condition = ""
        if regions:
            if op.region_condition == "verified":
                condition = json.dumps(
                    {"StringEquals": {"aws:RequestedRegion": regions}}, sort_keys=True
                )
            else:
                warnings.append(
                    f"{op.iam_action}: aws:RequestedRegion not verified; not restricted"
                )
        groups.setdefault((resources, condition), set()).add(op.iam_action)

    statements = []
    for (resources, condition), actions in sorted(groups.items()):
        st: dict[str, Any] = {
            "Effect": "Allow",
            "Action": sorted(actions),
            "Resource": resources[0] if resources == ("*",) else list(resources),
        }
        if condition:
            st["Condition"] = json.loads(condition)
        statements.append(st)
    for i, st in enumerate(statements):
        st["Sid"] = "InfravizReadOnly" if len(statements) == 1 else f"InfravizReadOnly{i + 1}"
    ordered = [{"Sid": s["Sid"], **{k: v for k, v in s.items() if k != "Sid"}} for s in statements]
    return {"Version": "2012-10-17", "Statement": ordered}, sorted(set(warnings))


def wildcard_policy() -> dict[str, Any]:
    return generate("wildcard")[0]


def render(policy: dict[str, Any]) -> str:
    return json.dumps(policy, indent=2, sort_keys=False) + "\n"
