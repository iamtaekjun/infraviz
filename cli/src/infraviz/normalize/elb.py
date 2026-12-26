"""Load balancer and target group normalization (SPEC §6.4, §6.5).

LB-managed ENIs are never linked to their LB: the only evidence would be the ENI description
string, which is a heuristic (SPEC §6.4).
"""

from __future__ import annotations

from typing import Any

from infraviz.normalize import ids
from infraviz.normalize.evidence import DERIVE_IP_TARGET_ENI
from infraviz.normalize.graph import Graph
from infraviz.schema.enums import RelationshipKind as K

S = "elbv2"
_AUTH_TYPES = ("authenticate-oidc", "authenticate-cognito")


def _action(a: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"order": a.get("Order"), "type": a["Type"]}
    if a["Type"] == "forward":
        fc = a.get("ForwardConfig") or {}
        groups = fc.get("TargetGroups") or (
            [{"TargetGroupArn": a["TargetGroupArn"], "Weight": 1}]
            if a.get("TargetGroupArn")
            else []
        )
        out["forward"] = {
            "target_groups": [
                {"arn": t["TargetGroupArn"], "weight": t.get("Weight", 1)} for t in groups
            ],
            "stickiness_enabled": bool(
                (fc.get("TargetGroupStickinessConfig") or {}).get("Enabled")
            ),
        }
    cfg = a.get("AuthenticateOidcConfig") or a.get("AuthenticateCognitoConfig")
    if a["Type"] in _AUTH_TYPES and cfg is not None:
        out["authenticate"] = {
            "on_unauthenticated_request": cfg.get("OnUnauthenticatedRequest"),
            "scope": cfg.get("Scope"),
        }
    return out


def _actions(actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_action(a) for a in sorted(actions, key=lambda a: a.get("Order") or 0)]


def _rule(r: dict[str, Any]) -> dict[str, Any]:
    default = r.get("IsDefault") or r.get("Priority") == "default"
    conditions = []
    for c in r.get("Conditions", []):
        cond = {k: v for k, v in c.items() if k not in ("Field", "Values")}
        cond["field"] = c.get("Field", "")
        cond["values"] = list(c.get("Values", []))
        conditions.append(cond)
    return {
        "arn": r["RuleArn"],
        "priority": "default" if default else int(r["Priority"]),
        "conditions": conditions,
        "actions": _actions(r.get("Actions", [])),
    }


def _effective_rules(
    lb_type: str, listener: dict[str, Any], rules: list[dict[str, Any]] | None
) -> tuple[list[dict[str, Any]], bool]:
    """Rules used for listener_forwards. Falls back to DefaultActions when rules are missing."""
    if lb_type == "application" and rules is not None:
        return [_rule(r) for r in rules], True
    default = {
        "arn": None,
        "priority": "default",
        "conditions": [],
        "actions": _actions(listener.get("DefaultActions", [])),
    }
    return [default], False


