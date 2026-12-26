"""CLI entry point (SPEC §5.7). analyze and diff arrive in Phase 2."""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path

import typer
from pydantic import ValidationError

from infraviz import serve as serve_mod
from infraviz.analyze import analyze as analyze_snapshot
from infraviz.diff.structural import diff as diff_snapshots
from infraviz.migrate import MigrationError, major, migrate
from infraviz.policy import PolicyError, generate, render
from infraviz.redact import RedactionError, SaltFileError, init_salt_file, new_salt, read_salt_file
from infraviz.redact import redact as redact_doc
from infraviz.scan import SERVICES, ScanError, ScanOptions, exit_code, failure_hints, run_scan
from infraviz.schema.enums import SCHEMA_VERSION, RedactionLevel
from infraviz.schema.integrity import check_integrity
from infraviz.schema.models import Snapshot
from infraviz.session import (
    ClientError,
    ForbiddenOperationError,
    GuardedSession,
    MissingDependencyException,
    NoCredentialsError,
    lock_down_sdk_loggers,
)
from infraviz.trim import TrimError
from infraviz.trim import trim as trim_doc

app = typer.Typer(no_args_is_help=True, add_completion=False)
salt_app = typer.Typer(no_args_is_help=True, help="Manage redaction salt files (SPEC §9.4).")
app.add_typer(salt_app, name="salt")


def _load_doc(path: Path) -> dict[str, object]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise typer.BadParameter("snapshot must be a JSON object")
    return doc


def _parse_tags(values: list[str]) -> dict[str, str]:
    tags = {}
    for v in values:
        key, sep, value = v.partition("=")
        if not sep or not key:
            raise typer.BadParameter(f"--tag expects KEY=VALUE, got {v!r}")
        tags[key] = value
    return tags


def _write_private(path: Path, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)


@app.command()
def scan(
    profile: str | None = typer.Option(None, "--profile"),
    regions: str | None = typer.Option(None, "--regions", help="R1,R2 or 'all'"),
    services: str = typer.Option(",".join(SERVICES), "--services"),
    vpc_id: list[str] = typer.Option([], "--vpc-id", help="default view filter (repeatable)"),
    tag: list[str] = typer.Option([], "--tag", help="KEY=VALUE default view filter"),
    redact: RedactionLevel = typer.Option(RedactionLevel.NONE, "--redact"),
    redact_salt_file: Path | None = typer.Option(None, "--redact-salt-file"),
    debug: bool = typer.Option(False, "--debug"),
    dump_raw: Path | None = typer.Option(None, "--dump-raw"),
    out: Path | None = typer.Option(None, "--out"),
) -> None:
    """Collect AWS resources read-only and write a snapshot (SPEC §5)."""
    try:
        salt = (
            read_salt_file(redact_salt_file, warn=lambda m: typer.echo(f"warning: {m}", err=True))
            if redact_salt_file
            else new_salt()
        )
    except SaltFileError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(2) from None
    selected = [s.strip() for s in services.split(",") if s.strip()]
    unknown = sorted(set(selected) - set(SERVICES))
    if unknown:
        raise typer.BadParameter(f"unknown services: {', '.join(unknown)}")
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )
    lock_down_sdk_loggers()  # after basicConfig: botocore DEBUG logs can contain bodies (§9.5)
    if dump_raw is not None:
        dump_raw.mkdir(mode=0o700, parents=True, exist_ok=True)
        typer.echo(f"warning: writing sanitized raw responses to {dump_raw} (mode 0600)", err=True)
    region_list = [r.strip() for r in regions.split(",")] if regions else None
    session = GuardedSession(
        profile_name=profile,
        region_name=region_list[0] if region_list and region_list != ["all"] else None,
    )
    options = ScanOptions(
        regions=region_list, services=selected, vpc_ids=vpc_id, tags=_parse_tags(tag)
    )
    try:
        snap = run_scan(session, options, dump_dir=dump_raw)
    except ForbiddenOperationError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(3) from None
    except MissingDependencyException as e:
        # Raised while loading credentials, e.g. a profile written by `aws login`.
        typer.echo(f"error: {e}", err=True)
        typer.echo(
            "hint: if this profile uses `aws login`, install the extra package with "
            "`pipx inject infraviz 'botocore[crt]'` (or `pip install 'infraviz[login]'`)",
            err=True,
        )
        raise typer.Exit(2) from None
    except (NoCredentialsError, ScanError, ClientError) as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(2) from None
    code = exit_code(snap)
    hints = failure_hints(snap)
    if redact != RedactionLevel.NONE:
        try:
            snap = Snapshot.model_validate(redact_doc(snap.model_dump(mode="json"), redact, salt))
        except RedactionError as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(2) from None
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = out or Path(f"snapshot-{snap.metadata.account_id}-{stamp}.json")
    _write_private(path, snap.model_dump_json(indent=2) + "\n")
    for hint in hints:
        typer.echo(hint, err=True)
    typer.echo(f"wrote {path}: {len(snap.nodes)} nodes, {len(snap.relationships)} relationships")
    # scan only collects (QUESTIONS Q-034): without analyze the viewer has no paths or findings.
    typer.echo(
        f'next: run "infraviz analyze {path}" to add internet paths and findings, '
        f'then "infraviz serve {path}"',
        err=True,
    )
    raise typer.Exit(code)


