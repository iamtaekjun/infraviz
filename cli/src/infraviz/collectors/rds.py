"""RDS collector (SPEC §5.1)."""

from __future__ import annotations

from infraviz.collectors.base import CollectContext

SERVICE = "rds"

FIELDS_USED: dict[str, list[str]] = {
    "DescribeDBInstances": [
        "DBInstances[].DBInstanceIdentifier",
        "DBInstances[].DBInstanceArn",
        "DBInstances[].Engine",
        "DBInstances[].DBInstanceClass",
        "DBInstances[].MultiAZ",
        "DBInstances[].PubliclyAccessible",
        "DBInstances[].Endpoint.Port",
        "DBInstances[].AvailabilityZone",
        "DBInstances[].SecondaryAvailabilityZone",
        "DBInstances[].DBSubnetGroup.VpcId",
        "DBInstances[].DBSubnetGroup.Subnets[].SubnetIdentifier",
        "DBInstances[].DBSubnetGroup.Subnets[].SubnetAvailabilityZone.Name",
        "DBInstances[].VpcSecurityGroups[].VpcSecurityGroupId",
        "DBInstances[].NetworkType",
        "DBInstances[].TagList[].Key",
        "DBInstances[].TagList[].Value",
    ],
}


def collect(ctx: CollectContext, region: str) -> None:
    client = ctx.session.client(SERVICE, region)
    items, _ = ctx.paginate(
        SERVICE,
        region,
        "DescribeDBInstances",
        client.get_paginator("describe_db_instances"),
        "DBInstances",
    )
    ctx.raw.region(region)["rds:DescribeDBInstances"] = items
