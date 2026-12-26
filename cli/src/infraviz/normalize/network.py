"""VPC-level normalization (SPEC §6.1-6.3): VPC, AZ, subnet, gateways, endpoints, RT, NACL,
SG, ENI, EC2.

Two passes per region: `build_nodes` creates every node, `build_links` creates relationships
(so a relationship never depends on creation order).
"""

from __future__ import annotations

from typing import Any

from infraviz.normalize import ids
from infraviz.normalize.evidence import DERIVE_MAIN_RT
from infraviz.normalize.graph import Graph, display_name, tag_dict
from infraviz.normalize.routing import (
    EXTERNAL_KIND,
    ResolvedRoute,
    resolve_route,
    routing_summary,
)
from infraviz.schema.enums import RelationshipKind as K

E = "ec2"


def _associated(states: list[dict[str, Any]], key: str, state_key: str) -> list[str]:
    return [
        a[key]
        for a in states
        if a.get(key) and (a.get(state_key) or {}).get("State", "associated") == "associated"
    ]


def _arn(g: Graph, region: str, node_type: str, short_id: str, owner: str | None) -> str:
    return ids.ec2_arn(g.partition, region, owner or g.account, node_type, short_id)


# ----------------------------------------------------------------------------- nodes


def build_nodes(g: Graph, raw: dict[str, Any], region: str) -> None:
    ev = g.ev
    _vpcs(g, raw, region)
    _subnets(g, raw, region)
    _gateways(g, raw, region)

    for nat in raw.get("ec2:DescribeNatGateways", []):
        if nat.get("State") == "deleted":
            continue
        parent = g.lookup(region, nat.get("SubnetId"))
        if parent is None:
            g.note(
                E,
                region,
                "DescribeNatGateways",
                f"{nat['NatGatewayId']} not shown: subnet not collected",
            )
            continue
        addrs = nat.get("NatGatewayAddresses", [])
        tags = tag_dict(nat.get("Tags"))
        g.add_node(
            _arn(g, region, "nat_gateway", nat["NatGatewayId"], None),
            "nat_gateway",
            display_name(tags, nat["NatGatewayId"]),
            region,
            parent,
            [ev.api("ec2:DescribeNatGateways", "NatGateways[].SubnetId", region)],
            {
                "subnet_id": nat["SubnetId"],
                "connectivity_type": nat.get("ConnectivityType", "public"),
                "state": nat.get("State", ""),
                "public_ipv4s": sorted(a["PublicIp"] for a in addrs if a.get("PublicIp")),
                "private_ipv4s": sorted(a["PrivateIp"] for a in addrs if a.get("PrivateIp")),
            },
            ["ec2:DescribeNatGateways"],
            tags,
            short_id=nat["NatGatewayId"],
        )

    for ep in raw.get("ec2:DescribeVpcEndpoints", []):
        parent = g.lookup(region, ep.get("VpcId"))
        if parent is None:
            continue
        tags = tag_dict(ep.get("Tags"))
        g.add_node(
            _arn(g, region, "vpc_endpoint", ep["VpcEndpointId"], None),
            "vpc_endpoint",
            display_name(tags, ep["VpcEndpointId"]),
            region,
            parent,
            [ev.api("ec2:DescribeVpcEndpoints", "VpcEndpoints[].VpcId", region)],
            {
                "vpc_endpoint_type": ep.get("VpcEndpointType", ""),
                "service_name": ep.get("ServiceName", ""),
                "state": ep.get("State", ""),
                "subnet_ids": sorted(ep.get("SubnetIds", [])),
                "route_table_ids": sorted(ep.get("RouteTableIds", [])),
            },
            ["ec2:DescribeVpcEndpoints"],
            tags,
            short_id=ep["VpcEndpointId"],
        )

    for rt in raw.get("ec2:DescribeRouteTables", []):
        parent = g.lookup(region, rt.get("VpcId"))
        if parent is None:
            continue
        tags = tag_dict(rt.get("Tags"))
        routes = [resolve_route(r) for r in rt.get("Routes", [])]
        g.add_node(
            _arn(g, region, "route_table", rt["RouteTableId"], rt.get("OwnerId")),
            "route_table",
            display_name(tags, rt["RouteTableId"]),
            region,
            parent,
            [ev.api("ec2:DescribeRouteTables", "RouteTables[].VpcId", region)],
            {
                "vpc_id": rt["VpcId"],
                "is_main": any(a.get("Main") for a in rt.get("Associations", [])),
                "routes": [_route_prop(r) for r in routes if r.family is not None],
            },
            ["ec2:DescribeRouteTables"],
            tags,
            short_id=rt["RouteTableId"],
        )

    for acl in raw.get("ec2:DescribeNetworkAcls", []):
        parent = g.lookup(region, acl.get("VpcId"))
        if parent is None:
            continue
        tags = tag_dict(acl.get("Tags"))
        g.add_node(
            _arn(g, region, "network_acl", acl["NetworkAclId"], acl.get("OwnerId")),
            "network_acl",
            display_name(tags, acl["NetworkAclId"]),
            region,
            parent,
            [ev.api("ec2:DescribeNetworkAcls", "NetworkAcls[].VpcId", region)],
            {
                "vpc_id": acl["VpcId"],
                "is_default": bool(acl.get("IsDefault")),
                "entries": [_nacl_entry(e) for e in acl.get("Entries", [])],
            },
            ["ec2:DescribeNetworkAcls"],
            tags,
            short_id=acl["NetworkAclId"],
        )

    for sg in raw.get("ec2:DescribeSecurityGroups", []):
        parent = g.lookup(region, sg.get("VpcId"))
        if parent is None:
            continue
        tags = tag_dict(sg.get("Tags"))
        g.add_node(
            _arn(g, region, "security_group", sg["GroupId"], sg.get("OwnerId")),
            "security_group",
            display_name(tags, sg.get("GroupName"), sg["GroupId"]),
            region,
            parent,
            [ev.api("ec2:DescribeSecurityGroups", "SecurityGroups[].VpcId", region)],
            {
                "vpc_id": sg["VpcId"],
                "ingress": [_sg_rule(p) for p in sg.get("IpPermissions", [])],
                "egress": [_sg_rule(p) for p in sg.get("IpPermissionsEgress", [])],
            },
            ["ec2:DescribeSecurityGroups"],
            tags,
            short_id=sg["GroupId"],
        )

    _instances(g, raw, region)
    _enis(g, raw, region)