@app.command()
def validate(path: Path) -> None:
    """Schema + referential integrity check (§4.11). Exit 1 on errors."""
    doc = _load_doc(path)
    version = str(doc.get("schema_version", ""))
    if not version or major(version) != major(SCHEMA_VERSION):
        typer.echo(
            f"schema_version {version!r} is not {major(SCHEMA_VERSION)}.x; "
            f"run `infraviz migrate {path} --to {SCHEMA_VERSION}`",
            err=True,
        )
        raise typer.Exit(1)
    try:
        snap = Snapshot.model_validate(doc)
    except ValidationError as e:
        typer.echo(f"schema validation failed:\n{e}", err=True)
        raise typer.Exit(1) from None
    report = check_integrity(snap)
    for w in report.warnings:
        typer.echo(f"warning: {w}", err=True)
    for err in report.errors:
        typer.echo(f"error: {err}", err=True)
    if not report.ok:
        raise typer.Exit(1)
    typer.echo(f"ok: {len(snap.nodes)} nodes, {len(snap.relationships)} relationships")


@app.command("migrate")
def migrate_cmd(
    path: Path,
    to: str = typer.Option(SCHEMA_VERSION, "--to"),
    out: Path | None = typer.Option(None, "--out"),
) -> None:
    """Migrate a snapshot to another schema version (§4.10)."""
    try:
        result = migrate(_load_doc(path), to)
    except MigrationError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(2) from None
    text = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if out is None:
        typer.echo(text, nl=False)
    else:
        out.write_text(text, encoding="utf-8")


@app.command()
def policy(
    scope_mode: str = typer.Option("wildcard", "--scope-mode", help="wildcard | verified"),
    account: str | None = typer.Option(None, "--account"),
    partition: str = typer.Option("aws", "--partition"),
    restrict_regions: str | None = typer.Option(None, "--restrict-regions"),
) -> None:
    """Print a read-only IAM policy generated from ALLOWLIST (SPEC §9.3)."""
    if scope_mode not in ("wildcard", "verified"):
        raise typer.BadParameter("--scope-mode must be wildcard or verified")
    regions = [r.strip() for r in restrict_regions.split(",")] if restrict_regions else []
    try:
        doc, warnings = generate(scope_mode, account, partition, regions)  # type: ignore[arg-type]
    except PolicyError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(2) from None
    for w in warnings:
        typer.echo(f"warning: {w}", err=True)
    typer.echo(render(doc), nl=False)


@app.command()
def trim(
    path: Path,
    vpc_id: list[str] = typer.Option(..., "--vpc-id", help="VPC to keep (repeatable)"),
    out: Path = typer.Option(..., "--out"),
) -> None:
    """Keep only some VPCs; resources they refer to stay as out-of-scope stubs (SPEC §5.4)."""
    try:
        doc = trim_doc(_load_doc(path), vpc_id)
    except TrimError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(2) from None
    snap = Snapshot.model_validate(doc)
    report = check_integrity(snap)
    if not report.ok:  # pragma: no cover - would be a trim bug
        for err in report.errors:
            typer.echo(f"error: {err}", err=True)
        raise typer.Exit(1)
    _write_private(out, snap.model_dump_json(indent=2) + "\n")
    stubs = sum(1 for n in snap.nodes if n.out_of_scope)
    typer.echo(
        f"wrote {out}: {len(snap.nodes)} nodes ({stubs} out-of-scope stubs). "
        "Analysis results were computed before trimming."
    )


