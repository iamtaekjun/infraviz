"""Shared collector plumbing: call wrappers, collection-status bookkeeping, raw-data store.

Collectors call AWS only through `CollectContext.call` / `CollectContext.paginate`, passing the
client method statically (`lambda: client.describe_x(...)`, `client.get_paginator("describe_x")`)
so the AST test can check every call against ALLOWLIST (SPEC §9.2).

Collectors do not normalize (SPEC §12): they store sanitized API items in `RawData`.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from infraviz.allowlist import iam_action_for
from infraviz.collectors.error_codes import NOT_CONFIGURED_CODES, classify_code
from infraviz.raw import NOT_CONFIGURED, RawData, _NotConfigured
from infraviz.schema.enums import CollectionStatus, ErrorClass
from infraviz.schema.models import CollectionOperation
from infraviz.session import NETWORK_EXCEPTIONS, ClientError, GuardedSession

# Errors recorded as collection failures. Anything else (programming errors,
# ForbiddenOperationError) propagates (SPEC §5.2).
RECOVERABLE: tuple[type[Exception], ...] = (ClientError, *NETWORK_EXCEPTIONS)

log = logging.getLogger("infraviz.collect")

Clock = Callable[[], datetime]


@dataclass(frozen=True)
class CallFailed:
    """Result of a failed single call. Never a dict, so `isinstance(resp, dict)` checks hold."""

    error_class: ErrorClass
    error_code: str | None


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class _OpState:
    service: str
    region: str | None
    operation: str
    calls: int = 0
    ok_calls: int = 0
    partial_calls: int = 0
    failed_calls: int = 0
    items: int = 0
    pages: int = 0
    duration_ms: int = 0
    error_code: str | None = None
    error_class: ErrorClass | None = None
    forced: CollectionStatus | None = None
    details: list[str] = field(default_factory=list)
    started_at: str | None = None

    def status(self) -> CollectionStatus:
        if self.calls == 0:
            return self.forced or CollectionStatus.NOT_APPLICABLE
        if self.failed_calls == 0 and self.partial_calls == 0:
            return CollectionStatus.SUCCESS
        if self.ok_calls == 0 and self.partial_calls == 0:
            return CollectionStatus.FAILED
        return CollectionStatus.PARTIAL


class CollectContext:
    def __init__(
        self,
        session: GuardedSession,
        clock: Clock | None = None,
        dump_dir: Path | None = None,
    ) -> None:
        self.session = session
        self.clock: Clock = clock or (lambda: datetime.now(UTC))
        self.dump_dir = dump_dir
        self.raw = RawData()
        self._ops: dict[tuple[str, str | None, str], _OpState] = {}
        self._lock = threading.Lock()
        self._dump_seq = 0

    # ------------------------------------------------------------------ bookkeeping

    def _state(self, service: str, region: str | None, operation: str) -> _OpState:
        key = (service, region, operation)
        with self._lock:
            st = self._ops.get(key)
            if st is None:
                st = self._ops[key] = _OpState(service, region, operation)
            return st

    def collected_at(self, service: str, region: str | None, operation: str) -> str | None:
        st = self._ops.get((service, region, operation))
        return st.started_at if st else None

    def status_of(self, service: str, region: str | None, operation: str) -> CollectionStatus:
        st = self._ops.get((service, region, operation))
        return st.status() if st else CollectionStatus.NOT_APPLICABLE

    def mark(
        self,
        service: str,
        region: str | None,
        operation: str,
        status: CollectionStatus,
        detail: str | None = None,
        error_class: ErrorClass | None = None,
    ) -> None:
        """Record an operation that was not called (skipped / not_applicable)."""
        st = self._state(service, region, operation)
        with self._lock:
            if st.calls == 0:
                st.forced = status
                if error_class is not None:
                    st.error_class = error_class
            if detail:
                st.details.append(detail)

    def note(self, service: str, region: str | None, operation: str, detail: str) -> None:
        st = self._state(service, region, operation)
        with self._lock:
            st.details.append(detail)

    def operations(self) -> list[CollectionOperation]:
        out = []
        for st in self._ops.values():
            out.append(
                CollectionOperation(
                    service=st.service,
                    region=st.region,
                    operation=st.operation,
                    status=st.status(),
                    error_code=st.error_code,
                    error_class=st.error_class,
                    items=st.items,
                    pages=st.pages,
                    duration_ms=st.duration_ms,
                    required_iam_action=iam_action_for(st.service, st.operation),
                    detail="; ".join(st.details) or None,
                )
            )
        return sorted(out, key=lambda o: (o.service, o.region or "", o.operation))

    # ------------------------------------------------------------------ calls

    def _begin(self, st: _OpState) -> datetime:
        log.debug("call %s:%s region=%s", st.service, st.operation, st.region)
        start = self.clock()
        with self._lock:
            st.calls += 1
            if st.started_at is None:
                st.started_at = iso(start)
        return start

    def _end(self, st: _OpState, start: datetime) -> None:
        elapsed = int((self.clock() - start).total_seconds() * 1000)
        with self._lock:
            st.duration_ms += max(elapsed, 0)

    def _fail(self, st: _OpState, exc: Exception, partial: bool) -> CallFailed:
        if isinstance(exc, ClientError):
            err = exc.response.get("Error", {})
            code = err.get("Code")
            status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            cls = classify_code(code, status)
        else:
            code, cls = type(exc).__name__, ErrorClass.NETWORK
        with self._lock:
            if partial:
                st.partial_calls += 1
            else:
                st.failed_calls += 1
            if st.error_code is None:
                st.error_code, st.error_class = code, cls
        log.warning("%s:%s in %s failed: %s", st.service, st.operation, st.region, code)
        return CallFailed(cls, code)

    def _dump(self, st: _OpState, payload: Any) -> None:
        if self.dump_dir is None:
            return
        with self._lock:
            self._dump_seq += 1
            seq = self._dump_seq
        name = f"{seq:05d}_{st.service}_{st.region or 'global'}_{st.operation}.json"
        path = self.dump_dir / name
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, default=str, ensure_ascii=False)

    def call(
        self,
        service: str,
        region: str | None,
        operation: str,
        fn: Callable[[], dict[str, Any]],
        not_configured_ok: bool = False,
    ) -> dict[str, Any] | _NotConfigured | CallFailed:
        """Single API call. Returns the response, NOT_CONFIGURED, or CallFailed."""
        st = self._state(service, region, operation)
        start = self._begin(st)
        try:
            resp = fn()
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code")
            if not_configured_ok and code in NOT_CONFIGURED_CODES:
                with self._lock:
                    st.ok_calls += 1
                    st.pages += 1
                self._end(st, start)
                return NOT_CONFIGURED
            failed = self._fail(st, e, partial=False)
            self._end(st, start)
            return failed
        except NETWORK_EXCEPTIONS as e:
            failed = self._fail(st, e, partial=False)
            self._end(st, start)
            return failed
        resp.pop("ResponseMetadata", None)
        self._dump(st, resp)
        with self._lock:
            st.ok_calls += 1
            st.pages += 1
            st.items += 1  # single calls count responses; result keys differ per operation
        self._end(st, start)
        return resp

    def paginate(
        self,
        service: str,
        region: str | None,
        operation: str,
        paginator: Any,
        result_key: str,
        **params: Any,
    ) -> tuple[list[Any], CollectionStatus]:
        """Paginated call. Items from pages received before a failure are kept (status partial)."""
        st = self._state(service, region, operation)
        start = self._begin(st)
        items: list[Any] = []
        pages = 0
        try:
            for page in paginator.paginate(**params):
                page.pop("ResponseMetadata", None)
                self._dump(st, page)
                pages += 1
                items.extend(page.get(result_key, []) or [])
        except RECOVERABLE as e:
            self._fail(st, e, partial=pages > 0)
            with self._lock:
                st.pages += pages
                st.items += len(items)
            self._end(st, start)
            return items, CollectionStatus.PARTIAL if pages else CollectionStatus.FAILED
        with self._lock:
            st.ok_calls += 1
            st.pages += pages
            st.items += len(items)
        self._end(st, start)
        return items, CollectionStatus.SUCCESS


def chunks(seq: list[Any], size: int) -> Iterable[list[Any]]:
    for i in range(0, len(seq), size):
        yield seq[i : i + size]
