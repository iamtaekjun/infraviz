"""RDS, ECS, Lambda, S3 and account normalization (SPEC §6.6-6.8, §5.1 S3)."""

from __future__ import annotations

from typing import Any

from infraviz.normalize import ids
from infraviz.normalize.evidence import DERIVE_ECS_SERVICE_VPC, DERIVE_RDS_SINGLE_SUBNET_AZ
from infraviz.normalize.graph import Graph, display_name
from infraviz.raw import NOT_CONFIGURED
from infraviz.schema.enums import RelationshipKind as K

_PUBLIC_GRANTEES = {
    "http://acs.amazonaws.com/groups/global/AllUsers": "AllUsers",
    "http://acs.amazonaws.com/groups/global/AuthenticatedUsers": "AuthenticatedUsers",
}


def _tags(
    items: list[dict[str, Any]] | None, key: str = "Key", value: str = "Value"
) -> dict[str, str]:
    return {t[key]: t.get(value, "") for t in items or []}


# ----------------------------------------------------------------------------- RDS (§6.6)


def rds(g: Graph, raw: dict[str, Any], region: str) -> None:
    ev = g.ev
    op = "rds:DescribeDBInstances"
    for db in raw.get(op, []):
        arn = db["DBInstanceArn"]
        group = db.get("DBSubnetGroup") or {}
        vpc_id = group.get("VpcId")
        az = db.get("AvailabilityZone")
        members = group.get("Subnets", [])
        tags = _tags(db.get("TagList"))
        az_node = ids.az_node(region, az, vpc_id) if az and vpc_id else None
        parent: str | None
        if az_node is not None and az_node in g.nodes:
            parent, certainty = az_node, "confirmed"
            evidence = [ev.api(op, "DBInstances[].AvailabilityZone", region)]
        elif g.lookup(region, vpc_id) is not None:
            parent, certainty = g.lookup(region, vpc_id), "confirmed"
            evidence = [ev.api(op, "DBInstances[].DBSubnetGroup.VpcId", region)]
        else:
            g.note("rds", region, "DescribeDBInstances", f"{arn} not shown: VPC not collected")
            continue
        g.add_node(
            arn,
            "rds_instance",
            display_name(tags, db["DBInstanceIdentifier"]),
            region,
            parent,
            evidence,
            {
                "engine": db.get("Engine", ""),
                "instance_class": db.get("DBInstanceClass", ""),
                "multi_az": bool(db.get("MultiAZ")),
                # VERIFY: V-014 — meaning of PubliclyAccessible (used by Phase 2a only).
                "publicly_accessible": bool(db.get("PubliclyAccessible")),
                "endpoint_port": (db.get("Endpoint") or {}).get("Port"),
                "az": az,
                "secondary_az": db.get("SecondaryAvailabilityZone"),
                "db_subnet_group_subnet_ids": sorted(m["SubnetIdentifier"] for m in members),
                "security_group_ids": sorted(
                    s["VpcSecurityGroupId"] for s in db.get("VpcSecurityGroups", [])
                ),
                "network_type": db.get("NetworkType"),
            },
            [op],
            tags,
            certainty=certainty,
        )

        member_rels: dict[str, str] = {}
        for m in members:
            subnet = g.lookup(region, m["SubnetIdentifier"])
            if subnet is not None:
                member_rels[subnet] = g.add_rel(
                    K.DB_SUBNET_GROUP_MEMBER,
                    arn,
                    subnet,
                    [ev.api(op, "DBInstances[].DBSubnetGroup.Subnets[].SubnetIdentifier", region)],
                )
        for sg in db.get("VpcSecurityGroups", []):
            sg_node = g.lookup(region, sg["VpcSecurityGroupId"])
            if sg_node is not None:
                g.add_rel(
                    K.USES_SECURITY_GROUP,
                    arn,
                    sg_node,
                    [ev.api(op, "DBInstances[].VpcSecurityGroups[].VpcSecurityGroupId", region)],
                )

        if parent != az_node:
            continue
        in_az = [
            m["SubnetIdentifier"]
            for m in members
            if (m.get("SubnetAvailabilityZone") or {}).get("Name") == az
        ]
        in_az_nodes = [n for n in (g.lookup(region, s) for s in in_az) if n is not None]
        if len(in_az) == 1 and len(in_az_nodes) == 1:
            subnet = in_az_nodes[0]
            node = g.nodes[arn]
            node["containment"] = {
                "parent": subnet,
                "certainty": "derived",
                "evidence": [
                    ev.derive(
                        DERIVE_RDS_SINGLE_SUBNET_AZ,
                        region,
                        [
                            ev.node_premise(arn, "properties.az"),
                            ev.rel_premise(member_rels[subnet]),
                        ],
                    )
                ],
            }
        elif len(in_az) >= 2:
            g.add_unresolved(
                arn,
                "placed_in_subnet",
                "ambiguous",
                f"subnet group has {len(in_az)} subnets in {az}",
                candidates=in_az_nodes,
            )
        elif len(in_az) == 1:
            g.add_unresolved(
                arn, "placed_in_subnet", "not_collected", f"subnet {in_az[0]} not collected"
            )


