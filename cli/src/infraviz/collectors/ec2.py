"""EC2 / VPC collector (SPEC §5.1)."""

from __future__ import annotations

from typing import Any

from infraviz.collectors.base import CollectContext
from infraviz.schema.enums import CollectionStatus

SERVICE = "ec2"

# Fields read downstream (collectors + normalize). Checked against botocore shapes by
# `make verify-models` (SPEC §5.5).
FIELDS_USED: dict[str, list[str]] = {
    "DescribeRegions": ["Regions[].RegionName", "Regions[].OptInStatus"],
    "DescribeVpcs": [
        "Vpcs[].VpcId",
        "Vpcs[].OwnerId",
        "Vpcs[].IsDefault",
        "Vpcs[].Tags[].Key",
        "Vpcs[].Tags[].Value",
        "Vpcs[].CidrBlockAssociationSet[].CidrBlock",
        "Vpcs[].CidrBlockAssociationSet[].CidrBlockState.State",
        "Vpcs[].Ipv6CidrBlockAssociationSet[].Ipv6CidrBlock",
        "Vpcs[].Ipv6CidrBlockAssociationSet[].Ipv6CidrBlockState.State",
    ],
    "DescribeSubnets": [
        "Subnets[].SubnetId",
        "Subnets[].VpcId",
        "Subnets[].OwnerId",
        "Subnets[].AvailabilityZone",
        "Subnets[].CidrBlock",
        "Subnets[].Ipv6CidrBlockAssociationSet[].Ipv6CidrBlock",
        "Subnets[].Ipv6CidrBlockAssociationSet[].Ipv6CidrBlockState.State",
        "Subnets[].MapPublicIpOnLaunch",
        "Subnets[].AssignIpv6AddressOnCreation",
        "Subnets[].Ipv6Native",
        "Subnets[].Tags[].Key",
    ],
    "DescribeInternetGateways": [
        "InternetGateways[].InternetGatewayId",
        "InternetGateways[].OwnerId",
        "InternetGateways[].Attachments[].VpcId",
        "InternetGateways[].Attachments[].State",
        "InternetGateways[].Tags[].Key",
    ],
    "DescribeEgressOnlyInternetGateways": [
        "EgressOnlyInternetGateways[].EgressOnlyInternetGatewayId",
        "EgressOnlyInternetGateways[].Attachments[].VpcId",
        "EgressOnlyInternetGateways[].Attachments[].State",
        "EgressOnlyInternetGateways[].Tags[].Key",
    ],
    "DescribeNatGateways": [
        "NatGateways[].NatGatewayId",
        "NatGateways[].SubnetId",
        "NatGateways[].VpcId",
        "NatGateways[].State",
        "NatGateways[].ConnectivityType",
        "NatGateways[].NatGatewayAddresses[].PublicIp",
        "NatGateways[].NatGatewayAddresses[].PrivateIp",
        "NatGateways[].Tags[].Key",
    ],
    "DescribeRouteTables": [
        "RouteTables[].RouteTableId",
        "RouteTables[].VpcId",
        "RouteTables[].OwnerId",
        "RouteTables[].Associations[].SubnetId",
        "RouteTables[].Associations[].Main",
        "RouteTables[].Routes[].DestinationCidrBlock",
        "RouteTables[].Routes[].DestinationIpv6CidrBlock",
        "RouteTables[].Routes[].DestinationPrefixListId",
        "RouteTables[].Routes[].GatewayId",
        "RouteTables[].Routes[].EgressOnlyInternetGatewayId",
        "RouteTables[].Routes[].NatGatewayId",
        "RouteTables[].Routes[].NetworkInterfaceId",
        "RouteTables[].Routes[].InstanceId",
        "RouteTables[].Routes[].TransitGatewayId",
        "RouteTables[].Routes[].VpcPeeringConnectionId",
        "RouteTables[].Routes[].CarrierGatewayId",
        "RouteTables[].Routes[].LocalGatewayId",
        "RouteTables[].Routes[].CoreNetworkArn",
        "RouteTables[].Routes[].State",
        "RouteTables[].Tags[].Key",
    ],
    "DescribeNetworkAcls": [
        "NetworkAcls[].NetworkAclId",
        "NetworkAcls[].VpcId",
        "NetworkAcls[].IsDefault",
        "NetworkAcls[].Associations[].SubnetId",
        "NetworkAcls[].Entries[].RuleNumber",
        "NetworkAcls[].Entries[].Egress",
        "NetworkAcls[].Entries[].Protocol",
        "NetworkAcls[].Entries[].PortRange.From",
        "NetworkAcls[].Entries[].PortRange.To",
        "NetworkAcls[].Entries[].CidrBlock",
        "NetworkAcls[].Entries[].Ipv6CidrBlock",
        "NetworkAcls[].Entries[].RuleAction",
        "NetworkAcls[].Tags[].Key",
    ],
    "DescribeSecurityGroups": [
        "SecurityGroups[].GroupId",
        "SecurityGroups[].GroupName",
        "SecurityGroups[].VpcId",
        "SecurityGroups[].OwnerId",
        "SecurityGroups[].IpPermissions[].IpProtocol",
        "SecurityGroups[].IpPermissions[].FromPort",
        "SecurityGroups[].IpPermissions[].ToPort",
        "SecurityGroups[].IpPermissions[].IpRanges[].CidrIp",
        "SecurityGroups[].IpPermissions[].Ipv6Ranges[].CidrIpv6",
        "SecurityGroups[].IpPermissions[].UserIdGroupPairs[].GroupId",
        "SecurityGroups[].IpPermissions[].PrefixListIds[].PrefixListId",
        "SecurityGroups[].IpPermissionsEgress[].IpProtocol",
        "SecurityGroups[].Tags[].Key",
    ],
    "DescribeNetworkInterfaces": [
        "NetworkInterfaces[].NetworkInterfaceId",
        "NetworkInterfaces[].OwnerId",
        "NetworkInterfaces[].SubnetId",
        "NetworkInterfaces[].VpcId",
        "NetworkInterfaces[].InterfaceType",
        "NetworkInterfaces[].RequesterManaged",
        "NetworkInterfaces[].PrivateIpAddresses[].PrivateIpAddress",
        "NetworkInterfaces[].Association.PublicIp",
        "NetworkInterfaces[].Ipv6Addresses[].Ipv6Address",
        "NetworkInterfaces[].Ipv4Prefixes[].Ipv4Prefix",
        "NetworkInterfaces[].Ipv6Prefixes[].Ipv6Prefix",
        "NetworkInterfaces[].Groups[].GroupId",
        "NetworkInterfaces[].Attachment.InstanceId",
        "NetworkInterfaces[].Attachment.DeviceIndex",
        "NetworkInterfaces[].Attachment.NetworkCardIndex",
        "NetworkInterfaces[].SourceDestCheck",
        "NetworkInterfaces[].TagSet[].Key",
    ],
    "DescribeInstances": [
        "Reservations[].Instances[].InstanceId",
        "Reservations[].Instances[].InstanceType",
        "Reservations[].Instances[].State.Name",
        "Reservations[].Instances[].SubnetId",
        "Reservations[].Instances[].IamInstanceProfile.Arn",
        "Reservations[].Instances[].NetworkInterfaces[].NetworkInterfaceId",
        "Reservations[].Instances[].NetworkInterfaces[].SubnetId",
        "Reservations[].Instances[].NetworkInterfaces[].Attachment.DeviceIndex",
        "Reservations[].Instances[].NetworkInterfaces[].Attachment.NetworkCardIndex",
        "Reservations[].Instances[].Tags[].Key",
    ],
    "DescribeVpcEndpoints": [
        "VpcEndpoints[].VpcEndpointId",
        "VpcEndpoints[].VpcEndpointType",
        "VpcEndpoints[].VpcId",
        "VpcEndpoints[].ServiceName",
        "VpcEndpoints[].State",
        "VpcEndpoints[].SubnetIds",
        "VpcEndpoints[].RouteTableIds",
        "VpcEndpoints[].Tags[].Key",
    ],
    "DescribeManagedPrefixLists": [
        "PrefixLists[].PrefixListId",
        "PrefixLists[].PrefixListName",
        "PrefixLists[].AddressFamily",
        "PrefixLists[].OwnerId",
    ],
    "GetManagedPrefixListEntries": ["Entries[].Cidr"],
}

