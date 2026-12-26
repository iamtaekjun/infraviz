"""Phase 1a static and runtime guarantees (SPEC §9.2 AST 2-4, §9.5 sentinel, §11 Phase 1a DoD)."""

from __future__ import annotations

import ast
import importlib
import json
import logging
import re
from pathlib import Path

import boto3
import botocore.session
import pytest
from typer.testing import CliRunner

from infraviz import main as cli
from infraviz.allowlist import ALLOWLIST
from infraviz.normalize.evidence import NORMALIZE_DERIVATION_RULES
from infraviz.normalize.routing import ROUTE_TARGET_TABLE, resolve_route
from worlds import B

PKG = Path(__file__).resolve().parents[2] / "src" / "infraviz"
DOCS = Path(__file__).resolve().parents[3] / "docs"
COLLECTOR_MODULES = ("ec2", "elbv2", "rds", "ecs", "lambda_", "s3", "sts")


def _trees(directory: str) -> dict[str, ast.AST]:
    return {
        p.name: ast.parse(p.read_text(encoding="utf-8"))
        for p in sorted((PKG / directory).glob("*.py"))
    }


def _method_map() -> dict[str, set[str]]:
    mapping: dict[str, set[str]] = {}
    session = boto3.Session(region_name="us-east-1")
    for service in {a.service for a in ALLOWLIST}:
        for method, op in session.client(service).meta.method_to_api_mapping.items():
            mapping.setdefault(method, set()).add(f"{service}:{op}")
    return mapping


def _called_methods(tree: ast.AST) -> set[str]:
    out: set[str] = set()
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call) or not isinstance(n.func, ast.Attribute):
            continue
        if n.func.attr == "get_paginator" and n.args and isinstance(n.args[0], ast.Constant):
            out.add(str(n.args[0].value))
        elif isinstance(n.func.value, ast.Name) and n.func.value.id.endswith("client"):
            out.add(n.func.attr)
    return out


# ------------------------------------------------------------------ §9.2 AST rule 4


def test_every_allowlisted_operation_is_used_by_a_collector() -> None:
    mapping = _method_map()
    used: set[str] = set()
    for tree in _trees("collectors").values():
        for m in _called_methods(tree):
            used |= mapping.get(m, set())
    allowed = {f"{a.service}:{a.operation}" for a in ALLOWLIST}
    assert sorted(allowed - used) == []


def test_recorded_operation_matches_called_method() -> None:
    """ctx.call/ctx.paginate("svc", region, "Op", <client call>) must record the real operation."""
    mapping = _method_map()
    problems = []
    for name, tree in _trees("collectors").items():
        for n in ast.walk(tree):
            if not (
                isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute)
                and n.func.attr in ("call", "paginate")
                and len(n.args) >= 4
            ):
                continue
            svc, op = n.args[0], n.args[2]
            if not (isinstance(op, ast.Constant) and isinstance(svc, (ast.Constant, ast.Name))):
                continue
            methods = _called_methods(n.args[3])
            if not methods:
                continue  # paginator passed by variable; covered by rule 4 above
            svc_name = svc.value if isinstance(svc, ast.Constant) else None
            for m in methods:
                ops = {
                    o.split(":", 1)[1]
                    for o in mapping.get(m, set())
                    if svc_name is None or o.startswith(f"{svc_name}:")
                }
                if op.value not in ops:
                    problems.append(f"{name}:{n.lineno} records {op.value} but calls {m}")
    assert problems == []


# ------------------------------------------------------------------ heuristics ban (SPEC §0 rule 7)

FORBIDDEN_KEYS = {"Description", "RequesterId"}
STRING_MATCHERS = {"startswith", "endswith", "find", "lower", "upper", "casefold", "split"}