@app.command()
def analyze(
    path: Path,
    out: Path | None = typer.Option(None, "--out", help="default: overwrite PATH"),
    max_paths: int = typer.Option(5000, "--max-paths"),
) -> None:
    """Compute internet inbound paths from a snapshot (SPEC §7). No AWS calls."""
    doc = _load_doc(path)
    try:
        snap = Snapshot.model_validate(doc)
    except ValidationError as e:
        typer.echo(f"error: {path} is not a valid snapshot:\n{e}", err=True)
        raise typer.Exit(1) from None
    report = check_integrity(snap)
    if not report.ok:
        for err in report.errors:
            typer.echo(f"error: {err}", err=True)
        raise typer.Exit(1)
    if snap.metadata.scope.trimmed:
        typer.echo(
            "warning: this snapshot is trimmed; results only cover what is left in it", err=True
        )
    result, notes = analyze_snapshot(snap, max_paths)
    for note in notes:
        typer.echo(f"note: {note.reason}: {note.detail}", err=True)
    target = out or path
    _write_private(target, result.model_dump_json(indent=2) + "\n")
    verdicts: dict[str, int] = {}
    for p in result.paths:
        verdicts[p.verdict.value] = verdicts.get(p.verdict.value, 0) + 1
    summary = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in sorted(verdicts.items()))
    typer.echo(f"wrote {target}: {len(result.paths)} paths ({summary or 'none'})")


@app.command("diff")
def diff_cmd(
    old: Path,
    new: Path,
    out: Path | None = typer.Option(None, "--out"),
    include_volatile: bool = typer.Option(False, "--include-volatile"),
) -> None:
    """Structural difference between two snapshots (SPEC §8.8)."""
    docs = []
    for path in (old, new):
        doc = _load_doc(path)
        try:
            report = check_integrity(Snapshot.model_validate(doc))
        except ValidationError as e:
            typer.echo(f"error: {path} is not a valid snapshot:\n{e}", err=True)
            raise typer.Exit(1) from None
        if not report.ok:
            typer.echo(f"error: {path} fails integrity checks; run `infraviz validate`", err=True)
            raise typer.Exit(1)
        docs.append(doc)
    try:
        result = diff_snapshots(docs[0], docs[1])
    except RedactionError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(2) from None
    if result.old.account_id != result.new.account_id:
        typer.echo("warning: the snapshots are from different accounts", err=True)
    if include_volatile:
        result.changes = result.changes + result.volatile_changes
    text = result.model_dump_json(indent=2) + "\n"
    if out is None:
        typer.echo(text, nl=False)
        return
    _write_private(out, text)
    counts: dict[str, int] = {}
    for c in result.changes:
        counts[c.classification.value] = counts.get(c.classification.value, 0) + 1
    summary = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in counts.items()) or "no changes"
    typer.echo(f"wrote {out}: {summary}")


@salt_app.command("init")
def salt_init(path: Path) -> None:
    """Create a new salt file (mode 0600). Refuses to overwrite."""
    try:
        init_salt_file(path)
    except SaltFileError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(2) from None
    typer.echo(
        f"created {path}. Keep it private: anyone with it can link pseudonyms to the "
        "values they replace by guessing."
    )


@app.command()
def serve(
    path: Path,
    port: int = typer.Option(8765, "--port"),
    no_browser: bool = typer.Option(False, "--no-browser"),
) -> None:
    """Open the built-in viewer for a snapshot on 127.0.0.1 (SPEC §8.1)."""
    raw = path.read_bytes()
    doc = json.loads(raw)
    try:
        report = check_integrity(Snapshot.model_validate(doc))
    except ValidationError as e:
        typer.echo(f"error: {path} is not a valid snapshot:\n{e}", err=True)
        raise typer.Exit(1) from None
    if not report.ok:
        for err in report.errors:
            typer.echo(f"error: {err}", err=True)
        raise typer.Exit(1)
    directory = serve_mod.viewer_dir()
    if directory is None:
        typer.echo(
            "error: the viewer build is missing; run `make package` in a source checkout", err=True
        )
        raise typer.Exit(2)
    serve_mod.run(raw, directory, port, open_browser=not no_browser, announce=typer.echo)


if __name__ == "__main__":  # pragma: no cover
    app()