def build_nodes(g: Graph, raw: dict[str, Any], region: str) -> None:
    tags_by_arn: dict[str, dict[str, str]] = raw.get("elbv2:DescribeTags", {})
    listeners_by_lb: dict[str, Any] = raw.get("elbv2:DescribeListeners", {})
    rules_by_listener: dict[str, Any] = raw.get("elbv2:DescribeRules", {})
    for lb in raw.get("elbv2:DescribeLoadBalancers", []):
        arn = lb["LoadBalancerArn"]
        vpc = g.lookup(region, lb.get("VpcId"))
        if vpc is None:
            g.note(S, region, "DescribeLoadBalancers", f"{arn} not shown: VPC not collected")
            continue
        lb_type = lb.get("Type", "application")
        listeners_raw = listeners_by_lb.get(arn)
        listeners = []
        rules_collected = listeners_raw is not None
        for li in listeners_raw or []:
            rules = rules_by_listener.get(li["ListenerArn"])
            if lb_type == "application" and rules is None:
                rules_collected = False
            listeners.append(
                {
                    "arn": li["ListenerArn"],
                    "protocol": li.get("Protocol", ""),
                    "port": li.get("Port", 0),
                    "default_actions": _actions(li.get("DefaultActions", [])),
                    "rules": [_rule(r) for r in rules or []],
                }
            )
        sgs = lb.get("SecurityGroups") or []
        tags = tags_by_arn.get(arn, {})
        g.add_node(
            arn,
            "load_balancer",
            tags.get("Name") or lb["LoadBalancerName"],
            region,
            vpc,
            [g.ev.api("elbv2:DescribeLoadBalancers", "LoadBalancers[].VpcId", region)],
            {
                "lb_type": lb_type,
                "scheme": lb.get("Scheme", "internal"),
                "ip_address_type": lb.get("IpAddressType", "ipv4"),
                "dns_name": lb.get("DNSName"),
                "security_group_ids": sorted(sgs),
                # VERIFY: V-012 — shape of SecurityGroups for an NLB without SGs.
                "sg_enforced": bool(sgs),
                "az_mappings": [_az_mapping(z) for z in lb.get("AvailabilityZones", [])],
                "listeners": listeners,
                "rules_collected": rules_collected,
            },
            ["elbv2:DescribeLoadBalancers", "elbv2:DescribeListeners", "elbv2:DescribeRules"],
            tags,
        )

    health_by_tg: dict[str, Any] = raw.get("elbv2:DescribeTargetHealth", {})
    for tg in raw.get("elbv2:DescribeTargetGroups", []):
        arn = tg["TargetGroupArn"]
        target_type = tg.get("TargetType", "instance")
        parent: str | None
        if target_type == "lambda":
            parent, field = ids.region_node(region), "TargetGroups[].TargetType"
        else:
            parent, field = g.lookup(region, tg.get("VpcId")), "TargetGroups[].VpcId"
        if parent is None:
            g.note(S, region, "DescribeTargetGroups", f"{arn} not shown: VPC not collected")
            continue
        tags = tags_by_arn.get(arn, {})
        g.add_node(
            arn,
            "target_group",
            tags.get("Name") or tg["TargetGroupName"],
            region,
            parent,
            [g.ev.api("elbv2:DescribeTargetGroups", field, region)],
            {
                "target_type": target_type,
                "protocol": tg.get("Protocol"),
                "port": tg.get("Port"),
                "vpc_id": tg.get("VpcId"),
                "health_check": {
                    "protocol": tg.get("HealthCheckProtocol"),
                    "port": tg.get("HealthCheckPort"),
                    "path": tg.get("HealthCheckPath"),
                },
                "targets": [
                    {
                        "id": d["Target"]["Id"],
                        "port": d["Target"].get("Port"),
                        "az": d["Target"].get("AvailabilityZone"),
                        "health_state": (d.get("TargetHealth") or {}).get("State"),
                    }
                    for d in health_by_tg.get(arn) or []
                ],
            },
            ["elbv2:DescribeTargetGroups", "elbv2:DescribeTargetHealth"],
            tags,
        )


def _az_mapping(z: dict[str, Any]) -> dict[str, Any]:
    # VERIFY: V-010 — content of LoadBalancerAddresses differs between ALB and NLB.
    addrs = z.get("LoadBalancerAddresses", [])
    return {
        "az": z.get("ZoneName", ""),
        "subnet_id": z.get("SubnetId", ""),
        "eip_allocation_ids": sorted(a["AllocationId"] for a in addrs if a.get("AllocationId")),
        "private_ipv4s": sorted(
            a["PrivateIPv4Address"] for a in addrs if a.get("PrivateIPv4Address")
        ),
        "ipv6_addresses": sorted(a["IPv6Address"] for a in addrs if a.get("IPv6Address")),
    }


def build_links(g: Graph, raw: dict[str, Any], region: str) -> None:
    ev = g.ev
    listeners_by_lb: dict[str, Any] = raw.get("elbv2:DescribeListeners", {})
    rules_by_listener: dict[str, Any] = raw.get("elbv2:DescribeRules", {})
    for lb in raw.get("elbv2:DescribeLoadBalancers", []):
        arn = lb["LoadBalancerArn"]
        if arn not in g.nodes:
            continue
        for z in lb.get("AvailabilityZones", []):
            subnet = g.lookup(region, z.get("SubnetId"))
            if subnet is not None:
                g.add_rel(
                    K.LB_IN_SUBNET,
                    arn,
                    subnet,
                    [
                        ev.api(
                            "elbv2:DescribeLoadBalancers",
                            "LoadBalancers[].AvailabilityZones[].SubnetId",
                            region,
                        )
                    ],
                )
        for sg_id in lb.get("SecurityGroups") or []:
            sg = g.lookup(region, sg_id)
            if sg is not None:
                g.add_rel(
                    K.USES_SECURITY_GROUP,
                    arn,
                    sg,
                    [
                        ev.api(
                            "elbv2:DescribeLoadBalancers", "LoadBalancers[].SecurityGroups", region
                        )
                    ],
                )
        lb_type = lb.get("Type", "application")
        for li in listeners_by_lb.get(arn) or []:
            rules, from_rules = _effective_rules(
                lb_type, li, rules_by_listener.get(li["ListenerArn"])
            )
            field = (
                "Rules[].Actions[].ForwardConfig.TargetGroups[].TargetGroupArn"
                if from_rules
                else "Listeners[].DefaultActions[].ForwardConfig.TargetGroups[].TargetGroupArn"
            )
            op = "elbv2:DescribeRules" if from_rules else "elbv2:DescribeListeners"
            for rule in rules:
                needs_auth = any(a["type"] in _AUTH_TYPES for a in rule["actions"])
                for action in rule["actions"]:
                    for tgw in (action.get("forward") or {}).get("target_groups", []):
                        disc = f"{li.get('Port')}:{rule['priority']}:{action['order']}"
                        if tgw["arn"] not in g.nodes:
                            g.add_unresolved(
                                arn,
                                "listener_forwards",
                                "not_collected",
                                f"target group {tgw['arn']} not collected",
                                discriminator=f"{disc}:{tgw['arn']}",
                            )
                            continue
                        g.add_rel(
                            K.LISTENER_FORWARDS,
                            arn,
                            tgw["arn"],
                            [ev.api(op, field, region)],
                            discriminator=disc,
                            properties={
                                "weight": tgw["weight"],
                                "rule_arn": rule["arn"],
                                "requires_authentication": needs_auth,
                            },
                        )

    _targets(g, raw, region)


