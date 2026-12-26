"""Snapshot schema 2.0 (SPEC §4, §7.1, §7.2, §7.7, §7.10).

This module is the single source of truth for the CLI <-> Viewer contract.
JSON Schema (`schema/snapshot.schema.json`) and TS types are generated from it.

Unknown fields are ignored on input (tolerant reader, §4.10).
AWS-provided free-form values (instance state, engine name, ...) stay `str`;
values whose meaning this tool defines use the enums in `enums.py`.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from infraviz.schema.enums import (
    SCHEMA_VERSION,
    Category,
    Certainty,
    CollectionStatus,
    Confidence,
    CoverageReason,
    CoverageStatus,
    DecisionBasis,
    EndpointKind,
    ErrorClass,
    EvidenceType,
    ExposureType,
    Family,
    HopResult,
    Ipv4Classification,
    Ipv6Classification,
    LbIpAddressType,
    LbScheme,
    LbType,
    ListenerActionType,
    NaclAction,
    NodeType,
    PathType,
    PathVerdict,
    PremiseRefType,
    Protocol,
    RdsNetworkType,
    RedactionLevel,
    RelationshipCategory,
    RelationshipKind,
    RouteFamily,
    RouteTargetType,
    Severity,
    SgSourceKind,
    TargetType,
    UnresolvedReason,
)


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=False, use_enum_values=False)


PortRange = Annotated[list[int], Field(min_length=2, max_length=2)]

# --------------------------------------------------------------------------- evidence (§4.4)


class Premise(_Model):
    ref_type: PremiseRefType
    id: str
    field: str | None = None


class Evidence(_Model):
    type: EvidenceType
    operation: str | None = None
    field_path: str | None = None
    region: str | None = None
    collected_at: str | None = None
    rule_id: str | None = None
    premises: list[Premise] = Field(default_factory=list)


class Containment(_Model):
    parent: str | None
    certainty: Certainty
    evidence: list[Evidence] = Field(default_factory=list)


# --------------------------------------------------------------------------- properties (§4.7)


class EmptyProps(_Model):
    pass


class BpaFlags(_Model):
    block_public_acls: bool
    ignore_public_acls: bool
    block_public_policy: bool
    restrict_public_buckets: bool


BpaValue = BpaFlags | None | Literal["not_collected"]


class AccountProps(_Model):
    bpa_account: BpaValue = "not_collected"


class VpcProps(_Model):
    # Not listed in §4.7; required by strict redaction (§9.4). See docs/QUESTIONS.md Q-001.
    cidr_ipv4_blocks: list[str] = Field(default_factory=list)
    cidr_ipv6_blocks: list[str] = Field(default_factory=list)
    is_default: bool = False


class AzProps(_Model):
    az: str
    vpc_id: str


class DefaultRoute(_Model):
    target_type: RouteTargetType
    target_id: str | None
    state: str


class RoutingClassification(_Model):
    ipv4: Ipv4Classification
    ipv6: Ipv6Classification


class RoutingSummary(_Model):
    ipv4_default: DefaultRoute | None
    ipv6_default: DefaultRoute | None
    has_more_specific_routes_to_appliances: bool
    classification: RoutingClassification


class SubnetProps(_Model):
    cidr_ipv4: str | None
    cidr_ipv6: list[str] = Field(default_factory=list)
    az: str
    map_public_ip_on_launch: bool
    assign_ipv6_on_creation: bool
    ipv6_native: bool
    routing_summary: RoutingSummary | None


class GatewayProps(_Model):
    vpc_id: str | None


class NatGatewayProps(_Model):
    subnet_id: str
    connectivity_type: str
    state: str
    public_ipv4s: list[str] = Field(default_factory=list)
    private_ipv4s: list[str] = Field(default_factory=list)


class VpcEndpointProps(_Model):
    vpc_endpoint_type: str
    service_name: str
    state: str
    subnet_ids: list[str] = Field(default_factory=list)
    route_table_ids: list[str] = Field(default_factory=list)


class Route(_Model):
    family: RouteFamily
    destination: str
    target_type: RouteTargetType
    target_id: str | None
    state: str
    via_instance_id: str | None = None


class RouteTableProps(_Model):
    vpc_id: str
    is_main: bool
    routes: list[Route] = Field(default_factory=list)


class NaclEntry(_Model):
    rule_number: int
    egress: bool
    protocol: str
    port_range: PortRange | None
    cidr_v4: str | None = None
    cidr_v6: str | None = None
    action: NaclAction


class NetworkAclProps(_Model):
    vpc_id: str
    is_default: bool
    entries: list[NaclEntry] = Field(default_factory=list)


class SgSource(_Model):
    kind: SgSourceKind
    value: str


class SgRule(_Model):
    protocol: str
    from_port: int | None
    to_port: int | None
    sources: list[SgSource] = Field(default_factory=list)


class SecurityGroupProps(_Model):
    vpc_id: str
    ingress: list[SgRule] = Field(default_factory=list)
    egress: list[SgRule] = Field(default_factory=list)


class EniAttachment(_Model):
    instance_id: str | None
    device_index: int | None
    network_card_index: int | None


class EniProps(_Model):
    interface_type: str
    requester_managed: bool
    private_ipv4s: list[str] = Field(default_factory=list)
    public_ipv4: str | None
    ipv6_addresses: list[str] = Field(default_factory=list)
    ipv4_prefixes: list[str] = Field(default_factory=list)
    ipv6_prefixes: list[str] = Field(default_factory=list)
    subnet_id: str
    security_group_ids: list[str] = Field(default_factory=list)
    attachment: EniAttachment | None
    source_dest_check: bool | None


class Ec2InstanceProps(_Model):
    instance_type: str
    state: str
    primary_eni_id: str | None
    eni_ids: list[str] = Field(default_factory=list)
    iam_instance_profile_arn: str | None


class AzMapping(_Model):
    az: str
    subnet_id: str
    eip_allocation_ids: list[str] = Field(default_factory=list)
    private_ipv4s: list[str] = Field(default_factory=list)
    ipv6_addresses: list[str] = Field(default_factory=list)


class TargetGroupWeight(_Model):
    arn: str
    weight: int


class ForwardConfig(_Model):
    target_groups: list[TargetGroupWeight] = Field(default_factory=list)
    stickiness_enabled: bool = False


class AuthenticateConfig(_Model):
    on_unauthenticated_request: str | None
    scope: str | None


class ListenerAction(_Model):
    order: int | None
    type: ListenerActionType
    forward: ForwardConfig | None = None
    authenticate: AuthenticateConfig | None = None


class RuleCondition(_Model):
    """API response structure kept verbatim (`*Config` objects included)."""

    model_config = ConfigDict(extra="allow")
    field: str
    values: list[str] = Field(default_factory=list)


class ListenerRule(_Model):
    arn: str
    priority: int | Literal["default"]
    conditions: list[RuleCondition] = Field(default_factory=list)
    actions: list[ListenerAction] = Field(default_factory=list)


class Listener(_Model):
    arn: str
    protocol: str
    port: int
    default_actions: list[ListenerAction] = Field(default_factory=list)
    rules: list[ListenerRule] = Field(default_factory=list)


class LoadBalancerProps(_Model):
    lb_type: LbType
    scheme: LbScheme
    ip_address_type: LbIpAddressType
    dns_name: str | None
    security_group_ids: list[str] = Field(default_factory=list)
    sg_enforced: bool
    az_mappings: list[AzMapping] = Field(default_factory=list)
    listeners: list[Listener] = Field(default_factory=list)
    rules_collected: bool


class HealthCheckSummary(_Model):
    protocol: str | None
    port: str | None
    path: str | None = None


class Target(_Model):
    id: str
    port: int | None
    az: str | None
    health_state: str | None


class TargetGroupProps(_Model):
    target_type: TargetType
    protocol: str | None
    port: int | None
    vpc_id: str | None
    health_check: HealthCheckSummary | None
    targets: list[Target] = Field(default_factory=list)


class RdsInstanceProps(_Model):
    engine: str
    instance_class: str
    multi_az: bool
    publicly_accessible: bool
    endpoint_port: int | None
    az: str | None
    secondary_az: str | None
    db_subnet_group_subnet_ids: list[str] = Field(default_factory=list)
    security_group_ids: list[str] = Field(default_factory=list)
    network_type: RdsNetworkType | None


class EcsClusterProps(_Model):
    status: str | None


class CapacityProviderItem(_Model):
    capacity_provider: str
    weight: int | None = None
    base: int | None = None


class EcsLoadBalancer(_Model):
    target_group_arn: str | None
    container_name: str | None
    container_port: int | None


class EcsServiceProps(_Model):
    cluster_arn: str
    launch_type: str | None
    capacity_provider_strategy: list[CapacityProviderItem] = Field(default_factory=list)
    network_mode: str | None
    desired_count: int
    running_count: int
    configured_subnet_ids: list[str] = Field(default_factory=list)
    configured_security_group_ids: list[str] = Field(default_factory=list)
    assign_public_ip: bool | None
    load_balancers: list[EcsLoadBalancer] = Field(default_factory=list)
    running_task_eni_ids: list[str] = Field(default_factory=list)


class LambdaFunctionProps(_Model):
    runtime: str | None
    vpc_subnet_ids: list[str] = Field(default_factory=list)
    vpc_security_group_ids: list[str] = Field(default_factory=list)
    role_arn: str
    env_var_count: int | None = None
    ipv6_allowed_for_dual_stack: bool = False


class AclGrant(_Model):
    grantee: Literal["AllUsers", "AuthenticatedUsers"]
    permission: str


class S3BucketProps(_Model):
    region: str | None
    bpa_bucket: BpaValue = "not_collected"
    policy_is_public: bool | None
    acl_public_grants: list[AclGrant] = Field(default_factory=list)


class ExternalTargetProps(_Model):
    target_kind: Literal[
        "vpn_gateway",
        "transit_gateway",
        "vpc_peering",
        "carrier_gateway",
        "local_gateway",
        "core_network",
        "ip",
    ]
    external_id: str


# --------------------------------------------------------------------------- nodes (§4.2, §4.6)


class _NodeBase(_Model):
    id: str
    name: str
    account_id: str
    region: str | None
    tags: dict[str, str] = Field(default_factory=dict)
    containment: Containment
    source_operations: list[str] = Field(default_factory=list)
    console_url: str | None = None
    out_of_scope: bool = False


class AccountNode(_NodeBase):
    type: Literal[NodeType.ACCOUNT]
    properties: AccountProps


class RegionNode(_NodeBase):
    type: Literal[NodeType.REGION]
    properties: EmptyProps


class AwsManagedNetworkNode(_NodeBase):
    type: Literal[NodeType.AWS_MANAGED_NETWORK]
    properties: EmptyProps


class VpcNode(_NodeBase):
    type: Literal[NodeType.VPC]
    properties: VpcProps


class AzNode(_NodeBase):
    type: Literal[NodeType.AZ]
    properties: AzProps


class SubnetNode(_NodeBase):
    type: Literal[NodeType.SUBNET]
    properties: SubnetProps


class InternetNode(_NodeBase):
    type: Literal[NodeType.INTERNET]
    properties: EmptyProps


class InternetGatewayNode(_NodeBase):
    type: Literal[NodeType.INTERNET_GATEWAY]
    properties: GatewayProps


class EgressOnlyInternetGatewayNode(_NodeBase):
    type: Literal[NodeType.EGRESS_ONLY_INTERNET_GATEWAY]
    properties: GatewayProps


class NatGatewayNode(_NodeBase):
    type: Literal[NodeType.NAT_GATEWAY]
    properties: NatGatewayProps


class VpcEndpointNode(_NodeBase):
    type: Literal[NodeType.VPC_ENDPOINT]
    properties: VpcEndpointProps


class RouteTableNode(_NodeBase):
    type: Literal[NodeType.ROUTE_TABLE]
    properties: RouteTableProps


class NetworkAclNode(_NodeBase):
    type: Literal[NodeType.NETWORK_ACL]
    properties: NetworkAclProps


class SecurityGroupNode(_NodeBase):
    type: Literal[NodeType.SECURITY_GROUP]
    properties: SecurityGroupProps


class EniNode(_NodeBase):
    type: Literal[NodeType.ENI]
    properties: EniProps


class Ec2InstanceNode(_NodeBase):
    type: Literal[NodeType.EC2_INSTANCE]
    properties: Ec2InstanceProps


class LoadBalancerNode(_NodeBase):
    type: Literal[NodeType.LOAD_BALANCER]
    properties: LoadBalancerProps


class TargetGroupNode(_NodeBase):
    type: Literal[NodeType.TARGET_GROUP]
    properties: TargetGroupProps


class RdsInstanceNode(_NodeBase):
    type: Literal[NodeType.RDS_INSTANCE]
    properties: RdsInstanceProps


class EcsClusterNode(_NodeBase):
    type: Literal[NodeType.ECS_CLUSTER]
    properties: EcsClusterProps


class EcsServiceNode(_NodeBase):
    type: Literal[NodeType.ECS_SERVICE]
    properties: EcsServiceProps


class LambdaFunctionNode(_NodeBase):
    type: Literal[NodeType.LAMBDA_FUNCTION]
    properties: LambdaFunctionProps


class S3BucketNode(_NodeBase):
    type: Literal[NodeType.S3_BUCKET]
    properties: S3BucketProps


class ExternalTargetNode(_NodeBase):
    type: Literal[NodeType.EXTERNAL_TARGET]
    properties: ExternalTargetProps


Node = Annotated[
    AccountNode
    | RegionNode
    | AwsManagedNetworkNode
    | VpcNode
    | AzNode
    | SubnetNode
    | InternetNode
    | InternetGatewayNode
    | EgressOnlyInternetGatewayNode
    | NatGatewayNode
    | VpcEndpointNode
    | RouteTableNode
    | NetworkAclNode
    | SecurityGroupNode
    | EniNode
    | Ec2InstanceNode
    | LoadBalancerNode
    | TargetGroupNode
    | RdsInstanceNode
    | EcsClusterNode
    | EcsServiceNode
    | LambdaFunctionNode
    | S3BucketNode
    | ExternalTargetNode,
    Field(discriminator="type"),
]

# --------------------------------------------------------------------------- relationships (§4.3)


class Relationship(_Model):
    id: str
    category: RelationshipCategory
    kind: RelationshipKind
    source: str
    target: str
    certainty: Certainty
    evidence: list[Evidence] = Field(min_length=1)
    properties: dict[str, Any] = Field(default_factory=dict)


class Unresolved(_Model):
    id: str
    subject: str
    expected_kind: str
    reason: UnresolvedReason
    candidates: list[str] = Field(default_factory=list)
    detail: str | None = None


# --------------------------------------------------------------------------- collection (§4.9)


class CollectionOperation(_Model):
    service: str
    region: str | None
    operation: str
    status: CollectionStatus
    error_code: str | None = None
    error_class: ErrorClass | None = None
    items: int = 0
    pages: int = 0
    duration_ms: int = 0
    required_iam_action: str | None = None
    detail: str | None = None


class CollectionSummary(_Model):
    service: str
    region: str | None
    status: CollectionStatus
    affected_node_types: list[NodeType] = Field(default_factory=list)


class Collection(_Model):
    operations: list[CollectionOperation] = Field(default_factory=list)
    summary: list[CollectionSummary] = Field(default_factory=list)


# --------------------------------------------------------------------------- metadata (§4.1)


class Redaction(_Model):
    level: RedactionLevel = RedactionLevel.NONE
    salt_fingerprint: str | None = None
    notes: list[str] = Field(default_factory=list)


class SdkVersions(_Model):
    boto3: str
    botocore: str


class PreCollectionScope(_Model):
    regions: list[str] = Field(default_factory=list)
    services: list[str] = Field(default_factory=list)


class DefaultViewScope(_Model):
    vpc_ids: list[str] = Field(default_factory=list)
    tags: dict[str, str] = Field(default_factory=dict)


class Scope(_Model):
    pre_collection: PreCollectionScope = Field(default_factory=PreCollectionScope)
    default_view: DefaultViewScope = Field(default_factory=DefaultViewScope)
    trimmed: bool = False


class Metadata(_Model):
    tool_version: str
    generated_at: str
    account_id: str
    partition: str = "aws"
    redaction: Redaction = Field(default_factory=Redaction)
    sdk: SdkVersions | None = None
    scope: Scope = Field(default_factory=Scope)


# --------------------------------------------------------------------------- paths (§7.3, §7.7)


class PathSegment(_Model):
    port_range: PortRange
    verdict: HopResult


class HopSegment(_Model):
    port_range: PortRange
    result: HopResult


class PartialRange(_Model):
    cidr: str
    action: NaclAction
    rule_number: int | None = None


class HopCandidate(_Model):
    subnet_id: str
    result: HopResult


class Hop(_Model):
    seq: int
    hop: str
    node: str | None
    segments: list[HopSegment] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)
    partial_ranges: list[PartialRange] = Field(default_factory=list)
    candidates: list[HopCandidate] = Field(default_factory=list)


class PathEndpoint(_Model):
    kind: EndpointKind
    family: Family | None = None
    node: str | None = None
    cidr: str | None = None


class PathVia(_Model):
    az: str | None = None
    listener: str | None = None
    rule_priority: int | Literal["default"] | None = None
    action_order: int | None = None
    target_group: str | None = None
    conditions_summary: str | None = None


class PathAttributes(_Model):
    requires_authentication: bool = False
    restricted_sources: list[str] = Field(default_factory=list)
    terminates_at_listener: bool = False
    failover_verdict: PathVerdict | None = None


class Path(_Model):
    id: str
    path_type: PathType
    planner: str
    source: PathEndpoint
    destination: PathEndpoint
    protocol: Protocol
    segments: list[PathSegment] = Field(default_factory=list)
    via: PathVia = Field(default_factory=PathVia)
    hops: list[Hop] = Field(default_factory=list)
    attributes: PathAttributes = Field(default_factory=PathAttributes)
    verdict: PathVerdict


# --------------------------------------------------------------------------- findings (§7.1, §7.2)


class Decision(_Model):
    basis: DecisionBasis
    decisive_hops: list[str] = Field(default_factory=list)
    unknown_hops: list[str] = Field(default_factory=list)
    failed_hops: list[str] = Field(default_factory=list)
    confidence_rules_applied: list[str] = Field(default_factory=list)


class Finding(_Model):
    id: str
    rule_id: str
    rule_version: int
    category: Category
    exposure_type: ExposureType
    severity: Severity
    confidence: Confidence
    resource_ids: list[str] = Field(min_length=1)
    path_id: str | None = None
    title: str
    description: str = ""
    decision: Decision
    evidence: list[Evidence]
    missing_data: list[str]
    limitations: list[str]


ALLOWED_FINDING_COMBINATIONS: frozenset[tuple[Category, ExposureType]] = frozenset(
    {
        (Category.CONFIGURATION_RISK, ExposureType.NETWORK_REACHABILITY),
        (Category.CONFIGURATION_RISK, ExposureType.RESOURCE_POLICY_PUBLIC),
        (Category.CONFIGURATION_RISK, ExposureType.NONE),
        (Category.POTENTIAL_EXPOSURE, ExposureType.NETWORK_REACHABILITY),
        (Category.POTENTIAL_EXPOSURE, ExposureType.RESOURCE_POLICY_PUBLIC),
        (Category.CONFIGURATION_EXPOSURE, ExposureType.NETWORK_REACHABILITY),
        (Category.CONFIGURATION_EXPOSURE, ExposureType.RESOURCE_POLICY_PUBLIC),
    }
)


class AnalysisCoverage(_Model):
    rule_id: str
    region: str | None
    status: CoverageStatus
    reason_code: CoverageReason | None = None
    detail: str | None = None


# --------------------------------------------------------------------------- prefix lists


class PrefixList(_Model):
    """Managed prefix list referenced by an SG rule or route (docs/QUESTIONS.md Q-010).

    `entries` is null when GetManagedPrefixListEntries failed (analysis treats it as unknown).
    """

    id: str
    region: str
    name: str | None
    address_family: str | None
    owner_id: str | None
    entries: list[str] | None


# --------------------------------------------------------------------------- snapshot (§4.1)


class Snapshot(_Model):
    schema_version: str = Field(default=SCHEMA_VERSION, pattern=r"^2\.\d+$")
    metadata: Metadata
    collection: Collection = Field(default_factory=Collection)
    nodes: list[Node] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)
    unresolved: list[Unresolved] = Field(default_factory=list)
    prefix_lists: list[PrefixList] = Field(default_factory=list)
    paths: list[Path] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    analysis_coverage: list[AnalysisCoverage] = Field(default_factory=list)
