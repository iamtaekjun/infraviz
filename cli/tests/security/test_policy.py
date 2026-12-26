"""§9.3: generated policy matches ALLOWLIST exactly and the committed file."""

from __future__ import annotations

import json
from pathlib import Path

from infraviz.allowlist import ALLOWLIST, INTENTIONALLY_EXCLUDED_IAM_ACTIONS
from infraviz.policy import render, wildcard_policy

ROOT = Path(__file__).resolve().parents[3]


def test_each_iam_action_exactly_once() -> None:
    actions = [a for st in wildcard_policy()["Statement"] for a in st["Action"]]
    expected = sorted({a.iam_action for a in ALLOWLIST if a.iam_action})
    assert sorted(actions) == expected
    assert len(actions) == len(set(actions))


def test_excluded_actions_never_allowed() -> None:
    actions = {a.iam_action for a in ALLOWLIST if a.iam_action}
    for excluded in INTENTIONALLY_EXCLUDED_IAM_ACTIONS:
        prefix = excluded.rstrip("*")
        assert not any(
            a == excluded or (excluded.endswith("*") and a.startswith(prefix)) for a in actions
        ), excluded


def test_committed_policy_in_sync() -> None:
    committed = (ROOT / "policy" / "infraviz-readonly-policy.json").read_text(encoding="utf-8")
    assert committed == render(wildcard_policy())
    json.loads(committed)


def test_allowlist_has_no_duplicates() -> None:
    keys = [(a.service, a.operation) for a in ALLOWLIST]
    assert len(keys) == len(set(keys))


# ----------------------------------------------------------------------------- scope modes


def test_verified_mode_warns_for_unverified_items() -> None:
    from infraviz.policy import generate

    policy, warnings = generate("verified", account="123456789012")
    assert policy == wildcard_policy()  # nothing is verified yet, so nothing gets narrowed
    unverified = [
        a for a in ALLOWLIST if a.resource_scope_status == "unverified" and a.resource_arn_patterns
    ]
    assert len(warnings) == len(unverified) > 0
    assert any("rds:DescribeDBInstances" in w for w in warnings)


def test_verified_mode_requires_account() -> None:
    import pytest

    from infraviz.policy import PolicyError, generate

    with pytest.raises(PolicyError):
        generate("verified")


def test_verified_items_get_rendered_arns() -> None:
    import dataclasses

    from infraviz.policy import ARN_RE, generate

    items = [
        dataclasses.replace(a, resource_scope_status="verified", region_condition="verified")
        if a.operation == "DescribeDBInstances"
        else a
        for a in ALLOWLIST
    ]
    policy, _ = generate(
        "verified", account="123456789012", restrict_regions=["ap-northeast-2"], allowlist=items
    )
    scoped = [s for s in policy["Statement"] if s["Resource"] != "*"]
    assert len(scoped) == 1
    assert scoped[0]["Action"] == ["rds:DescribeDBInstances"]
    assert scoped[0]["Resource"] == ["arn:aws:rds:*:123456789012:db:*"]
    assert all(ARN_RE.match(r) for r in scoped[0]["Resource"])
    assert scoped[0]["Condition"] == {"StringEquals": {"aws:RequestedRegion": ["ap-northeast-2"]}}
    actions = [a for s in policy["Statement"] for a in s["Action"]]
    assert (
        len(actions) == len(set(actions)) == len({a.iam_action for a in ALLOWLIST if a.iam_action})
    )


def test_restrict_regions_warns_when_unverified() -> None:
    from infraviz.policy import generate

    policy, warnings = generate("wildcard", restrict_regions=["ap-northeast-2"])
    assert "Condition" not in json.dumps(policy)
    assert any("aws:RequestedRegion not verified" in w for w in warnings)


def test_all_candidate_patterns_render_to_arns() -> None:
    from infraviz.policy import ARN_RE, render_pattern

    for a in ALLOWLIST:
        for p in a.resource_arn_patterns:
            assert ARN_RE.match(render_pattern(p, "aws", "123456789012")), p
