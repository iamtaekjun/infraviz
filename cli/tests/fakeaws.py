"""Stateful fake AWS for mock-integration tests.

Works like botocore's Stubber (a `before-call` handler that returns a parsed response) but
answers by operation and parameters instead of a fixed call order. Because it plugs into the
normal client event chain, the allowlist guard (provide-client-params) and the after-call
sanitize hook run exactly as in production.

The world stores AWS-shaped items:
    world.put("ec2", region, "DescribeVpcs", [ {...}, ... ])            # list operations
    world.put_keyed("elbv2", region, "DescribeListeners", lb_arn, [...]) # per-parameter
    world.fail("rds", region, "DescribeDBInstances", "AccessDenied")   # error injection
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any

import botocore.session
from botocore.awsrequest import AWSResponse
from botocore.exceptions import EndpointConnectionError

from infraviz.session import GuardedSession

_PAGINATORS: dict[str, dict[str, Any]] = {}


def _paginator_config(service: str) -> dict[str, Any]:
    if service not in _PAGINATORS:
        try:
            _PAGINATORS[service] = (
                botocore.session.get_session().get_paginator_model(service)._paginator_config
            )
        except Exception:
            _PAGINATORS[service] = {}
    return _PAGINATORS[service]


# Parameter that selects a keyed response, per (service, Operation).
KEY_PARAMS: dict[tuple[str, str], str] = {
    ("elbv2", "DescribeListeners"): "LoadBalancerArn",
    ("elbv2", "DescribeRules"): "ListenerArn",
    ("elbv2", "DescribeTargetHealth"): "TargetGroupArn",
    ("ecs", "ListServices"): "cluster",
    ("ecs", "ListTasks"): "serviceName",
    ("lambda", "ListTags"): "Resource",
    ("s3", "GetBucketLocation"): "Bucket",
    ("s3", "GetPublicAccessBlock"): "Bucket",
    ("s3", "GetBucketPolicyStatus"): "Bucket",
    ("s3", "GetBucketAcl"): "Bucket",
    ("s3", "GetBucketTagging"): "Bucket",
    ("ec2", "GetManagedPrefixListEntries"): "PrefixListId",
}

# Operations whose request lists IDs to filter a stored list: (param, item id field).
FILTER_PARAMS: dict[tuple[str, str], tuple[str, str]] = {
    ("elbv2", "DescribeTags"): ("ResourceArns", "ResourceArn"),
    ("ecs", "DescribeClusters"): ("clusters", "clusterArn"),
    ("ecs", "DescribeServices"): ("services", "serviceArn"),
    ("ecs", "DescribeTasks"): ("tasks", "taskArn"),
    ("ec2", "DescribeManagedPrefixLists"): ("PrefixListIds", "PrefixListId"),
}

# Non-paginated list responses: result key.
RESULT_KEYS: dict[tuple[str, str], str] = {
    ("elbv2", "DescribeTags"): "TagDescriptions",
    ("elbv2", "DescribeTargetHealth"): "TargetHealthDescriptions",
    ("ecs", "DescribeClusters"): "clusters",
    ("ecs", "DescribeServices"): "services",
    ("ecs", "DescribeTasks"): "tasks",
    ("ec2", "DescribeRegions"): "Regions",
}


@dataclass
class Failure:
    code: str | None = None  # ClientError code; None = network error
    status: int = 400
    call: int | None = None  # fail only on the n-th call (1-based) of this (op, key); None = all
    page: int | None = None  # fail only when this page (1-based) is requested
    remaining: int | None = None  # number of times to fail (None = unlimited)


@dataclass
class World:
    account: str = "123456789012"
    partition: str = "aws"
    page_size: int | None = None
    data: dict[tuple[str, str | None, str], Any] = field(default_factory=dict)
    keyed: dict[tuple[str, str | None, str], dict[str, Any]] = field(default_factory=dict)
    failures: dict[tuple[str, str | None, str, str | None], list[Failure]] = field(
        default_factory=dict
    )
    calls: dict[tuple[str, str | None, str, str | None], int] = field(default_factory=dict)
    log: list[tuple[str, str | None, str, dict[str, Any]]] = field(default_factory=list)

    # ---------------------------------------------------------------- setup

    def put(self, service: str, region: str | None, op: str, value: Any) -> None:
        self.data[(service, region, op)] = value

    def add(self, service: str, region: str | None, op: str, item: dict[str, Any]) -> None:
        self.data.setdefault((service, region, op), []).append(item)

    def put_keyed(self, service: str, region: str | None, op: str, key: str, value: Any) -> None:
        self.keyed.setdefault((service, region, op), {})[key] = value

    def fail(
        self,
        service: str,
        region: str | None,
        op: str,
        code: str | None = "AccessDenied",
        status: int = 403,
        key: str | None = None,
        page: int | None = None,
        call: int | None = None,
        times: int | None = None,
    ) -> None:
        self.failures.setdefault((service, region, op, key), []).append(
            Failure(code, status, call, page, times)
        )

    # ---------------------------------------------------------------- wiring

    def session(self, region: str = "ap-northeast-2") -> GuardedSession:
        return GuardedSession(region_name=region, on_client_created=self._attach)

    def _attach(self, client: Any, service: str, region: str | None) -> None:
        # S3 / STS are global: answers are keyed by region None regardless of client region.
        scope = None if service in ("s3control", "sts") else region
        if service == "s3":
            scope = region  # bucket-level calls use the bucket region client

        def capture(params: dict[str, Any], context: dict[str, Any], **_: Any) -> None:
            context["fake_params"] = copy.deepcopy(params)

        def respond(model: Any, context: dict[str, Any], **_: Any) -> tuple[Any, dict[str, Any]]:
            params = context.get("fake_params", {})
            return self._respond(service, scope, model.name, params)

        client.meta.events.register("before-parameter-build", capture)
        client.meta.events.register("before-call", respond)

    # ---------------------------------------------------------------- answering

    def _respond(
        self, service: str, region: str | None, op: str, params: dict[str, Any]
    ) -> tuple[Any, dict[str, Any]]:
        if service == "s3" and op in ("ListBuckets", "GetBucketLocation"):
            region = None
        self.log.append((service, region, op, params))
        key_param = KEY_PARAMS.get((service, op))
        key = params.get(key_param) if key_param else None
        counter = (service, region, op, key)
        self.calls[counter] = self.calls.get(counter, 0) + 1

        pag = _paginator_config(service).get(op)
        token = (
            params.get(pag["input_token"]) if pag and isinstance(pag["input_token"], str) else None
        )
        offset = int(token) if token else 0
        page_no = (offset // self.page_size + 1) if self.page_size else 1

        for fkey in ((service, region, op, key), (service, region, op, None)):
            for f in self.failures.get(fkey, []):
                if f.remaining == 0:
                    continue
                if f.call is not None and f.call != self.calls[counter]:
                    continue
                if f.page is not None and f.page != page_no:
                    continue
                if f.remaining is not None:
                    f.remaining -= 1
                if f.code is None:
                    raise EndpointConnectionError(endpoint_url=f"https://{service}.example")
                return _error(f.code, f.status)

        if key_param:
            store = self.keyed.get((service, region, op), {})
            if key not in store:
                return _ok(_empty(service, op, pag))
            value = store[key]
        else:
            value = self.data.get((service, region, op), _empty(service, op, pag))

        if isinstance(value, dict):  # full response given verbatim
            return _ok(copy.deepcopy(value))

        items = copy.deepcopy(value)
        filt = FILTER_PARAMS.get((service, op))
        if filt:
            wanted = set(params.get(filt[0], []))
            items = [i for i in items if i.get(filt[1]) in wanted]
        if pag:
            result_key = pag["result_key"]
            result_key = result_key if isinstance(result_key, str) else result_key[0]
            resp: dict[str, Any] = {}
            if self.page_size:
                chunk = items[offset : offset + self.page_size]
                if offset + self.page_size < len(items):
                    resp[pag["output_token"]] = str(offset + self.page_size)
            else:
                chunk = items
            resp[result_key] = chunk
            return _ok(resp)
        return _ok({RESULT_KEYS.get((service, op), "Items"): items})


def _empty(service: str, op: str, pag: dict[str, Any] | None) -> dict[str, Any]:
    if pag:
        rk = pag["result_key"]
        return {rk if isinstance(rk, str) else rk[0]: []}
    if (service, op) in RESULT_KEYS:
        return {RESULT_KEYS[(service, op)]: []}
    return {}


def _ok(parsed: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
    parsed.setdefault("ResponseMetadata", {"HTTPStatusCode": 200})
    return AWSResponse(None, 200, {}, None), parsed


def _error(code: str, status: int) -> tuple[Any, dict[str, Any]]:
    parsed = {
        "Error": {"Code": code, "Message": f"fake {code}"},
        "ResponseMetadata": {"HTTPStatusCode": status},
    }
    return AWSResponse(None, status, {}, None), parsed