def _vpcs(g: Graph, raw: dict[str, Any], region: str) -> None:
    for vpc in raw.get("ec2:DescribeVpcs", []):
        tags = tag_dict(vpc.get("Tags"))
        g.add_node(
            _arn(g, region, "vpc", vpc["VpcId"], vpc.get("OwnerId")),
            "vpc",
            display_name(tags, vpc["VpcId"]),
            region,
            ids.region_node(region),
            [g.ev.api("ec2:DescribeVpcs", "Vpcs[].VpcId", region)],
            {
                "cidr_ipv4_blocks": sorted(
                    _associated(
                        vpc.get("CidrBlockAssociationSet", []), "CidrBlock", "CidrBlockState"
                    )
                ),
                "cidr_ipv6_blocks": sorted(
                    _associated(
                        vpc.get("Ipv6CidrBlockAssociationSet", []),
                        "Ipv6CidrBlock",
                        "Ipv6CidrBlockState",
                    )
                ),
                "is_default": bool(vpc.get("IsDefault")),
            },
            ["ec2:DescribeVpcs"],
            tags,
            short_id=vpc["VpcId"],
        )


def _subnets(g: Graph, raw: dict[str, Any], region: str) -> None:
    for sn in raw.get("ec2:DescribeSubnets", []):
        vpc_node = g.lookup(region, sn.get("VpcId"))
        if vpc_node is None:
            g.note(E, region, "DescribeSubnets", f"{sn['SubnetId']} not shown: VPC not collected")
            continue
        az = sn["AvailabilityZone"]
        az_evidence = [g.ev.api("ec2:DescribeSubnets", "Subnets[].AvailabilityZone", region)]
        az_id = g.add_node(
            ids.az_node(region, az, sn["VpcId"]),
            "az",
            az,
            region,
            vpc_node,
            az_evidence,
            {"az": az, "vpc_id": sn["VpcId"]},
            ["ec2:DescribeSubnets"],
        )
        tags = tag_dict(sn.get("Tags"))
        g.add_node(
            _arn(g, region, "subnet", sn["SubnetId"], sn.get("OwnerId")),
            "subnet",
            display_name(tags, sn["SubnetId"]),
            region,
            az_id,
            az_evidence,
            {
                "cidr_ipv4": sn.get("CidrBlock"),
                "cidr_ipv6": sorted(
                    _associated(
                        sn.get("Ipv6CidrBlockAssociationSet", []),
                        "Ipv6CidrBlock",
                        "Ipv6CidrBlockState",
                    )
                ),
                "az": az,
                "map_public_ip_on_launch": bool(sn.get("MapPublicIpOnLaunch")),
                "assign_ipv6_on_creation": bool(sn.get("AssignIpv6AddressOnCreation")),
                "ipv6_native": bool(sn.get("Ipv6Native")),
                "routing_summary": None,
            },
            ["ec2:DescribeSubnets"],
            tags,
            short_id=sn["SubnetId"],
        )