def _eni_ip_index(g: Graph, raw: dict[str, Any], region: str) -> dict[tuple[str, str], list[str]]:
    index: dict[tuple[str, str], list[str]] = {}
    for eni in raw.get("ec2:DescribeNetworkInterfaces", []):
        node = g.lookup(region, eni["NetworkInterfaceId"])
        if node is None:
            continue
        for a in eni.get("PrivateIpAddresses", []):
            index.setdefault((eni.get("VpcId", ""), a["PrivateIpAddress"]), []).append(node)
    return index


def _targets(g: Graph, raw: dict[str, Any], region: str) -> None:
    ev = g.ev
    ip_index = _eni_ip_index(g, raw, region)
    enis_ok = g.ok("ec2", region, "DescribeNetworkInterfaces")
    health_by_tg: dict[str, Any] = raw.get("elbv2:DescribeTargetHealth", {})
    for tg in raw.get("elbv2:DescribeTargetGroups", []):
        tg_arn = tg["TargetGroupArn"]
        if tg_arn not in g.nodes:
            continue
        target_type = tg.get("TargetType", "instance")
        vpc_id = tg.get("VpcId") or ""
        for d in health_by_tg.get(tg_arn) or []:
            t = d["Target"]
            tid, port = t["Id"], t.get("Port")
            disc = str(port) if port is not None else None
            api = [
                ev.api("elbv2:DescribeTargetHealth", "TargetHealthDescriptions[].Target.Id", region)
            ]
            if target_type == "ip":
                _ip_target(g, region, tg_arn, vpc_id, tid, t, disc, ip_index, enis_ok)
                continue
            if target_type == "instance":
                target = g.lookup(region, tid)
            else:  # lambda, alb: Target.Id is the ARN
                target = tid if tid in g.nodes else None
            if target is None:
                g.add_unresolved(
                    tg_arn,
                    "targets",
                    "not_collected",
                    f"target {tid} not collected",
                    discriminator=tid,
                )
                continue
            g.add_rel(K.TARGETS, tg_arn, target, api, discriminator=disc)


def _ip_target(
    g: Graph,
    region: str,
    tg_arn: str,
    vpc_id: str,
    ip: str,
    target: dict[str, Any],
    disc: str | None,
    ip_index: dict[tuple[str, str], list[str]],
    enis_ok: bool,
) -> None:
    ev = g.ev
    if target.get("AvailabilityZone") == "all":
        _external_ip(g, region, tg_arn, vpc_id, ip, disc, "Target.AvailabilityZone")
        return
    if not enis_ok:
        g.add_unresolved(
            tg_arn,
            "targets",
            "not_collected",
            f"ENIs not fully collected; cannot resolve IP target {ip}",
            discriminator=ip,
        )
        return
    matches = ip_index.get((vpc_id, ip), [])
    if len(matches) == 1:
        g.add_rel(
            K.TARGETS,
            tg_arn,
            matches[0],
            [
                ev.derive(
                    DERIVE_IP_TARGET_ENI,
                    region,
                    [
                        ev.node_premise(matches[0], "properties.private_ipv4s"),
                        ev.node_premise(tg_arn, "properties.targets"),
                    ],
                )
            ],
            certainty="derived",
            discriminator=disc,
        )
    elif not matches:
        _external_ip(g, region, tg_arn, vpc_id, ip, disc, "Target.Id")
    else:
        g.add_unresolved(
            tg_arn,
            "targets",
            "ambiguous",
            f"{len(matches)} ENIs in the VPC have IP {ip}",
            candidates=matches,
            discriminator=ip,
        )


def _external_ip(
    g: Graph, region: str, tg_arn: str, vpc_id: str, ip: str, disc: str | None, field: str
) -> None:
    evidence = [
        g.ev.api("elbv2:DescribeTargetHealth", f"TargetHealthDescriptions[].{field}", region)
    ]
    node = g.add_node(
        ids.external_node(vpc_id, f"ip:{ip}"),
        "external_target",
        ip,
        region,
        g.lookup(region, vpc_id),
        evidence,
        {"target_kind": "ip", "external_id": ip},
        ["elbv2:DescribeTargetHealth"],
    )
    g.add_rel(K.TARGETS, tg_arn, node, evidence, discriminator=disc)
