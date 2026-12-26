"""Snapshot schema enumerations (SPEC §4, §7). Strings outside these enums are not allowed."""

from __future__ import annotations

from enum import StrEnum

SCHEMA_VERSION = "2.0"


class NodeType(StrEnum):
    ACCOUNT = "account"
    REGION = "region"
    AWS_MANAGED_NETWORK = "aws_managed_network"
    VPC = "vpc"
    AZ = "az"
    SUBNET = "subnet"
    INTERNET = "internet"
    INTERNET_GATEWAY = "internet_gateway"
    EGRESS_ONLY_INTERNET_GATEWAY = "egress_only_internet_gateway"
    NAT_GATEWAY = "nat_gateway"
    VPC_ENDPOINT = "vpc_endpoint"
    ROUTE_TABLE = "route_table"
    NETWORK_ACL = "network_acl"
    SECURITY_GROUP = "security_group"
    ENI = "eni"
    EC2_INSTANCE = "ec2_instance"
    LOAD_BALANCER = "load_balancer"
    TARGET_GROUP = "target_group"
    RDS_INSTANCE = "rds_instance"
    ECS_CLUSTER = "ecs_cluster"
    ECS_SERVICE = "ecs_service"
    LAMBDA_FUNCTION = "lambda_function"
    S3_BUCKET = "s3_bucket"
    EXTERNAL_TARGET = "external_target"


class RelationshipCategory(StrEnum):
    NETWORK_ATTACHMENT = "network_attachment"
    TRAFFIC = "traffic"


class RelationshipKind(StrEnum):
    # network_attachment
    ENI_ATTACHED_TO = "eni_attached_to"
    ENI_IN_SUBNET = "eni_in_subnet"
    USES_SECURITY_GROUP = "uses_security_group"
    SUBNET_ROUTE_TABLE = "subnet_route_table"
    SUBNET_NETWORK_ACL = "subnet_network_acl"
    GATEWAY_ATTACHED_TO_VPC = "gateway_attached_to_vpc"
    LB_IN_SUBNET = "lb_in_subnet"
    CONFIGURED_IN_SUBNET = "configured_in_subnet"
    DB_SUBNET_GROUP_MEMBER = "db_subnet_group_member"
    ENDPOINT_IN_SUBNET = "endpoint_in_subnet"
    # traffic
    ROUTE = "route"
    LISTENER_FORWARDS = "listener_forwards"
    TARGETS = "targets"
    SERVICE_REGISTERS = "service_registers"


class Certainty(StrEnum):
    CONFIRMED = "confirmed"
    DERIVED = "derived"


class EvidenceType(StrEnum):
    API_FIELD = "api_field"
    DERIVATION = "derivation"


class PremiseRefType(StrEnum):
    RELATIONSHIP = "relationship"
    NODE_PROPERTY = "node_property"


class UnresolvedReason(StrEnum):
    AMBIGUOUS = "ambiguous"
    NOT_COLLECTED = "not_collected"
    PERMISSION_DENIED = "permission_denied"
    UNSUPPORTED = "unsupported"
    EXTERNAL = "external"


class CollectionStatus(StrEnum):
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    SKIPPED = "skipped"
    NOT_APPLICABLE = "not_applicable"


class ErrorClass(StrEnum):
    PERMISSION = "permission"
    THROTTLING = "throttling"
    NETWORK = "network"
    REGION_DISABLED = "region_disabled"
    SERVICE = "service"
    CLIENT = "client"
    UNKNOWN = "unknown"


class RedactionLevel(StrEnum):
    NONE = "none"
    BASIC = "basic"
    STANDARD = "standard"
    STRICT = "strict"


class RouteFamily(StrEnum):
    IPV4 = "ipv4"
    IPV6 = "ipv6"
    PREFIX_LIST = "prefix_list"


class RouteTargetType(StrEnum):
    """SPEC §4.8 Route target mapping table, column `target_type`."""

    LOCAL = "local"
    INTERNET_GATEWAY = "internet_gateway"
    VPN_GATEWAY = "vpn_gateway"
    VPC_ENDPOINT = "vpc_endpoint"
    EGRESS_ONLY_INTERNET_GATEWAY = "egress_only_internet_gateway"
    NAT_GATEWAY = "nat_gateway"
    ENI = "eni"
    INSTANCE = "instance"
    TRANSIT_GATEWAY = "transit_gateway"
    VPC_PEERING = "vpc_peering"
    CARRIER_GATEWAY = "carrier_gateway"
    LOCAL_GATEWAY = "local_gateway"
    CORE_NETWORK = "core_network"
    UNKNOWN = "unknown"