def _gateways(g: Graph, raw: dict[str, Any], region: str) -> None:
    specs = (
        (
            "ec2:DescribeInternetGateways",
            "InternetGatewayId",
            "internet_gateway",
            ("available", "attached"),
            "InternetGateways",
        ),
        (
            "ec2:DescribeEgressOnlyInternetGateways",
            "EgressOnlyInternetGatewayId",
            "egress_only_internet_gateway",
            ("attached",),
            "EgressOnlyInternetGateways",
        ),
    )
    for key, id_field, node_type, attached_states, result in specs:
        detached = 0
        for gw in raw.get(key, []):
            vpc_ids = [
                a["VpcId"]
                for a in gw.get("Attachments", [])
                if a.get("State") in attached_states and g.lookup(region, a.get("VpcId"))
            ]
            if not vpc_ids:
                detached += 1
                continue
            tags = tag_dict(gw.get("Tags"))
            g.add_node(
                _arn(g, region, node_type, gw[id_field], gw.get("OwnerId")),
                node_type,
                display_name(tags, gw[id_field]),
                region,
                g.lookup(region, vpc_ids[0]),
                [g.ev.api(key, f"{result}[].Attachments[].VpcId", region)],
                {"vpc_id": vpc_ids[0]},
                [key],
                tags,
                short_id=gw[id_field],
            )
        if detached:
            # Detached gateways have no VPC parent and no effect on paths (docs/QUESTIONS.md Q-003).
            g.note(
                E,
                region,
                key.split(":", 1)[1],
                f"{detached} gateway(s) not attached to a collected VPC are not shown",
            )


def _route_prop(r: ResolvedRoute) -> dict[str, Any]:
    prop: dict[str, Any] = {
        "family": r.family.value if r.family else None,
        "destination": r.destination,
        "target_type": r.row.target_type.value,
        "target_id": r.target_id,
        "state": r.state,
    }
    if r.via_instance_id:
        prop["via_instance_id"] = r.via_instance_id
    return prop


def _nacl_entry(e: dict[str, Any]) -> dict[str, Any]:
    pr = e.get("PortRange")
    return {
        "rule_number": e["RuleNumber"],
        "egress": bool(e.get("Egress")),
        "protocol": str(e.get("Protocol", "-1")),
        "port_range": [pr["From"], pr["To"]] if pr else None,
        "cidr_v4": e.get("CidrBlock"),
        "cidr_v6": e.get("Ipv6CidrBlock"),
        "action": e.get("RuleAction", "deny"),
    }


def _sg_rule(p: dict[str, Any]) -> dict[str, Any]:
    sources = (
        [{"kind": "cidr_v4", "value": r["CidrIp"]} for r in p.get("IpRanges", [])]
        + [{"kind": "cidr_v6", "value": r["CidrIpv6"]} for r in p.get("Ipv6Ranges", [])]
        + [
            {"kind": "sg", "value": r["GroupId"]}
            for r in p.get("UserIdGroupPairs", [])
            if r.get("GroupId")
        ]
        + [{"kind": "prefix_list", "value": r["PrefixListId"]} for r in p.get("PrefixListIds", [])]
    )
    return {
        "protocol": str(p.get("IpProtocol", "-1")),
        "from_port": p.get("FromPort"),
        "to_port": p.get("ToPort"),
        "sources": sources,
    }


