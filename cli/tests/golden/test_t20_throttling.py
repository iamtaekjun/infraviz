"""T20: throttling then success. Exercises botocore's real retry path at the HTTP layer
(the fake world answers at before-call, which skips retries, so it cannot test this)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from botocore.awsrequest import AWSResponse

from infraviz.collectors import ecs
from infraviz.collectors.base import CollectContext
from infraviz.schema.enums import CollectionStatus
from infraviz.session import GuardedSession


class _Raw:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def stream(self, **_: Any) -> Any:
        yield self._body


def test_t20_throttled_then_success(monkeypatch: pytest.MonkeyPatch) -> None:
    replies = [
        (400, {"__type": "ThrottlingException", "message": "Rate exceeded"}),
        (200, {"clusterArns": []}),
    ]
    sent: list[str] = []

    def fake_send(self: Any, request: Any) -> AWSResponse:
        sent.append(request.headers.get("X-Amz-Target", b"").decode())
        status, body = replies.pop(0) if replies else (200, {"clusterArns": []})
        return AWSResponse(
            request.url, status, {"x-amzn-RequestId": "r"}, _Raw(json.dumps(body).encode())
        )

    monkeypatch.setattr("botocore.endpoint.Endpoint._send", fake_send)
    monkeypatch.setattr("time.sleep", lambda _s: None)
    ctx = CollectContext(GuardedSession(region_name="ap-northeast-2"))
    ecs.collect(ctx, "ap-northeast-2")
    assert ctx.status_of("ecs", "ap-northeast-2", "ListClusters") == CollectionStatus.SUCCESS
    assert sent.count(sent[0]) == 2  # first attempt throttled, retried once
