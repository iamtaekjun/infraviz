"""Pre-collection filter, default_view, and CLI exit codes (SPEC §5.4, §5.7)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from infraviz import main as cli
from infraviz.schema.enums import CollectionStatus as CS
from infraviz.session import GuardedSession, MissingDependencyException
from worlds import B, R


def test_services_filter_skips_without_calling() -> None:
    b = B().vpc().subnet("subnet-a")
    snap = b.scan(services=["ec2"], vpc_ids=["vpc-1"], tags={"Env": "prod"})
    skipped = {
        (o.service, o.region)
        for o in snap.collection.operations
        if o.status == CS.SKIPPED and o.detail == "excluded by --services"
    }
    assert {("elbv2", R), ("rds", R), ("ecs", R), ("lambda", R), ("s3", None)} <= skipped
    assert not [c for c in b.w.log if c[0] in ("elbv2", "rds", "ecs", "lambda", "s3")]
    assert snap.metadata.scope.default_view.vpc_ids == ["vpc-1"]
    assert snap.metadata.scope.default_view.tags == {"Env": "prod"}
    # default_view never removes data (SPEC §5.4)
    assert any(n.type.value == "subnet" for n in snap.nodes)


def _invoke(monkeypatch: pytest.MonkeyPatch, session_factory: object, tmp_path: Path) -> int:
    monkeypatch.setattr(cli, "GuardedSession", session_factory)
    result = CliRunner().invoke(
        cli.app, ["scan", "--regions", R, "--out", str(tmp_path / "s.json")]
    )
    return result.exit_code


def test_exit_0_and_1(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    ok = B()
    assert _invoke(monkeypatch, lambda **_: ok.w.session(), tmp_path) == 0
    bad = B()
    bad.w.fail("rds", R, "DescribeDBInstances", "AccessDenied")
    assert _invoke(monkeypatch, lambda **_: bad.w.session(), tmp_path) == 1


def test_exit_2_without_credentials(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for var in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("AWS_CONFIG_FILE", str(tmp_path / "none"))
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "none"))
    assert _invoke(monkeypatch, GuardedSession, tmp_path) == 2


def test_exit_2_with_hint_when_login_credentials_need_crt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def missing_crt(*_: object, **__: object) -> None:
        raise MissingDependencyException(msg='pip install "botocore[crt]"')

    monkeypatch.setattr(cli, "run_scan", missing_crt)
    monkeypatch.setattr(cli, "GuardedSession", lambda **_: B().w.session())
    result = CliRunner().invoke(
        cli.app, ["scan", "--regions", R, "--out", str(tmp_path / "s.json")]
    )
    assert result.exit_code == 2
    assert "pipx inject infraviz 'botocore[crt]'" in result.stderr
    assert not (tmp_path / "s.json").exists()


def test_exit_3_on_forbidden_operation(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    b = B()
    monkeypatch.setattr("infraviz.allowlist._INDEX", frozenset({("sts", "GetCallerIdentity")}))
    assert _invoke(monkeypatch, lambda **_: b.w.session(), tmp_path) == 3


def test_scan_redacts_with_salt_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from infraviz.redact import init_salt_file

    b = B().vpc().subnet("subnet-a")
    salt = tmp_path / "salt"
    init_salt_file(salt)
    monkeypatch.setattr(cli, "GuardedSession", lambda **_: b.w.session())
    out = tmp_path / "s.json"
    result = CliRunner().invoke(
        cli.app,
        [
            "scan",
            "--regions",
            R,
            "--out",
            str(out),
            "--redact",
            "strict",
            "--redact-salt-file",
            str(salt),
        ],
    )
    assert result.exit_code == 0, result.output
    text = out.read_text()
    assert "123456789012" not in text and 'subnet-a"' not in text
    meta = json.loads(text)["metadata"]["redaction"]
    assert meta["level"] == "strict" and len(meta["salt_fingerprint"]) == 16
    assert salt.read_text().splitlines()[1] not in text + result.output


def test_scan_rejects_bad_salt_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    salt = tmp_path / "salt"
    salt.write_text("x")
    salt.chmod(0o644)
    b = B()
    monkeypatch.setattr(cli, "GuardedSession", lambda **_: b.w.session())
    result = CliRunner().invoke(
        cli.app,
        [
            "scan",
            "--regions",
            R,
            "--out",
            str(tmp_path / "o"),
            "--redact",
            "basic",
            "--redact-salt-file",
            str(salt),
        ],
    )
    assert result.exit_code == 2 and "chmod 600" in result.output
    assert not (tmp_path / "o").exists()


def test_scan_points_to_analyze(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # QUESTIONS Q-034 (B): scan only collects, so it says how to get findings before serve.
    b = B().vpc().subnet("subnet-a")
    monkeypatch.setattr(cli, "GuardedSession", lambda **_: b.w.session())
    out = tmp_path / "s.json"
    result = CliRunner().invoke(cli.app, ["scan", "--regions", R, "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert f"infraviz analyze {out}" in result.output
    assert result.output.index("wrote ") < result.output.index("infraviz analyze")