def _is_primary(attachment: dict[str, Any] | None) -> bool:
    if not attachment:
        return False
    return bool(
        attachment.get("DeviceIndex") == 0 and attachment.get("NetworkCardIndex", 0) in (0, None)
    )


def _instances(g: Graph, raw: dict[str, Any], region: str) -> None:
    terminated = 0
    for inst in raw.get("ec2:DescribeInstances", []):
        iid = inst["InstanceId"]
        enis = inst.get("NetworkInterfaces", [])
        primary = next((n for n in enis if _is_primary(n.get("Attachment"))), None)
        if primary is not None:
            subnet_id = primary.get("SubnetId")
            field = "Reservations[].Instances[].NetworkInterfaces[].SubnetId"
        else:
            subnet_id = inst.get("SubnetId")
            field = "Reservations[].Instances[].SubnetId"
        parent = g.lookup(region, subnet_id)
        if parent is None:
            if (inst.get("State") or {}).get("Name") == "terminated":
                terminated += 1
            else:
                g.note(E, region, "DescribeInstances", f"{iid} not shown: subnet not collected")
            continue
        tags = tag_dict(inst.get("Tags"))
        g.add_node(
            _arn(g, region, "ec2_instance", iid, None),
            "ec2_instance",
            display_name(tags, iid),
            region,
            parent,
            [g.ev.api("ec2:DescribeInstances", field, region)],
            {
                "instance_type": inst.get("InstanceType", ""),
                "state": (inst.get("State") or {}).get("Name", ""),
                "primary_eni_id": primary.get("NetworkInterfaceId") if primary else None,
                "eni_ids": sorted(n["NetworkInterfaceId"] for n in enis),
                "iam_instance_profile_arn": (inst.get("IamInstanceProfile") or {}).get("Arn"),
            },
            ["ec2:DescribeInstances"],
            tags,
            short_id=iid,
        )
    if terminated:
        g.note(E, region, "DescribeInstances", f"{terminated} terminated instance(s) not shown")


def _enis(g: Graph, raw: dict[str, Any], region: str) -> None:
    for eni in raw.get("ec2:DescribeNetworkInterfaces", []):
        eid = eni["NetworkInterfaceId"]
        parent = g.lookup(region, eni.get("SubnetId"))
        if parent is None:
            g.note(E, region, "DescribeNetworkInterfaces", f"{eid} not shown: subnet not collected")
            continue
        att = eni.get("Attachment")
        tags = tag_dict(eni.get("TagSet"))
        g.add_node(
            _arn(g, region, "eni", eid, eni.get("OwnerId")),
            "eni",
            display_name(tags, eid),
            region,
            parent,
            [g.ev.api("ec2:DescribeNetworkInterfaces", "NetworkInterfaces[].SubnetId", region)],
            {
                "interface_type": eni.get("InterfaceType", "interface"),
                "requester_managed": bool(eni.get("RequesterManaged")),
                "private_ipv4s": sorted(
                    a["PrivateIpAddress"] for a in eni.get("PrivateIpAddresses", [])
                ),
                "public_ipv4": (eni.get("Association") or {}).get("PublicIp"),
                "ipv6_addresses": sorted(a["Ipv6Address"] for a in eni.get("Ipv6Addresses", [])),
                "ipv4_prefixes": sorted(p["Ipv4Prefix"] for p in eni.get("Ipv4Prefixes", [])),
                "ipv6_prefixes": sorted(p["Ipv6Prefix"] for p in eni.get("Ipv6Prefixes", [])),
                "subnet_id": eni["SubnetId"],
                "security_group_ids": sorted(gr["GroupId"] for gr in eni.get("Groups", [])),
                "attachment": {
                    "instance_id": att.get("InstanceId"),
                    "device_index": att.get("DeviceIndex"),
                    "network_card_index": att.get("NetworkCardIndex"),
                }
                if att
                else None,
                "source_dest_check": eni.get("SourceDestCheck"),
            },
            ["ec2:DescribeNetworkInterfaces"],
            tags,
            short_id=eid,
        )


