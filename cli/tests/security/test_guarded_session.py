"""§9.2 runtime guard: forbidden operations raise before any HTTP request is sent."""

from __future__ import annotations

import pytest
from botocore.stub import Stubber

from infraviz.session import ForbiddenOperationError, GuardedSession


@pytest.fixture
def no_http(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    sent: list[object] = []

    def _send(self: object, request: object) -> None:
        sent.append(request)
        raise AssertionError("HTTP request was sent")

    monkeypatch.setattr("botocore.endpoint.Endpoint._send", _send)
    return sent


@pytest.mark.parametrize(
    ("service", "method", "kwargs"),
    [
        ("ec2", "terminate_instances", {"InstanceIds": ["i-123"]}),
        ("secretsmanager", "get_secret_value", {"SecretId": "x"}),
        ("s3", "get_object", {"Bucket": "b", "Key": "k"}),
        ("s3", "get_bucket_policy", {"Bucket": "b"}),
        ("s3", "head_bucket", {"Bucket": "b"}),
        ("lambda", "get_function", {"FunctionName": "f"}),
    ],
)
def test_forbidden_operation_raises_without_http(
    no_http: list[object], service: str, method: str, kwargs: dict[str, object]
) -> None:
    client = GuardedSession(region_name="ap-northeast-2").client(service)
    # No responses queued: a call that slipped past the guard would fail with a Stubber error.
    with Stubber(client), pytest.raises(ForbiddenOperationError):
        getattr(client, method)(**kwargs)
    assert no_http == []


def test_forbidden_paginator_raises(no_http: list[object]) -> None:
    client = GuardedSession(region_name="ap-northeast-2").client("ec2")
    paginator = client.get_paginator("describe_snapshots")
    with pytest.raises(ForbiddenOperationError):
        next(iter(paginator.paginate(OwnerIds=["self"])))
    assert no_http == []


def test_allowed_operation_passes_guard() -> None:
    client = GuardedSession(region_name="ap-northeast-2").client("ec2")
    with Stubber(client) as stub:
        stub.add_response("describe_vpcs", {"Vpcs": []})
        assert client.describe_vpcs()["Vpcs"] == []


def test_sanitize_runs_on_allowed_response() -> None:
    client = GuardedSession(region_name="ap-northeast-2").client("lambda")
    response = {
        "Functions": [
            {
                "FunctionName": "f",
                "FunctionArn": "arn:aws:lambda:ap-northeast-2:123456789012:function:f",
                "Environment": {"Variables": {"API_KEY": "SENTINEL-4f2a", "X": "y"}},
            }
        ]
    }
    with Stubber(client) as stub:
        stub.add_response("list_functions", response)
        out = client.list_functions()
    fn = out["Functions"][0]
    assert "Environment" not in fn
    assert fn["_infraviz_env_var_count"] == 2
    assert "SENTINEL-4f2a" not in repr(out)
    assert "API_KEY" not in repr(out)
