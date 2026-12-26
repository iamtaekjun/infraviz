"""Phase 2b structural diff (SPEC §8.8)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from infraviz import main as cli
from infraviz.analyze import analyze
from infraviz.diff.structural import diff
from infraviz.redact import RedactionError, redact
from infraviz.schema.diff import ChangeClass as CC
from infraviz.schema.diff import SnapshotDiff
from infraviz.schema.enums import RedactionLevel
from worlds import GOLDEN_DIR, B, R, ingress, route

ARN = "arn:aws:ec2:ap-northeast-2:123456789012"


def world(
    *,
    web_sg: str = "sg-web",
    subnet: str = "subnet-a",
    ssh_open: bool = True,
    igw_route: bool = True,
    health: str = "healthy",
    extra_rule: bool = False,
) -> B:
    b = B().vpc().igw()
    b.subnet("subnet-a", cidr="10.0.1.0/24").subnet("subnet-b", az="c", cidr="10.0.2.0/24")
    routes = [route("0.0.0.0/0", GatewayId="igw-1")] if igw_route else []
    b.rt("rtb-main", routes, main=True)
    b.nacl("acl-1", ["subnet-a", "subnet-b"], default=True)
    web_rules = [ingress("tcp", 22, 22, "0.0.0.0/0")] if ssh_open else []
    if extra_rule:
        web_rules.append(ingress("tcp", 443, 443, "0.0.0.0/0"))
    b.sg("sg-web", web_rules).sg("sg-other")
    b.instance(
        "i-web",
        [("eni-web", subnet, "10.0.1.10" if subnet == "subnet-a" else "10.0.2.10", [web_sg])],
        public_ip="198.51.100.7",
        name="web",
    )
    tg = b.tg("app", targets=[{"Id": "i-web", "Port": 80}])
    b.w.keyed[("elbv2", R, "DescribeTargetHealth")][tg][0]["TargetHealth"]["State"] = health
    return b


def snapshot(b: B) -> dict[str, Any]:
    return json.loads(analyze(b.scan())[0].model_dump_json())


def classes(d: SnapshotDiff) -> list[str]:
    return [c.classification.value for c in d.changes]


def assert_diff_golden(name: str, d: SnapshotDiff) -> None:
    import os

    path = GOLDEN_DIR / f"{name}.json"
    text = d.model_dump_json(indent=2) + "\n"
    if os.environ.get("INFRAVIZ_UPDATE_GOLDEN") == "1":
        path.write_text(text, encoding="utf-8")
    assert path.read_text(encoding="utf-8") == text


BASE = snapshot(world())


def test_identical_snapshots_have_no_changes() -> None:
    d = diff(BASE, BASE)
    assert d.changes == [] and d.volatile_changes == [] and d.replacement_candidates == []


def test_volatile_only_changes_are_kept_out_of_the_default_diff() -> None:
    d = diff(BASE, snapshot(world(health="unhealthy")))
    assert d.changes == []
    (v,) = d.volatile_changes
    assert v.volatile and "targets[].health_state" in v.summary


def test_sg_attachment_change() -> None:
    d = diff(BASE, snapshot(world(web_sg="sg-other")))
    assert_diff_golden("D-sg-attachment", d)
    att = [c for c in d.changes if c.classification == CC.ATTACHMENT_CHANGED]
    assert {c.summary.split(" -> ")[1].rsplit(" ", 1)[0] for c in att} == {"sg-web", "sg-other"}
    assert all(f"{ARN}:network-interface/eni-web" in c.impact for c in att)
    exposure = [c for c in d.changes if c.classification == CC.EXPOSURE_CHANGE]
    assert any("resolved" in c.summary and c.subject.startswith("finding:") for c in exposure)
    assert classes(d)[0] == "exposure_change"  # exposure changes come first


def test_subnet_move() -> None:
    d = diff(BASE, snapshot(world(subnet="subnet-b")))
    assert_diff_golden("D-subnet-move", d)
    moved = [c for c in d.changes if c.classification == CC.CONTAINMENT_CHANGED]
    assert {c.subject for c in moved} >= {
        f"{ARN}:instance/i-web",
        f"{ARN}:network-interface/eni-web",
    }
    assert any(c.after == f"{ARN}:subnet/subnet-b" for c in moved)


def test_route_change_and_finding_resolution() -> None:
    d = diff(BASE, snapshot(world(igw_route=False)))
    assert_diff_golden("D-route", d)
    rules = [c for c in d.changes if c.classification == CC.RULE_CHANGED]
    (rt,) = [c for c in rules if c.subject.endswith("route-table/rtb-main")]
    assert [r["destination"] for r in rt.before] == ["0.0.0.0/0"] and rt.after == []
    assert f"{ARN}:subnet/subnet-a" in rt.impact and f"{ARN}:instance/i-web" in rt.impact
    traffic = [c for c in d.changes if c.classification == CC.TRAFFIC_CHANGED]
    assert len(traffic) == 1 and "removed" in traffic[0].summary
    exposure = [c for c in d.changes if c.classification == CC.EXPOSURE_CHANGE]
    assert any(c.subject.startswith("path:") and c.after == "blocked" for c in exposure)
    assert any("NET-001 resolved" in c.summary for c in exposure)


def test_sg_rule_change_lists_affected_resources() -> None:
    d = diff(BASE, snapshot(world(extra_rule=True)))
    (sg,) = [c for c in d.changes if c.classification == CC.RULE_CHANGED]
    assert sg.summary.endswith("ingress: 1 added, 0 removed")
    assert sg.after[0]["from_port"] == 443
    assert sg.impact == [f"{ARN}:network-interface/eni-web"]
    assert any(c.classification == CC.EXPOSURE_CHANGE for c in d.changes)


def test_added_removed_and_replacement_candidate() -> None:
    new = world()
    new.w.data[("ec2", R, "DescribeInstances")] = []
    new.w.data[("ec2", R, "DescribeNetworkInterfaces")] = []
    new.instance("i-web2", [("eni-web2", "subnet-a", "10.0.1.11", ["sg-web"])], name="web")
    d = diff(BASE, snapshot(new))
    kinds = classes(d)
    assert "resource_added" in kinds and "resource_removed" in kinds
    (rc,) = d.replacement_candidates
    assert (rc.removed, rc.added, rc.heuristic) == (
        f"{ARN}:instance/i-web",
        f"{ARN}:instance/i-web2",
        True,
    )


def test_redaction_mismatch_is_refused() -> None:
    a = redact(BASE, RedactionLevel.STRICT, bytes(32))
    b = redact(BASE, RedactionLevel.STRICT, bytes(range(32)))
    with pytest.raises(RedactionError):
        diff(a, b)
    assert diff(a, redact(BASE, RedactionLevel.STRICT, bytes(32))).changes == []


def test_cli_exit_2_on_fingerprint_mismatch(tmp_path: Path) -> None:
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps(redact(BASE, RedactionLevel.BASIC, bytes(32))))
    b.write_text(json.dumps(redact(BASE, RedactionLevel.BASIC, bytes(range(32)))))
    result = CliRunner().invoke(cli.app, ["diff", str(a), str(b)])
    assert result.exit_code == 2 and "redacted differently" in result.output


def test_cli_writes_diff_and_volatile_flag(tmp_path: Path) -> None:
    a, b, out = tmp_path / "a.json", tmp_path / "b.json", tmp_path / "d.json"
    a.write_text(json.dumps(BASE))
    b.write_text(json.dumps(snapshot(world(health="unhealthy"))))
    assert CliRunner().invoke(cli.app, ["diff", str(a), str(b), "--out", str(out)]).exit_code == 0
    assert json.loads(out.read_text())["changes"] == []
    CliRunner().invoke(cli.app, ["diff", str(a), str(b), "--out", str(out), "--include-volatile"])
    assert len(json.loads(out.read_text())["changes"]) == 1


def test_viewer_fixture_diff() -> None:
    """Pinned pair for the viewer E2E: a route removal (sample world + one more instance)."""
    from sample_world import build
    from worlds import canonical

    old_b, new_b = build(), build()
    new_b.instance("i-web3", [("eni-web3", "subnet-pria", "10.20.10.30", ["sg-web"])], name="web3")
    new_b.w.data[("lambda", R, "ListFunctions")] = []
    new_b.w.data[("ec2", R, "DescribeRouteTables")][0]["Routes"] = [
        r
        for r in new_b.w.data[("ec2", R, "DescribeRouteTables")][0]["Routes"]
        if r.get("GatewayId") != "igw-01"
    ]
    old_s, new_s = analyze(old_b.scan())[0], analyze(new_b.scan())[0]
    import os

    for name, s in (("diff-old", old_s), ("diff-new", new_s)):
        path = GOLDEN_DIR / f"{name}.json"
        text = canonical(s, tool_version="sample")
        if os.environ.get("INFRAVIZ_UPDATE_GOLDEN") == "1":
            path.write_text(text, encoding="utf-8")
        assert path.read_text(encoding="utf-8") == text
    d = diff(
        json.loads((GOLDEN_DIR / "diff-old.json").read_text()),
        json.loads((GOLDEN_DIR / "diff-new.json").read_text()),
    )
    assert_diff_golden("diff-sample", d)
    assert {"exposure_change", "resource_added", "resource_removed", "rule_changed"} <= set(
        classes(d)
    )