# ----------------------------------------------------------------------------- links


def build_links(g: Graph, raw: dict[str, Any], region: str) -> None:
    ev = g.ev
    for key, id_field, result in (
        ("ec2:DescribeInternetGateways", "InternetGatewayId", "InternetGateways"),
        (
            "ec2:DescribeEgressOnlyInternetGateways",
            "EgressOnlyInternetGatewayId",
            "EgressOnlyInternetGateways",
        ),
    ):
        for gw in raw.get(key, []):
            node = g.lookup(region, gw[id_field])
            if node is None:
                continue
            for a in gw.get("Attachments", []):
                vpc = g.lookup(region, a.get("VpcId"))
                if vpc is not None:
                    g.add_rel(
                        K.GATEWAY_ATTACHED_TO_VPC,
                        node,
                        vpc,
                        [ev.api(key, f"{result}[].Attachments[].VpcId", region)],
                    )

    for ep in raw.get("ec2:DescribeVpcEndpoints", []):
        node = g.lookup(region, ep["VpcEndpointId"])
        if node is None:
            continue
        for sid in ep.get("SubnetIds", []):
            subnet = g.lookup(region, sid)
            if subnet is not None:
                g.add_rel(
                    K.ENDPOINT_IN_SUBNET,
                    node,
                    subnet,
                    [ev.api("ec2:DescribeVpcEndpoints", "VpcEndpoints[].SubnetIds", region)],
                )

    _route_tables(g, raw, region)

    for acl in raw.get("ec2:DescribeNetworkAcls", []):
        node = g.lookup(region, acl["NetworkAclId"])
        if node is None:
            continue
        for a in acl.get("Associations", []):
            subnet = g.lookup(region, a.get("SubnetId"))
            if subnet is not None:
                g.add_rel(
                    K.SUBNET_NETWORK_ACL,
                    subnet,
                    node,
                    [
                        ev.api(
                            "ec2:DescribeNetworkAcls",
                            "NetworkAcls[].Associations[].SubnetId",
                            region,
                        )
                    ],
                )

    for eni in raw.get("ec2:DescribeNetworkInterfaces", []):
        node = g.lookup(region, eni["NetworkInterfaceId"])
        if node is None:
            continue
        subnet = g.lookup(region, eni["SubnetId"])
        if subnet is not None:
            g.add_rel(
                K.ENI_IN_SUBNET,
                node,
                subnet,
                [ev.api("ec2:DescribeNetworkInterfaces", "NetworkInterfaces[].SubnetId", region)],
            )
        att = eni.get("Attachment") or {}
        instance = g.lookup(region, att.get("InstanceId"))
        if instance is not None:
            g.add_rel(
                K.ENI_ATTACHED_TO,
                node,
                instance,
                [
                    ev.api(
                        "ec2:DescribeNetworkInterfaces",
                        "NetworkInterfaces[].Attachment.InstanceId",
                        region,
                    )
                ],
                properties={
                    "device_index": att.get("DeviceIndex"),
                    "network_card_index": att.get("NetworkCardIndex"),
                },
            )
        for grp in eni.get("Groups", []):
            sg = g.lookup(region, grp.get("GroupId"))
            if sg is not None:
                g.add_rel(
                    K.USES_SECURITY_GROUP,
                    node,
                    sg,
                    [
                        ev.api(
                            "ec2:DescribeNetworkInterfaces",
                            "NetworkInterfaces[].Groups[].GroupId",
                            region,
                        )
                    ],
                )