def test_normalize_does_not_match_names_or_descriptions() -> None:
    problems = []
    for directory in ("normalize", "collectors"):
        for name, tree in _trees(directory).items():
            for n in ast.walk(tree):
                if isinstance(n, ast.Constant) and n.value in FORBIDDEN_KEYS:
                    problems.append(f"{directory}/{name}:{n.lineno} reads {n.value}")
                if isinstance(n, (ast.Import, ast.ImportFrom)):
                    mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module]
                    if {"re", "fnmatch"} & set(mods) and directory == "normalize":
                        problems.append(f"normalize/{name}:{n.lineno} imports regex")
    # String matching is allowed only where the spec table defines ID prefixes (routing.py)
    # and for splitting our own synthetic IDs/ARN structure (ids.py, services.py tags).
    allowed = {"routing.py", "ids.py"}
    for name, tree in _trees("normalize").items():
        if name in allowed:
            continue
        for n in ast.walk(tree):
            if (
                isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute)
                and n.func.attr in STRING_MATCHERS - {"split"}
            ):
                problems.append(f"normalize/{name}:{n.lineno} uses .{n.func.attr}()")
    assert problems == []


# ------------------------------------------------------------------ FIELDS_USED (SPEC §5.5)

AWS_KEY = re.compile(r"^[A-Z][A-Za-z0-9]+$")
NOT_RESPONSE_DATA = {
    "PaginationConfig",
    "PageSize",
    "AllRegions",
    "ResourceArns",
    "LoadBalancerArn",
    "ListenerArn",
    "TargetGroupArn",
    "PrefixListIds",
    "PrefixListId",
    "AccountId",
    "Bucket",
    "Resource",
    "Main",
}


def _declared_segments() -> set[str]:
    segs: set[str] = set()
    for mod in COLLECTOR_MODULES:
        m = importlib.import_module(f"infraviz.collectors.{mod}")
        tables = [m.FIELDS_USED] + ([m.S3CONTROL_FIELDS_USED] if mod == "s3" else [])
        for table in tables:
            for paths in table.values():
                for path in paths:
                    segs.update(s.replace("[]", "") for s in path.split("."))
    return segs


def test_aws_fields_read_are_declared() -> None:
    declared = _declared_segments() | NOT_RESPONSE_DATA
    undeclared = []
    for directory in ("collectors", "normalize"):
        for name, tree in _trees(directory).items():
            if name in ("base.py", "error_codes.py"):
                continue
            for n in ast.walk(tree):
                key = None
                if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant):
                    key = n.slice.value
                elif (
                    isinstance(n, ast.Call)
                    and isinstance(n.func, ast.Attribute)
                    and n.func.attr == "get"
                    and n.args
                    and isinstance(n.args[0], ast.Constant)
                ):
                    key = n.args[0].value
                if isinstance(key, str) and AWS_KEY.match(key) and key not in declared:
                    undeclared.append(f"{directory}/{name}:{n.lineno} {key}")
    assert undeclared == []


def test_fields_used_exist_in_botocore_shapes() -> None:
    from verify_models import check_fields

    assert check_fields() == []


# ------------------------------------------------------------------ route mapping (Phase 1a DoD)

DESTINATION_FIELDS = {"DestinationCidrBlock", "DestinationIpv6CidrBlock", "DestinationPrefixListId"}
NON_TARGET_FIELDS = {"State", "Origin", "InstanceOwnerId"}


def _route_shape_members() -> list[str]:
    model = botocore.session.get_session().get_service_model("ec2")
    shape = model.operation_model("DescribeRouteTables").output_shape
    rt = shape.members["RouteTables"].member
    return list(rt.members["Routes"].member.members)


def test_table_fields_exist_in_route_shape() -> None:
    members = set(_route_shape_members())
    assert {row.field for row in ROUTE_TARGET_TABLE} <= members


@pytest.mark.parametrize(
    "field", sorted(set(_route_shape_members()) - DESTINATION_FIELDS - NON_TARGET_FIELDS)
)
def test_every_route_target_field_maps_to_one_row(field: str) -> None:
    value = {"GatewayId": "igw-1"}.get(field, f"{field}-value")
    r = resolve_route({"DestinationCidrBlock": "10.0.0.0/8", field: value, "State": "active"})
    table_fields = {row.field for row in ROUTE_TARGET_TABLE}
    if field in table_fields:
        assert r.row.field == field
    else:
        assert r.row.target_type.value == "unknown"  # not in the table -> unresolved(unsupported)