# ----------------------------------------------------------------------------- ECS (§6.7)


def ecs(g: Graph, raw: dict[str, Any], region: str) -> None:
    ev = g.ev
    region_node = ids.region_node(region)
    for c in raw.get("ecs:DescribeClusters", []):
        tags = _tags(c.get("tags"), "key", "value")
        g.add_node(
            c["clusterArn"],
            "ecs_cluster",
            c.get("clusterName") or c["clusterArn"],
            region,
            region_node,
            [ev.api("ecs:DescribeClusters", "clusters[].clusterArn", region)],
            {"status": c.get("status")},
            ["ecs:ListClusters", "ecs:DescribeClusters"],
            tags,
        )
    task_enis: dict[str, list[str] | None] = raw.get("ecs:task_enis", {})
    for svc in raw.get("ecs:DescribeServices", []):
        _ecs_service(g, region, svc, task_enis.get(svc["serviceArn"]))


def _ecs_service(g: Graph, region: str, svc: dict[str, Any], enis: list[str] | None) -> None:
    ev = g.ev
    op = "ecs:DescribeServices"
    arn = svc["serviceArn"]
    awsvpc = (svc.get("networkConfiguration") or {}).get("awsvpcConfiguration") or {}
    subnet_ids = list(awsvpc.get("subnets", []))
    subnet_nodes = [n for n in (g.lookup(region, s) for s in subnet_ids) if n is not None]
    vpcs = {
        g.nodes[g.nodes[s]["containment"]["parent"]]["containment"]["parent"] for s in subnet_nodes
    }
    unresolved: tuple[str, str] | None = None
    if awsvpc and len(vpcs) == 1:
        parent, certainty = vpcs.pop(), "derived"
        evidence = [
            ev.derive(
                DERIVE_ECS_SERVICE_VPC,
                region,
                [ev.node_premise(s, "containment.parent") for s in subnet_nodes],
            )
        ]
    else:
        parent, certainty = ids.region_node(region), "confirmed"
        evidence = [ev.api(op, "services[].serviceArn", region)]
        unresolved = (
            ("placed_in_vpc", "configured subnets not collected")
            if awsvpc
            else (
                "network_placement",
                "bridge/host network mode: container instance mapping is not collected",
            )
        )
    tags = _tags(svc.get("tags"), "key", "value")
    g.add_node(
        arn,
        "ecs_service",
        svc.get("serviceName") or arn,
        region,
        parent,
        evidence,
        {
            "cluster_arn": svc.get("clusterArn", ""),
            "launch_type": svc.get("launchType"),
            "capacity_provider_strategy": [
                {
                    "capacity_provider": c["capacityProvider"],
                    "weight": c.get("weight"),
                    "base": c.get("base"),
                }
                for c in svc.get("capacityProviderStrategy", [])
            ],
            "network_mode": "awsvpc" if awsvpc else None,
            "desired_count": svc.get("desiredCount", 0),
            "running_count": svc.get("runningCount", 0),
            "configured_subnet_ids": sorted(subnet_ids),
            "configured_security_group_ids": sorted(awsvpc.get("securityGroups", [])),
            "assign_public_ip": (awsvpc.get("assignPublicIp") == "ENABLED") if awsvpc else None,
            "load_balancers": [
                {
                    "target_group_arn": lb.get("targetGroupArn"),
                    "container_name": lb.get("containerName"),
                    "container_port": lb.get("containerPort"),
                }
                for lb in svc.get("loadBalancers", [])
            ],
            "running_task_eni_ids": sorted(
                e for e in enis or [] if g.lookup(region, e) is not None
            ),
        },
        ["ecs:DescribeServices"],
        tags,
        certainty=certainty,
    )
    if unresolved is not None:
        g.add_unresolved(arn, unresolved[0], "not_collected", unresolved[1])
    for s in subnet_nodes:
        g.add_rel(
            K.CONFIGURED_IN_SUBNET,
            arn,
            s,
            [ev.api(op, "services[].networkConfiguration.awsvpcConfiguration.subnets", region)],
        )
    for sg_id in awsvpc.get("securityGroups", []):
        sg = g.lookup(region, sg_id)
        if sg is not None:
            g.add_rel(
                K.USES_SECURITY_GROUP,
                arn,
                sg,
                [
                    ev.api(
                        op,
                        "services[].networkConfiguration.awsvpcConfiguration.securityGroups",
                        region,
                    )
                ],
            )
    for lb in svc.get("loadBalancers", []):
        tg = lb.get("targetGroupArn")
        if tg and tg in g.nodes:
            g.add_rel(
                K.SERVICE_REGISTERS,
                arn,
                tg,
                [ev.api(op, "services[].loadBalancers[].targetGroupArn", region)],
            )


# ----------------------------------------------------------------------------- Lambda (§6.8)