class Ipv4Classification(StrEnum):
    PUBLIC_ROUTE = "public_route"
    NAT_EGRESS = "nat_egress"
    PRIVATE = "private"
    OTHER = "other"
    BLACKHOLE = "blackhole"


class Ipv6Classification(StrEnum):
    PUBLIC_ROUTE = "public_route"
    EGRESS_ONLY = "egress_only"
    PRIVATE = "private"
    OTHER = "other"
    BLACKHOLE = "blackhole"
    NO_IPV6 = "no_ipv6"


class SgSourceKind(StrEnum):
    CIDR_V4 = "cidr_v4"
    CIDR_V6 = "cidr_v6"
    SG = "sg"
    PREFIX_LIST = "prefix_list"


class LbType(StrEnum):
    APPLICATION = "application"
    NETWORK = "network"
    GATEWAY = "gateway"


class LbScheme(StrEnum):
    INTERNET_FACING = "internet-facing"
    INTERNAL = "internal"


class LbIpAddressType(StrEnum):
    IPV4 = "ipv4"
    DUALSTACK = "dualstack"
    DUALSTACK_WITHOUT_PUBLIC_IPV4 = "dualstack-without-public-ipv4"


class ListenerActionType(StrEnum):
    FORWARD = "forward"
    AUTHENTICATE_OIDC = "authenticate-oidc"
    AUTHENTICATE_COGNITO = "authenticate-cognito"
    REDIRECT = "redirect"
    FIXED_RESPONSE = "fixed-response"


class TargetType(StrEnum):
    INSTANCE = "instance"
    IP = "ip"
    LAMBDA = "lambda"
    ALB = "alb"


class RdsNetworkType(StrEnum):
    IPV4 = "IPV4"
    DUAL = "DUAL"


class NaclAction(StrEnum):
    ALLOW = "allow"
    DENY = "deny"


# --- analysis (§7) ---


class Category(StrEnum):
    CONFIGURATION_RISK = "configuration_risk"
    POTENTIAL_EXPOSURE = "potential_exposure"
    CONFIGURATION_EXPOSURE = "configuration_exposure"


class ExposureType(StrEnum):
    NETWORK_REACHABILITY = "network_reachability"
    RESOURCE_POLICY_PUBLIC = "resource_policy_public"
    NONE = "none"


class Severity(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class DecisionBasis(StrEnum):
    ALL_HOPS_PASS = "all_hops_pass"
    HOP_FAILED = "hop_failed"
    UNKNOWN_HOPS = "unknown_hops"
    POLICY_STATUS_PUBLIC = "policy_status_public"
    ACL_PUBLIC_GRANT = "acl_public_grant"
    SINGLE_SETTING = "single_setting"
    PARTIAL_SEGMENTS = "partial_segments"


class PathType(StrEnum):
    INTERNET_INBOUND = "internet_inbound"
    INTERNET_OUTBOUND = "internet_outbound"
    INTERNAL = "internal"
    SERVICE = "service"


class EndpointKind(StrEnum):
    INTERNET = "internet"
    NODE = "node"
    CIDR = "cidr"


class Family(StrEnum):
    IPV4 = "ipv4"
    IPV6 = "ipv6"


class Protocol(StrEnum):
    TCP = "tcp"
    UDP = "udp"


class HopResult(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"


class PathVerdict(StrEnum):
    REACHABLE_BY_CONFIG = "reachable_by_config"
    PARTIALLY_REACHABLE = "partially_reachable"
    INDETERMINATE = "indeterminate"
    BLOCKED = "blocked"


class CoverageStatus(StrEnum):
    EVALUATED = "evaluated"
    PARTIALLY_EVALUATED = "partially_evaluated"
    NOT_EVALUATED = "not_evaluated"


class CoverageReason(StrEnum):
    REQUIRED_OPERATION_FAILED = "required_operation_failed"
    REQUIRED_OPERATION_PARTIAL = "required_operation_partial"
    UNSUPPORTED_PROTOCOL = "unsupported_protocol"
    PATH_LIMIT = "path_limit"
    UNSUPPORTED_RESOURCE = "unsupported_resource"
    FIXED_SCOPE = "fixed_scope"
