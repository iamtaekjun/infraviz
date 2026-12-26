"""ELBv2 collector (SPEC §5.1). Classic Load Balancer is not supported (§5.6)."""

from __future__ import annotations

from typing import Any

from infraviz.collectors.base import CollectContext, chunks
from infraviz.schema.enums import CollectionStatus

SERVICE = "elbv2"

FIELDS_USED: dict[str, list[str]] = {
    "DescribeLoadBalancers": [
        "LoadBalancers[].LoadBalancerArn",
        "LoadBalancers[].LoadBalancerName",
        "LoadBalancers[].DNSName",
        "LoadBalancers[].Scheme",
        "LoadBalancers[].VpcId",
        "LoadBalancers[].Type",
        "LoadBalancers[].IpAddressType",
        "LoadBalancers[].SecurityGroups",
        "LoadBalancers[].AvailabilityZones[].ZoneName",
        "LoadBalancers[].AvailabilityZones[].SubnetId",
        "LoadBalancers[].AvailabilityZones[].LoadBalancerAddresses[].AllocationId",
        "LoadBalancers[].AvailabilityZones[].LoadBalancerAddresses[].PrivateIPv4Address",
        "LoadBalancers[].AvailabilityZones[].LoadBalancerAddresses[].IPv6Address",
    ],
    "DescribeListeners": [
        "Listeners[].ListenerArn",
        "Listeners[].LoadBalancerArn",
        "Listeners[].Protocol",
        "Listeners[].Port",
        "Listeners[].DefaultActions[].Type",
        "Listeners[].DefaultActions[].Order",
        "Listeners[].DefaultActions[].TargetGroupArn",
        "Listeners[].DefaultActions[].ForwardConfig.TargetGroups[].TargetGroupArn",
        "Listeners[].DefaultActions[].ForwardConfig.TargetGroups[].Weight",
        "Listeners[].DefaultActions[].ForwardConfig.TargetGroupStickinessConfig.Enabled",
        "Listeners[].DefaultActions[].AuthenticateOidcConfig.OnUnauthenticatedRequest",
        "Listeners[].DefaultActions[].AuthenticateOidcConfig.Scope",
        "Listeners[].DefaultActions[].AuthenticateCognitoConfig.OnUnauthenticatedRequest",
        "Listeners[].DefaultActions[].AuthenticateCognitoConfig.Scope",
    ],
    "DescribeRules": [
        "Rules[].RuleArn",
        "Rules[].Priority",
        "Rules[].IsDefault",
        "Rules[].Conditions[].Field",
        "Rules[].Conditions[].Values",
        "Rules[].Actions[].Type",
        "Rules[].Actions[].Order",
        "Rules[].Actions[].TargetGroupArn",
        "Rules[].Actions[].ForwardConfig.TargetGroups[].TargetGroupArn",
        "Rules[].Actions[].ForwardConfig.TargetGroups[].Weight",
    ],
    "DescribeTargetGroups": [
        "TargetGroups[].TargetGroupArn",
        "TargetGroups[].TargetGroupName",
        "TargetGroups[].TargetType",
        "TargetGroups[].Protocol",
        "TargetGroups[].Port",
        "TargetGroups[].VpcId",
        "TargetGroups[].HealthCheckProtocol",
        "TargetGroups[].HealthCheckPort",
        "TargetGroups[].HealthCheckPath",
    ],
    "DescribeTargetHealth": [
        "TargetHealthDescriptions[].Target.Id",
        "TargetHealthDescriptions[].Target.Port",
        "TargetHealthDescriptions[].Target.AvailabilityZone",
        "TargetHealthDescriptions[].TargetHealth.State",
    ],
    "DescribeTags": [
        "TagDescriptions[].ResourceArn",
        "TagDescriptions[].Tags[].Key",
        "TagDescriptions[].Tags[].Value",
    ],
}


def collect(ctx: CollectContext, region: str) -> None:
    client = ctx.session.client(SERVICE, region)
    raw = ctx.raw.region(region)

    lbs, _ = ctx.paginate(
        SERVICE,
        region,
        "DescribeLoadBalancers",
        client.get_paginator("describe_load_balancers"),
        "LoadBalancers",
    )
    raw["elbv2:DescribeLoadBalancers"] = lbs

    listeners: dict[str, list[dict[str, Any]] | None] = {}
    rules: dict[str, list[dict[str, Any]] | None] = {}
    raw["elbv2:DescribeListeners"] = listeners
    raw["elbv2:DescribeRules"] = rules
    if not lbs:
        ctx.mark(SERVICE, region, "DescribeListeners", CollectionStatus.NOT_APPLICABLE)
    listener_paginator = client.get_paginator("describe_listeners")
    rules_paginator = client.get_paginator("describe_rules")
    any_alb_listener = False
    for lb in lbs:
        arn = lb["LoadBalancerArn"]
        items, status = ctx.paginate(
            SERVICE,
            region,
            "DescribeListeners",
            listener_paginator,
            "Listeners",
            LoadBalancerArn=arn,
        )
        listeners[arn] = items if status == CollectionStatus.SUCCESS else None
        if lb.get("Type") != "application":
            continue
        for listener in items:
            any_alb_listener = True
            rule_items, rule_status = ctx.paginate(
                SERVICE,
                region,
                "DescribeRules",
                rules_paginator,
                "Rules",
                ListenerArn=listener["ListenerArn"],
            )
            ok = rule_status == CollectionStatus.SUCCESS
            rules[listener["ListenerArn"]] = rule_items if ok else None
    if not any_alb_listener:
        ctx.mark(SERVICE, region, "DescribeRules", CollectionStatus.NOT_APPLICABLE)

    tgs, _ = ctx.paginate(
        SERVICE,
        region,
        "DescribeTargetGroups",
        client.get_paginator("describe_target_groups"),
        "TargetGroups",
    )
    raw["elbv2:DescribeTargetGroups"] = tgs
    health: dict[str, list[dict[str, Any]] | None] = {}
    raw["elbv2:DescribeTargetHealth"] = health
    if not tgs:
        ctx.mark(SERVICE, region, "DescribeTargetHealth", CollectionStatus.NOT_APPLICABLE)
    for tg in tgs:
        arn = tg["TargetGroupArn"]
        resp = ctx.call(
            SERVICE,
            region,
            "DescribeTargetHealth",
            lambda: client.describe_target_health(TargetGroupArn=arn),
        )
        health[arn] = resp.get("TargetHealthDescriptions", []) if isinstance(resp, dict) else None

    tags: dict[str, dict[str, str]] = {}
    raw["elbv2:DescribeTags"] = tags
    arns = [lb["LoadBalancerArn"] for lb in lbs] + [tg["TargetGroupArn"] for tg in tgs]
    if not arns:
        ctx.mark(SERVICE, region, "DescribeTags", CollectionStatus.NOT_APPLICABLE)
    for batch in chunks(arns, 20):
        resp = ctx.call(
            SERVICE,
            region,
            "DescribeTags",
            lambda: client.describe_tags(ResourceArns=batch),
        )
        if isinstance(resp, dict):
            for desc in resp.get("TagDescriptions", []):
                tags[desc["ResourceArn"]] = {
                    t["Key"]: t.get("Value", "") for t in desc.get("Tags", [])
                }