# (Operation, result key) for the plain list operations.
_LIST_OPS: tuple[tuple[str, str], ...] = (
    ("DescribeVpcs", "Vpcs"),
    ("DescribeSubnets", "Subnets"),
    ("DescribeInternetGateways", "InternetGateways"),
    ("DescribeEgressOnlyInternetGateways", "EgressOnlyInternetGateways"),
    ("DescribeNatGateways", "NatGateways"),
    ("DescribeRouteTables", "RouteTables"),
    ("DescribeNetworkAcls", "NetworkAcls"),
    ("DescribeSecurityGroups", "SecurityGroups"),
    ("DescribeNetworkInterfaces", "NetworkInterfaces"),
    ("DescribeVpcEndpoints", "VpcEndpoints"),
)


def describe_regions(ctx: CollectContext, region: str) -> list[dict[str, Any]] | None:
    client = ctx.session.client(SERVICE, region)
    resp = ctx.call(
        SERVICE, region, "DescribeRegions", lambda: client.describe_regions(AllRegions=True)
    )
    if not isinstance(resp, dict):
        return None
    regions: list[dict[str, Any]] = resp.get("Regions", [])
    return regions


def collect(ctx: CollectContext, region: str) -> None:
    client = ctx.session.client(SERVICE, region)
    raw = ctx.raw.region(region)
    paginators = {
        "DescribeVpcs": client.get_paginator("describe_vpcs"),
        "DescribeSubnets": client.get_paginator("describe_subnets"),
        "DescribeInternetGateways": client.get_paginator("describe_internet_gateways"),
        "DescribeEgressOnlyInternetGateways": client.get_paginator(
            "describe_egress_only_internet_gateways"
        ),
        "DescribeNatGateways": client.get_paginator("describe_nat_gateways"),
        "DescribeRouteTables": client.get_paginator("describe_route_tables"),
        "DescribeNetworkAcls": client.get_paginator("describe_network_acls"),
        "DescribeSecurityGroups": client.get_paginator("describe_security_groups"),
        "DescribeNetworkInterfaces": client.get_paginator("describe_network_interfaces"),
        "DescribeVpcEndpoints": client.get_paginator("describe_vpc_endpoints"),
    }
    for op, result_key in _LIST_OPS:
        items, _ = ctx.paginate(SERVICE, region, op, paginators[op], result_key)
        raw[f"ec2:{op}"] = items

    reservations, _ = ctx.paginate(
        SERVICE,
        region,
        "DescribeInstances",
        client.get_paginator("describe_instances"),
        "Reservations",
    )
    raw["ec2:DescribeInstances"] = [i for r in reservations for i in r.get("Instances", [])]

    _collect_prefix_lists(ctx, region, client, raw)


