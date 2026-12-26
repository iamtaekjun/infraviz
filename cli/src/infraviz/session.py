"""GuardedSession: the only place that creates boto3 clients (SPEC §9.2).

Every API call passes the `before-call` allowlist check before the request is
signed or sent. Paginators go through the same event, so they need no special case.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import (
    ClientError,
    ConnectionClosedError,
    ConnectTimeoutError,
    EndpointConnectionError,
    MissingDependencyException,
    NoCredentialsError,
    NoRegionError,
    ReadTimeoutError,
    SSLError,
)

from infraviz.allowlist import is_allowed
from infraviz.sanitize import after_call_handler

__all__ = [
    "NETWORK_EXCEPTIONS",
    "ClientError",
    "ForbiddenOperationError",
    "GuardedSession",
    "MissingDependencyException",
    "NoCredentialsError",
    "NoRegionError",
    "sdk_versions",
]

# Network-level failures (SPEC §5.2): classified as error_class "network", never "permission".
NETWORK_EXCEPTIONS: tuple[type[Exception], ...] = (
    EndpointConnectionError,
    ConnectTimeoutError,
    ReadTimeoutError,
    ConnectionClosedError,
    SSLError,
)


class ForbiddenOperationError(RuntimeError):
    """Raised when code tries to call an operation that is not in ALLOWLIST. Never caught."""

    def __init__(self, service: str, operation: str) -> None:
        super().__init__(f"{service}:{operation} is not in ALLOWLIST")
        self.service = service
        self.operation = operation


def _before_call_guard(model: Any, **_: Any) -> None:
    # VERIFY: V-001 — before-call handler signature (model, params, request_signer, context).
    service = model.service_model.service_name
    if not is_allowed(service, model.name):
        raise ForbiddenOperationError(service, model.name)


def lock_down_sdk_loggers() -> None:
    """botocore DEBUG logs can include response bodies (§9.5). Applies even with --debug."""
    for name in ("botocore", "boto3", "urllib3", "s3transfer"):
        logging.getLogger(name).setLevel(logging.WARNING)


def sdk_versions() -> dict[str, str]:
    import botocore

    return {"boto3": boto3.__version__, "botocore": botocore.__version__}


_RETRY_CONFIG = Config(retries={"mode": "adaptive", "max_attempts": 10})


class GuardedSession:
    def __init__(
        self,
        profile_name: str | None = None,
        region_name: str | None = None,
        boto_session: boto3.Session | None = None,
        on_client_created: Callable[[Any, str, str | None], None] | None = None,
    ) -> None:
        lock_down_sdk_loggers()
        self._session = boto_session or boto3.Session(
            profile_name=profile_name, region_name=region_name
        )
        # Test seam: lets the fake AWS world attach its responder to each new client.
        self._on_client_created = on_client_created

    @property
    def region_name(self) -> str | None:
        return self._session.region_name

    def client(self, service: str, region: str | None = None) -> Any:
        # boto3-stubs overloads client() per service literal; services here are runtime strings.
        session: Any = self._session
        client = session.client(service, region_name=region, config=_RETRY_CONFIG)
        events = client.meta.events
        # Event names are hierarchical; the bare name matches every operation of this client.
        # `provide-client-params` is the first event of every API call (before parameter build,
        # serialization and signing) and no other component hooks it, so handler ordering cannot
        # bypass the guard. `before-call` (SPEC §9.2) is kept as a second check.
        # (botocore Stubber registers its own handlers with register_first on later events.)
        events.register_first("provide-client-params", _before_call_guard)
        events.register_first("before-call", _before_call_guard)
        events.register("after-call", after_call_handler)
        if self._on_client_created is not None:
            self._on_client_created(client, service, region)
        return client
