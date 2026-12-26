"""§9.2 AST checks (static second line of defense)."""

from __future__ import annotations

import ast
from pathlib import Path

import boto3

from infraviz.allowlist import ALLOWLIST

PKG = Path(__file__).resolve().parents[2] / "src" / "infraviz"
BOTO_IMPORT_ALLOWED = {"session.py", "allowlist.py", "sanitize.py"}


def _py_files() -> list[Path]:
    return sorted(PKG.rglob("*.py"))


def _imports(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_boto_imports_only_in_allowed_modules() -> None:
    offenders = []
    for path in _py_files():
        rel = path.relative_to(PKG)
        if str(rel) in BOTO_IMPORT_ALLOWED:
            continue
        if _imports(ast.parse(path.read_text(encoding="utf-8"))) & {"boto3", "botocore"}:
            offenders.append(str(rel))
    assert offenders == []


def _client_calls(tree: ast.AST) -> tuple[set[str], list[str]]:
    """Collect `<x>client.<method>(...)` and `get_paginator("<method>")`; flag dynamic access."""
    methods: set[str] = set()
    dynamic: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            first = node.args[0] if node.args else None
            if (
                isinstance(func, ast.Name)
                and func.id == "getattr"
                and isinstance(first, ast.Name)
                and "client" in first.id
            ):
                dynamic.append(ast.unparse(node))
            if isinstance(func, ast.Attribute):
                if func.attr == "_make_api_call":
                    dynamic.append(ast.unparse(node))
                elif func.attr == "get_paginator":
                    arg = node.args[0] if node.args else None
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        methods.add(arg.value)
                    else:
                        dynamic.append(ast.unparse(node))
                elif isinstance(func.value, ast.Name) and func.value.id.endswith("client"):
                    methods.add(func.attr)
    return methods, dynamic


def _method_to_operation() -> dict[str, set[str]]:
    mapping: dict[str, set[str]] = {}
    session = boto3.Session(region_name="us-east-1")
    for service in {a.service for a in ALLOWLIST}:
        client = session.client(service)
        for method, op in client.meta.method_to_api_mapping.items():
            mapping.setdefault(method, set()).add(f"{service}:{op}")
    return mapping


def test_collector_calls_are_allowlisted_and_static() -> None:
    collectors = PKG / "collectors"
    mapping = _method_to_operation()
    allowed = {f"{a.service}:{a.operation}" for a in ALLOWLIST}
    problems: list[str] = []
    for path in sorted(collectors.rglob("*.py")):
        methods, dynamic = _client_calls(ast.parse(path.read_text(encoding="utf-8")))
        problems += [f"{path.name}: dynamic call {d}" for d in dynamic]
        for m in methods:
            ops = mapping.get(m)
            if ops is None:
                continue  # not an AWS API method (e.g. client.meta)
            if not ops & allowed:
                problems.append(f"{path.name}: {m} -> {sorted(ops)} not in ALLOWLIST")
    assert problems == []