def _referenced_prefix_lists(raw: dict[str, Any]) -> list[str]:
    ids: set[str] = set()
    for sg in raw.get("ec2:DescribeSecurityGroups", []):
        for perm in sg.get("IpPermissions", []) + sg.get("IpPermissionsEgress", []):
            ids.update(p["PrefixListId"] for p in perm.get("PrefixListIds", []))
    for rt in raw.get("ec2:DescribeRouteTables", []):
        for route in rt.get("Routes", []):
            if route.get("DestinationPrefixListId"):
                ids.add(route["DestinationPrefixListId"])
    return sorted(ids)


def _collect_prefix_lists(
    ctx: CollectContext, region: str, client: Any, raw: dict[str, Any]
) -> None:
    ids = _referenced_prefix_lists(raw)
    out: dict[str, dict[str, Any]] = {}
    raw["ec2:prefix_lists"] = out
    if not ids:
        for op in ("DescribeManagedPrefixLists", "GetManagedPrefixListEntries"):
            ctx.mark(SERVICE, region, op, CollectionStatus.NOT_APPLICABLE)
        return
    lists, _ = ctx.paginate(
        SERVICE,
        region,
        "DescribeManagedPrefixLists",
        client.get_paginator("describe_managed_prefix_lists"),
        "PrefixLists",
        PrefixListIds=ids,
    )
    found = {pl["PrefixListId"]: pl for pl in lists}
    entries_paginator = client.get_paginator("get_managed_prefix_list_entries")
    for pl_id in ids:
        entries, status = ctx.paginate(
            SERVICE,
            region,
            "GetManagedPrefixListEntries",
            entries_paginator,
            "Entries",
            PrefixListId=pl_id,
        )
        out[pl_id] = {
            "list": found.get(pl_id),
            "entries": [e["Cidr"] for e in entries] if status == CollectionStatus.SUCCESS else None,
        }