def _route_tables(g: Graph, raw: dict[str, Any], region: str) -> None:
    ev = g.ev
    explicit: dict[str, str] = {}  # subnet node -> rt node
    main_rt: dict[str, str] = {}  # vpc id -> rt node
    resolved: dict[str, list[ResolvedRoute]] = {}  # rt node -> routes
    gwlb_endpoints = {
        ep["VpcEndpointId"]
        for ep in raw.get("ec2:DescribeVpcEndpoints", [])
        if ep.get("VpcEndpointType") == "GatewayLoadBalancer"
    }
    for rt in raw.get("ec2:DescribeRouteTables", []):
        node = g.lookup(region, rt["RouteTableId"])
        if node is None:
            continue
        for a in rt.get("Associations", []):
            if a.get("Main"):
                main_rt[rt["VpcId"]] = node
            subnet = g.lookup(region, a.get("SubnetId"))
            if subnet is not None:
                explicit[subnet] = node
                g.add_rel(
                    K.SUBNET_ROUTE_TABLE,
                    subnet,
                    node,
                    [
                        ev.api(
                            "ec2:DescribeRouteTables",
                            "RouteTables[].Associations[].SubnetId",
                            region,
                        )
                    ],
                )
        routes = [resolve_route(r) for r in rt.get("Routes", [])]
        resolved[node] = routes
        for r in routes:
            _route_link(g, region, node, rt["VpcId"], r)

    rt_ok = g.ok(E, region, "DescribeRouteTables")
    for node_id, sn in list(g.nodes.items()):
        if sn["type"] != "subnet" or sn["region"] != region:
            continue
        vpc_id = node_vpc_id(g, node_id)
        rt_node = explicit.get(node_id)
        if rt_node is None and rt_ok and vpc_id in main_rt:
            rt_node = main_rt[vpc_id]
            g.add_rel(
                K.SUBNET_ROUTE_TABLE,
                node_id,
                rt_node,
                [
                    ev.derive(
                        DERIVE_MAIN_RT, region, [ev.node_premise(rt_node, "properties.is_main")]
                    )
                ],
                certainty="derived",
            )
        if rt_node is None:
            g.add_unresolved(
                node_id,
                "subnet_route_table",
                "not_collected",
                "route table association not collected",
            )
            continue
        has_ipv6 = bool(sn["properties"]["cidr_ipv6"])
        sn["properties"]["routing_summary"] = routing_summary(
            resolved.get(rt_node, []), has_ipv6, gwlb_endpoints
        )


def node_vpc_id(g: Graph, subnet_node: str) -> str:
    az = g.nodes[g.nodes[subnet_node]["containment"]["parent"]]
    return str(az["properties"]["vpc_id"])


def _route_link(g: Graph, region: str, rt_node: str, vpc_id: str, r: ResolvedRoute) -> None:
    disc = f"{r.family.value if r.family else 'unknown'}:{r.destination}"
    field = f"RouteTables[].Routes[].{r.row.field}" if r.row.field else "RouteTables[].Routes[]"
    evidence = [g.ev.api("ec2:DescribeRouteTables", field, region)]
    props: dict[str, Any] = {"state": r.state}
    if r.via_instance_id:
        props["via_instance_id"] = r.via_instance_id
    if r.family is None:
        g.add_unresolved(
            rt_node,
            "route",
            "unsupported",
            "route destination field not recognized",
            discriminator=disc,
        )
        return
    rep = r.row.representation
    if rep == "none":
        return
    if rep == "unknown":
        g.add_unresolved(
            rt_node,
            "route",
            "unsupported",
            f"route target not in mapping table ({r.destination})",
            discriminator=disc,
        )
        return
    if rep == "external":
        assert r.target_id is not None
        target = g.add_node(
            ids.external_node(vpc_id, r.target_id),
            "external_target",
            r.target_id,
            region,
            g.lookup(region, vpc_id),
            evidence,
            {"target_kind": EXTERNAL_KIND[r.row.target_type], "external_id": r.target_id},
            ["ec2:DescribeRouteTables"],
        )
    else:
        found = g.lookup(region, r.target_id)
        if found is None or g.nodes[found]["type"] != r.row.node_type:
            g.add_unresolved(
                rt_node,
                "route",
                "not_collected",
                f"route target {r.target_id} not collected",
                discriminator=disc,
            )
            return
        target = found
    g.add_rel(K.ROUTE, rt_node, target, evidence, discriminator=disc, properties=props)