@pytest.mark.parametrize(
    ("gateway", "expected"),
    [
        ("local", "local"),
        ("igw-1", "internet_gateway"),
        ("vgw-1", "vpn_gateway"),
        ("vpce-1", "vpc_endpoint"),
        ("weird-1", "unknown"),
    ],
)
def test_gateway_id_prefix_rows(gateway: str, expected: str) -> None:
    r = resolve_route({"DestinationCidrBlock": "0.0.0.0/0", "GatewayId": gateway})
    assert r.row.target_type.value == expected


def test_eni_row_wins_over_instance_and_keeps_it() -> None:
    r = resolve_route(
        {"DestinationCidrBlock": "0.0.0.0/0", "NetworkInterfaceId": "eni-1", "InstanceId": "i-1"}
    )
    assert (r.row.target_type.value, r.target_id, r.via_instance_id) == ("eni", "eni-1", "i-1")


# ------------------------------------------------------------------ §9.5 sentinel


SENTINEL = "SENTINEL-4f2a"
SENTINEL_KEY = "SENTINEL_KEY_9c1"


def test_secrets_never_reach_snapshot_dump_or_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    b = B().vpc().subnet("subnet-a")
    b.lambda_fn("fn", env={SENTINEL_KEY: SENTINEL})
    b.rds("db", "a", ["subnet-a"])  # MasterUsername carries "SENTINEL" too
    monkeypatch.setattr(cli, "GuardedSession", lambda **_: b.w.session())
    out, dump = tmp_path / "snap.json", tmp_path / "dump"
    caplog.set_level(logging.DEBUG)
    result = CliRunner().invoke(
        cli.app,
        [
            "scan",
            "--debug",
            "--dump-raw",
            str(dump),
            "--out",
            str(out),
            "--regions",
            "ap-northeast-2",
        ],
    )
    assert result.exit_code == 0, result.output
    assert any(r.name.startswith("infraviz") and r.levelno == logging.DEBUG for r in caplog.records)
    assert not any(
        r.name.startswith("botocore") and r.levelno < logging.WARNING for r in caplog.records
    )
    texts = {"snapshot": out.read_text(), "logs": caplog.text, "cli": result.output}
    dumps = sorted(dump.iterdir())
    assert dumps, "dump-raw wrote nothing"
    for f in dumps:
        assert f.stat().st_mode & 0o777 == 0o600
        texts[f.name] = f.read_text()
    assert out.stat().st_mode & 0o777 == 0o600
    for where, text in texts.items():
        assert SENTINEL not in text, where
        assert SENTINEL_KEY not in text, where
        assert "admin-SENTINEL" not in text, where
    fn = next(n for n in json.loads(texts["snapshot"])["nodes"] if n["type"] == "lambda_function")
    assert fn["properties"]["env_var_count"] == 1


# ------------------------------------------------------------------ docs stay in sync


def _verify_ids_in_source() -> set[str]:
    ids: set[str] = set()
    for p in PKG.rglob("*.py"):
        ids |= set(re.findall(r"VERIFY: (V-\d{3})", p.read_text(encoding="utf-8")))
    return ids


def test_verify_comments_reference_known_items() -> None:
    documented = set(re.findall(r"^## (V-\d{3})", (DOCS / "VERIFY.md").read_text(), re.M))
    assert _verify_ids_in_source() <= documented


def test_derivation_rules_are_documented() -> None:
    doc = (DOCS / "DERIVATION_RULES.md").read_text(encoding="utf-8")
    from infraviz.analyze.hops.lb import ANALYZE_DERIVATION_RULES

    for rule in NORMALIZE_DERIVATION_RULES + ANALYZE_DERIVATION_RULES:
        assert f"| {rule} |" in doc, rule
