"""Route interpretation (SPEC §4.8 Route target mapping table, §6.1, §6.2).

`ROUTE_TARGET_TABLE` is the single source for mapping a Routes[] entry to a target.
Order matters: NetworkInterfaceId first (InstanceId alongside is kept as `via_instance_id`),
then the remaining fields in table order. Unknown combinations map to `unknown`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from infraviz.schema.enums import RouteFamily, RouteTargetType

# How the target is represented in the graph.
#   none     -> no relationship (local)
#   node     -> relationship to a collected node of `node_type`
#   external -> relationship to an external_target node
#   unknown  -> no relationship, unresolved(unsupported)
Representation = Literal["none", "node", "external", "unknown"]


@dataclass(frozen=True)
class TableRow:
    field: str
    id_prefix: str | None  # value prefix that selects this row (None = any value)
    target_type: RouteTargetType
    representation: Representation
    node_type: str | None


ROUTE_TARGET_TABLE: tuple[TableRow, ...] = (
    TableRow("NetworkInterfaceId", None, RouteTargetType.ENI, "node", "eni"),
    TableRow("GatewayId", "local", RouteTargetType.LOCAL, "none", None),
    TableRow("GatewayId", "igw-", RouteTargetType.INTERNET_GATEWAY, "node", "internet_gateway"),
    TableRow("GatewayId", "vgw-", RouteTargetType.VPN_GATEWAY, "external", None),
    TableRow("GatewayId", "vpce-", RouteTargetType.VPC_ENDPOINT, "node", "vpc_endpoint"),
    TableRow(
        "EgressOnlyInternetGatewayId",
        None,
        RouteTargetType.EGRESS_ONLY_INTERNET_GATEWAY,
        "node",
        "egress_only_internet_gateway",
    ),
    TableRow("NatGatewayId", None, RouteTargetType.NAT_GATEWAY, "node", "nat_gateway"),
    # VERIFY: V-009 — whether InstanceId routes always carry NetworkInterfaceId as well.
    TableRow("InstanceId", None, RouteTargetType.INSTANCE, "node", "ec2_instance"),
    TableRow("TransitGatewayId", None, RouteTargetType.TRANSIT_GATEWAY, "external", None),
    TableRow("VpcPeeringConnectionId", None, RouteTargetType.VPC_PEERING, "external", None),
    TableRow("CarrierGatewayId", None, RouteTargetType.CARRIER_GATEWAY, "external", None),
    TableRow("LocalGatewayId", None, RouteTargetType.LOCAL_GATEWAY, "external", None),
    TableRow("CoreNetworkArn", None, RouteTargetType.CORE_NETWORK, "external", None),
)

UNKNOWN_ROW = TableRow("", None, RouteTargetType.UNKNOWN, "unknown", None)

EXTERNAL_KIND: dict[RouteTargetType, str] = {
    RouteTargetType.VPN_GATEWAY: "vpn_gateway",
    RouteTargetType.TRANSIT_GATEWAY: "transit_gateway",
    RouteTargetType.VPC_PEERING: "vpc_peering",
    RouteTargetType.CARRIER_GATEWAY: "carrier_gateway",
    RouteTargetType.LOCAL_GATEWAY: "local_gateway",
    RouteTargetType.CORE_NETWORK: "core_network",
}


@dataclass(frozen=True)
class ResolvedRoute:
    family: RouteFamily | None
    destination: str | None
    row: TableRow
    target_id: str | None
    via_instance_id: str | None
    state: str


def match_row(route: dict[str, Any]) -> tuple[TableRow, str | None]:
    for row in ROUTE_TARGET_TABLE:
        value = route.get(row.field)
        if not value:
            continue
        if row.id_prefix is None:
            return row, value
        if value == row.id_prefix or (
            row.id_prefix.endswith("-") and str(value).startswith(row.id_prefix)
        ):
            return row, value
    return UNKNOWN_ROW, None


def resolve_route(route: dict[str, Any]) -> ResolvedRoute:
    if route.get("DestinationCidrBlock"):
        family, dest = RouteFamily.IPV4, route["DestinationCidrBlock"]
    elif route.get("DestinationIpv6CidrBlock"):
        family, dest = RouteFamily.IPV6, route["DestinationIpv6CidrBlock"]
    elif route.get("DestinationPrefixListId"):
        family, dest = RouteFamily.PREFIX_LIST, route["DestinationPrefixListId"]
    else:
        family, dest = None, None
    row, target_id = match_row(route)
    via = route.get("InstanceId") if row.target_type == RouteTargetType.ENI else None
    return ResolvedRoute(family, dest, row, target_id, via, str(route.get("State", "active")))


DEFAULT_V4 = "0.0.0.0/0"
DEFAULT_V6 = "::/0"


def _default(routes: list[ResolvedRoute], family: RouteFamily, dest: str) -> ResolvedRoute | None:
    return next((r for r in routes if r.family == family and r.destination == dest), None)


def _as_default(r: ResolvedRoute | None) -> dict[str, Any] | None:
    if r is None:
        return None
    return {"target_type": r.row.target_type.value, "target_id": r.target_id, "state": r.state}


def classify_ipv4(r: ResolvedRoute | None) -> str:
    if r is None:
        return "private"
    if r.state == "blackhole":
        return "blackhole"
    if r.row.target_type == RouteTargetType.INTERNET_GATEWAY:
        return "public_route"
    if r.row.target_type == RouteTargetType.NAT_GATEWAY:
        return "nat_egress"
    return "other"


def classify_ipv6(r: ResolvedRoute | None, has_ipv6: bool) -> str:
    if not has_ipv6:
        return "no_ipv6"
    if r is None:
        return "private"
    if r.state == "blackhole":
        return "blackhole"
    if r.row.target_type == RouteTargetType.INTERNET_GATEWAY:
        return "public_route"
    if r.row.target_type == RouteTargetType.EGRESS_ONLY_INTERNET_GATEWAY:
        return "egress_only"
    return "other"


def routing_summary(
    routes: list[ResolvedRoute], has_ipv6: bool, gwlb_endpoint_ids: set[str]
) -> dict[str, Any]:
    v4 = _default(routes, RouteFamily.IPV4, DEFAULT_V4)
    v6 = _default(routes, RouteFamily.IPV6, DEFAULT_V6)
    appliance = any(
        r.destination not in (DEFAULT_V4, DEFAULT_V6)
        and (
            r.row.target_type in (RouteTargetType.ENI, RouteTargetType.INSTANCE)
            or (
                r.row.target_type == RouteTargetType.VPC_ENDPOINT
                and r.target_id in gwlb_endpoint_ids
            )
        )
        for r in routes
    )
    return {
        "ipv4_default": _as_default(v4),
        "ipv6_default": _as_default(v6),
        "has_more_specific_routes_to_appliances": appliance,
        "classification": {"ipv4": classify_ipv4(v4), "ipv6": classify_ipv6(v6, has_ipv6)},
    }
