"""Lambda collector (SPEC §5.1). Environment variables are removed by the sanitize hook."""

from __future__ import annotations

from infraviz.collectors.base import CollectContext
from infraviz.schema.enums import CollectionStatus

SERVICE = "lambda"

FIELDS_USED: dict[str, list[str]] = {
    "ListFunctions": [
        "Functions[].FunctionName",
        "Functions[].FunctionArn",
        "Functions[].Runtime",
        "Functions[].Role",
        "Functions[].VpcConfig.VpcId",
        "Functions[].VpcConfig.SubnetIds",
        "Functions[].VpcConfig.SecurityGroupIds",
        "Functions[].VpcConfig.Ipv6AllowedForDualStack",
    ],
    "ListTags": ["Tags"],
}


def collect(ctx: CollectContext, region: str) -> None:
    client = ctx.session.client(SERVICE, region)
    raw = ctx.raw.region(region)
    functions, _ = ctx.paginate(
        SERVICE, region, "ListFunctions", client.get_paginator("list_functions"), "Functions"
    )
    raw["lambda:ListFunctions"] = functions
    tags: dict[str, dict[str, str] | None] = {}
    raw["lambda:ListTags"] = tags
    if not functions:
        ctx.mark(SERVICE, region, "ListTags", CollectionStatus.NOT_APPLICABLE)
    for fn in functions:
        arn = fn["FunctionArn"]
        resp = ctx.call(SERVICE, region, "ListTags", lambda: client.list_tags(Resource=arn))
        tags[arn] = dict(resp.get("Tags", {})) if isinstance(resp, dict) else None