def lambdas(g: Graph, raw: dict[str, Any], region: str) -> None:
    ev = g.ev
    op = "lambda:ListFunctions"
    tags_by_fn: dict[str, Any] = raw.get("lambda:ListTags", {})
    for fn in raw.get(op, []):
        arn = fn["FunctionArn"]
        vpc_cfg = fn.get("VpcConfig") or {}
        vpc = g.lookup(region, vpc_cfg.get("VpcId")) if vpc_cfg.get("VpcId") else None
        if vpc_cfg.get("VpcId") and vpc is None:
            g.note("lambda", region, "ListFunctions", f"{arn} not shown: VPC not collected")
            continue
        parent = vpc or g.ensure_managed_network(region)
        tags = dict(tags_by_fn.get(arn) or {})
        g.add_node(
            arn,
            "lambda_function",
            display_name(tags, fn["FunctionName"]),
            region,
            parent,
            [ev.api(op, "Functions[].VpcConfig.VpcId", region)],
            {
                "runtime": fn.get("Runtime"),
                "vpc_subnet_ids": sorted(vpc_cfg.get("SubnetIds", [])),
                "vpc_security_group_ids": sorted(vpc_cfg.get("SecurityGroupIds", [])),
                "role_arn": fn.get("Role", ""),
                "env_var_count": fn.get("_infraviz_env_var_count"),
                "ipv6_allowed_for_dual_stack": bool(vpc_cfg.get("Ipv6AllowedForDualStack")),
            },
            ["lambda:ListFunctions", "lambda:ListTags"],
            tags,
        )
        for sid in vpc_cfg.get("SubnetIds", []):
            subnet = g.lookup(region, sid)
            if subnet is not None:
                g.add_rel(
                    K.CONFIGURED_IN_SUBNET,
                    arn,
                    subnet,
                    [ev.api(op, "Functions[].VpcConfig.SubnetIds", region)],
                )
        for sg_id in vpc_cfg.get("SecurityGroupIds", []):
            sg = g.lookup(region, sg_id)
            if sg is not None:
                g.add_rel(
                    K.USES_SECURITY_GROUP,
                    arn,
                    sg,
                    [ev.api(op, "Functions[].VpcConfig.SecurityGroupIds", region)],
                )


# ----------------------------------------------------------------------------- S3, account


def _bpa(value: Any) -> Any:
    """dict -> flags, NOT_CONFIGURED -> None (no BPA set), None (call failed) -> not_collected."""
    if value is NOT_CONFIGURED:
        return None
    if isinstance(value, dict):
        return {
            "block_public_acls": bool(value.get("BlockPublicAcls")),
            "ignore_public_acls": bool(value.get("IgnorePublicAcls")),
            "block_public_policy": bool(value.get("BlockPublicPolicy")),
            "restrict_public_buckets": bool(value.get("RestrictPublicBuckets")),
        }
    return "not_collected"


def s3_buckets(g: Graph, global_: dict[str, Any]) -> None:
    ev = g.ev
    for rec in global_.get("s3:buckets", []):
        node_id = ids.s3_bucket(g.partition, rec["Name"])
        region = rec["region"]
        policy = rec["policy_status"]
        acl = rec["acl"] or {}
        tags = rec["tags"] if isinstance(rec["tags"], dict) else {}
        if region is not None:
            parent = g.ensure_managed_network(region)
            evidence = [ev.api("s3:ListBuckets", "Buckets[].BucketRegion", None)]
        else:
            parent = ids.account_node(g.account)
            evidence = [ev.api("s3:ListBuckets", "Buckets[].Name", None)]
        g.add_node(
            node_id,
            "s3_bucket",
            rec["Name"],
            region,
            parent,
            evidence,
            {
                "region": region,
                "bpa_bucket": _bpa(rec["pab"]),
                "policy_is_public": (
                    False
                    if policy is NOT_CONFIGURED
                    else bool(policy.get("IsPublic"))
                    if isinstance(policy, dict)
                    else None
                ),
                "acl_public_grants": sorted(
                    (
                        {
                            "grantee": _PUBLIC_GRANTEES[gr["Grantee"]["URI"]],
                            "permission": gr.get("Permission", ""),
                        }
                        for gr in acl.get("Grants", [])
                        if (gr.get("Grantee") or {}).get("URI") in _PUBLIC_GRANTEES
                    ),
                    key=lambda x: (x["grantee"], x["permission"]),
                ),
            },
            ["s3:ListBuckets"],
            tags,
        )
        if region is None:
            g.add_unresolved(
                node_id,
                "bucket_region",
                rec["region_unresolved"] or "not_collected",
                "bucket region could not be determined; bucket settings not collected",
            )


def account(g: Graph, global_: dict[str, Any], regions: list[str]) -> None:
    g.add_node(
        ids.account_node(g.account),
        "account",
        g.account,
        None,
        None,
        [],
        {"bpa_account": _bpa(global_.get("s3control:GetPublicAccessBlock"))},
        ["sts:GetCallerIdentity"],
    )
    for region in regions:
        g.add_node(
            ids.region_node(region),
            "region",
            region,
            region,
            ids.account_node(g.account),
            [],
            {},
            [],
        )
