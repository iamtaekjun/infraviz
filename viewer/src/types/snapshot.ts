/* eslint-disable */
/** Generated from schema/snapshot.schema.json by scripts/gen-types.mjs. Do not edit. */

export type CoverageReason =
  | "required_operation_failed"
  | "required_operation_partial"
  | "unsupported_protocol"
  | "path_limit"
  | "unsupported_resource"
  | "fixed_scope";
export type CoverageStatus = "evaluated" | "partially_evaluated" | "not_evaluated";
export type ErrorClass =
  "permission" | "throttling" | "network" | "region_disabled" | "service" | "client" | "unknown";
export type CollectionStatus = "success" | "partial" | "failed" | "skipped" | "not_applicable";
export type NodeType =
  | "account"
  | "region"
  | "aws_managed_network"
  | "vpc"
  | "az"
  | "subnet"
  | "internet"
  | "internet_gateway"
  | "egress_only_internet_gateway"
  | "nat_gateway"
  | "vpc_endpoint"
  | "route_table"
  | "network_acl"
  | "security_group"
  | "eni"
  | "ec2_instance"
  | "load_balancer"
  | "target_group"
  | "rds_instance"
  | "ecs_cluster"
  | "ecs_service"
  | "lambda_function"
  | "s3_bucket"
  | "external_target";
export type Category = "configuration_risk" | "potential_exposure" | "configuration_exposure";
export type Confidence = "high" | "medium" | "low";
export type DecisionBasis =
  | "all_hops_pass"
  | "hop_failed"
  | "unknown_hops"
  | "policy_status_public"
  | "acl_public_grant"
  | "single_setting"
  | "partial_segments";
export type PremiseRefType = "relationship" | "node_property";
export type EvidenceType = "api_field" | "derivation";
export type ExposureType = "network_reachability" | "resource_policy_public" | "none";
export type Severity = "high" | "medium" | "low" | "info";
export type RedactionLevel = "none" | "basic" | "standard" | "strict";
export type Certainty = "confirmed" | "derived";
export type Ipv4Classification = "public_route" | "nat_egress" | "private" | "other" | "blackhole";
export type Ipv6Classification =
  "public_route" | "egress_only" | "private" | "other" | "blackhole" | "no_ipv6";
/**
 * SPEC §4.8 Route target mapping table, column `target_type`.
 */
export type RouteTargetType =
  | "local"
  | "internet_gateway"
  | "vpn_gateway"
  | "vpc_endpoint"
  | "egress_only_internet_gateway"
  | "nat_gateway"
  | "eni"
  | "instance"
  | "transit_gateway"
  | "vpc_peering"
  | "carrier_gateway"
  | "local_gateway"
  | "core_network"
  | "unknown";
export type RouteFamily = "ipv4" | "ipv6" | "prefix_list";
export type NaclAction = "allow" | "deny";
export type SgSourceKind = "cidr_v4" | "cidr_v6" | "sg" | "prefix_list";
export type LbIpAddressType = "ipv4" | "dualstack" | "dualstack-without-public-ipv4";
export type LbType = "application" | "network" | "gateway";
export type ListenerActionType =
  "forward" | "authenticate-oidc" | "authenticate-cognito" | "redirect" | "fixed-response";
export type LbScheme = "internet-facing" | "internal";
export type TargetType = "instance" | "ip" | "lambda" | "alb";
export type RdsNetworkType = "IPV4" | "DUAL";
export type PathVerdict =
  "reachable_by_config" | "partially_reachable" | "indeterminate" | "blocked";
export type Family = "ipv4" | "ipv6";
export type EndpointKind = "internet" | "node" | "cidr";
export type HopResult = "pass" | "fail" | "unknown" | "not_applicable";
export type PathType = "internet_inbound" | "internet_outbound" | "internal" | "service";
export type Protocol = "tcp" | "udp";
export type RelationshipCategory = "network_attachment" | "traffic";
export type RelationshipKind =
  | "eni_attached_to"
  | "eni_in_subnet"
  | "uses_security_group"
  | "subnet_route_table"
  | "subnet_network_acl"
  | "gateway_attached_to_vpc"
  | "lb_in_subnet"
  | "configured_in_subnet"
  | "db_subnet_group_member"
  | "endpoint_in_subnet"
  | "route"
  | "listener_forwards"
  | "targets"
  | "service_registers";
export type UnresolvedReason =
  "ambiguous" | "not_collected" | "permission_denied" | "unsupported" | "external";

export interface Snapshot {
  analysis_coverage?: AnalysisCoverage[];
  collection?: Collection;
  findings?: Finding[];
  metadata: Metadata;
  nodes?: (
    | AccountNode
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
    | ExternalTargetNode
  )[];
  paths?: Path[];
  prefix_lists?: PrefixList[];
  relationships?: Relationship[];
  schema_version?: string;
  unresolved?: Unresolved[];
}
export interface AnalysisCoverage {
  detail?: string | null;
  reason_code?: CoverageReason | null;
  region: string | null;
  rule_id: string;
  status: CoverageStatus;
}
export interface Collection {
  operations?: CollectionOperation[];
  summary?: CollectionSummary[];
}
export interface CollectionOperation {
  detail?: string | null;
  duration_ms?: number;
  error_class?: ErrorClass | null;
  error_code?: string | null;
  items?: number;
  operation: string;
  pages?: number;
  region: string | null;
  required_iam_action?: string | null;
  service: string;
  status: CollectionStatus;
}
export interface CollectionSummary {
  affected_node_types?: NodeType[];
  region: string | null;
  service: string;
  status: CollectionStatus;
}
export interface Finding {
  category: Category;
  confidence: Confidence;
  decision: Decision;
  description?: string;
  evidence: Evidence[];
  exposure_type: ExposureType;
  id: string;
  limitations: string[];
  missing_data: string[];
  path_id?: string | null;
  /**
   * @minItems 1
   */
  resource_ids: [string, ...string[]];
  rule_id: string;
  rule_version: number;
  severity: Severity;
  title: string;
}
export interface Decision {
  basis: DecisionBasis;
  confidence_rules_applied?: string[];
  decisive_hops?: string[];
  failed_hops?: string[];
  unknown_hops?: string[];
}
export interface Evidence {
  collected_at?: string | null;
  field_path?: string | null;
  operation?: string | null;
  premises?: Premise[];
  region?: string | null;
  rule_id?: string | null;
  type: EvidenceType;
}
export interface Premise {
  field?: string | null;
  id: string;
  ref_type: PremiseRefType;
}
export interface Metadata {
  account_id: string;
  generated_at: string;
  partition?: string;
  redaction?: Redaction;
  scope?: Scope;
  sdk?: SdkVersions | null;
  tool_version: string;
}
export interface Redaction {
  level?: RedactionLevel;
  notes?: string[];
  salt_fingerprint?: string | null;
}
export interface Scope {
  default_view?: DefaultViewScope;
  pre_collection?: PreCollectionScope;
  trimmed?: boolean;
}
export interface DefaultViewScope {
  tags?: {
    [k: string]: string;
  };
  vpc_ids?: string[];
}
export interface PreCollectionScope {
  regions?: string[];
  services?: string[];
}
export interface SdkVersions {
  boto3: string;
  botocore: string;
}
export interface AccountNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: AccountProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "account";
}
export interface Containment {
  certainty: Certainty;
  evidence?: Evidence[];
  parent: string | null;
}
export interface AccountProps {
  bpa_account?: BpaFlags | "not_collected" | null;
}
export interface BpaFlags {
  block_public_acls: boolean;
  block_public_policy: boolean;
  ignore_public_acls: boolean;
  restrict_public_buckets: boolean;
}
export interface RegionNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: EmptyProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "region";
}
export interface EmptyProps {}
export interface AwsManagedNetworkNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: EmptyProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "aws_managed_network";
}
export interface VpcNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: VpcProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "vpc";
}
export interface VpcProps {
  cidr_ipv4_blocks?: string[];
  cidr_ipv6_blocks?: string[];
  is_default?: boolean;
}
export interface AzNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: AzProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "az";
}
export interface AzProps {
  az: string;
  vpc_id: string;
}
export interface SubnetNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: SubnetProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "subnet";
}
export interface SubnetProps {
  assign_ipv6_on_creation: boolean;
  az: string;
  cidr_ipv4: string | null;
  cidr_ipv6?: string[];
  ipv6_native: boolean;
  map_public_ip_on_launch: boolean;
  routing_summary: RoutingSummary | null;
}
export interface RoutingSummary {
  classification: RoutingClassification;
  has_more_specific_routes_to_appliances: boolean;
  ipv4_default: DefaultRoute | null;
  ipv6_default: DefaultRoute | null;
}
export interface RoutingClassification {
  ipv4: Ipv4Classification;
  ipv6: Ipv6Classification;
}
export interface DefaultRoute {
  state: string;
  target_id: string | null;
  target_type: RouteTargetType;
}
export interface InternetNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: EmptyProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "internet";
}
export interface InternetGatewayNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: GatewayProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "internet_gateway";
}
export interface GatewayProps {
  vpc_id: string | null;
}
export interface EgressOnlyInternetGatewayNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: GatewayProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "egress_only_internet_gateway";
}
export interface NatGatewayNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: NatGatewayProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "nat_gateway";
}
export interface NatGatewayProps {
  connectivity_type: string;
  private_ipv4s?: string[];
  public_ipv4s?: string[];
  state: string;
  subnet_id: string;
}
export interface VpcEndpointNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: VpcEndpointProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "vpc_endpoint";
}
export interface VpcEndpointProps {
  route_table_ids?: string[];
  service_name: string;
  state: string;
  subnet_ids?: string[];
  vpc_endpoint_type: string;
}
export interface RouteTableNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: RouteTableProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "route_table";
}
export interface RouteTableProps {
  is_main: boolean;
  routes?: Route[];
  vpc_id: string;
}
export interface Route {
  destination: string;
  family: RouteFamily;
  state: string;
  target_id: string | null;
  target_type: RouteTargetType;
  via_instance_id?: string | null;
}
export interface NetworkAclNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: NetworkAclProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "network_acl";
}
export interface NetworkAclProps {
  entries?: NaclEntry[];
  is_default: boolean;
  vpc_id: string;
}
export interface NaclEntry {
  action: NaclAction;
  cidr_v4?: string | null;
  cidr_v6?: string | null;
  egress: boolean;
  port_range: [number, number] | null;
  protocol: string;
  rule_number: number;
}
export interface SecurityGroupNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: SecurityGroupProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "security_group";
}
export interface SecurityGroupProps {
  egress?: SgRule[];
  ingress?: SgRule[];
  vpc_id: string;
}
export interface SgRule {
  from_port: number | null;
  protocol: string;
  sources?: SgSource[];
  to_port: number | null;
}
export interface SgSource {
  kind: SgSourceKind;
  value: string;
}
export interface EniNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: EniProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "eni";
}
export interface EniProps {
  attachment: EniAttachment | null;
  interface_type: string;
  ipv4_prefixes?: string[];
  ipv6_addresses?: string[];
  ipv6_prefixes?: string[];
  private_ipv4s?: string[];
  public_ipv4: string | null;
  requester_managed: boolean;
  security_group_ids?: string[];
  source_dest_check: boolean | null;
  subnet_id: string;
}
export interface EniAttachment {
  device_index: number | null;
  instance_id: string | null;
  network_card_index: number | null;
}
export interface Ec2InstanceNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: Ec2InstanceProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "ec2_instance";
}
export interface Ec2InstanceProps {
  eni_ids?: string[];
  iam_instance_profile_arn: string | null;
  instance_type: string;
  primary_eni_id: string | null;
  state: string;
}
export interface LoadBalancerNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: LoadBalancerProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "load_balancer";
}
export interface LoadBalancerProps {
  az_mappings?: AzMapping[];
  dns_name: string | null;
  ip_address_type: LbIpAddressType;
  lb_type: LbType;
  listeners?: Listener[];
  rules_collected: boolean;
  scheme: LbScheme;
  security_group_ids?: string[];
  sg_enforced: boolean;
}
export interface AzMapping {
  az: string;
  eip_allocation_ids?: string[];
  ipv6_addresses?: string[];
  private_ipv4s?: string[];
  subnet_id: string;
}
export interface Listener {
  arn: string;
  default_actions?: ListenerAction[];
  port: number;
  protocol: string;
  rules?: ListenerRule[];
}
export interface ListenerAction {
  authenticate?: AuthenticateConfig | null;
  forward?: ForwardConfig | null;
  order: number | null;
  type: ListenerActionType;
}
export interface AuthenticateConfig {
  on_unauthenticated_request: string | null;
  scope: string | null;
}
export interface ForwardConfig {
  stickiness_enabled?: boolean;
  target_groups?: TargetGroupWeight[];
}
export interface TargetGroupWeight {
  arn: string;
  weight: number;
}
export interface ListenerRule {
  actions?: ListenerAction[];
  arn: string;
  conditions?: RuleCondition[];
  priority: number | "default";
}
/**
 * API response structure kept verbatim (`*Config` objects included).
 */
export interface RuleCondition {
  field: string;
  values?: string[];
  [k: string]: unknown;
}
export interface TargetGroupNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: TargetGroupProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "target_group";
}
export interface TargetGroupProps {
  health_check: HealthCheckSummary | null;
  port: number | null;
  protocol: string | null;
  target_type: TargetType;
  targets?: Target[];
  vpc_id: string | null;
}
export interface HealthCheckSummary {
  path?: string | null;
  port: string | null;
  protocol: string | null;
}
export interface Target {
  az: string | null;
  health_state: string | null;
  id: string;
  port: number | null;
}
export interface RdsInstanceNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: RdsInstanceProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "rds_instance";
}
export interface RdsInstanceProps {
  az: string | null;
  db_subnet_group_subnet_ids?: string[];
  endpoint_port: number | null;
  engine: string;
  instance_class: string;
  multi_az: boolean;
  network_type: RdsNetworkType | null;
  publicly_accessible: boolean;
  secondary_az: string | null;
  security_group_ids?: string[];
}
export interface EcsClusterNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: EcsClusterProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "ecs_cluster";
}
export interface EcsClusterProps {
  status: string | null;
}
export interface EcsServiceNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: EcsServiceProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "ecs_service";
}
export interface EcsServiceProps {
  assign_public_ip: boolean | null;
  capacity_provider_strategy?: CapacityProviderItem[];
  cluster_arn: string;
  configured_security_group_ids?: string[];
  configured_subnet_ids?: string[];
  desired_count: number;
  launch_type: string | null;
  load_balancers?: EcsLoadBalancer[];
  network_mode: string | null;
  running_count: number;
  running_task_eni_ids?: string[];
}
export interface CapacityProviderItem {
  base?: number | null;
  capacity_provider: string;
  weight?: number | null;
}
export interface EcsLoadBalancer {
  container_name: string | null;
  container_port: number | null;
  target_group_arn: string | null;
}
export interface LambdaFunctionNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: LambdaFunctionProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "lambda_function";
}
export interface LambdaFunctionProps {
  env_var_count?: number | null;
  ipv6_allowed_for_dual_stack?: boolean;
  role_arn: string;
  runtime: string | null;
  vpc_security_group_ids?: string[];
  vpc_subnet_ids?: string[];
}
export interface S3BucketNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: S3BucketProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "s3_bucket";
}
export interface S3BucketProps {
  acl_public_grants?: AclGrant[];
  bpa_bucket?: BpaFlags | "not_collected" | null;
  policy_is_public: boolean | null;
  region: string | null;
}
export interface AclGrant {
  grantee: "AllUsers" | "AuthenticatedUsers";
  permission: string;
}
export interface ExternalTargetNode {
  account_id: string;
  console_url?: string | null;
  containment: Containment;
  id: string;
  name: string;
  out_of_scope?: boolean;
  properties: ExternalTargetProps;
  region: string | null;
  source_operations?: string[];
  tags?: {
    [k: string]: string;
  };
  type: "external_target";
}
export interface ExternalTargetProps {
  external_id: string;
  target_kind:
    | "vpn_gateway"
    | "transit_gateway"
    | "vpc_peering"
    | "carrier_gateway"
    | "local_gateway"
    | "core_network"
    | "ip";
}
export interface Path {
  attributes?: PathAttributes;
  destination: PathEndpoint;
  hops?: Hop[];
  id: string;
  path_type: PathType;
  planner: string;
  protocol: Protocol;
  segments?: PathSegment[];
  source: PathEndpoint;
  verdict: PathVerdict;
  via?: PathVia;
}
export interface PathAttributes {
  failover_verdict?: PathVerdict | null;
  requires_authentication?: boolean;
  restricted_sources?: string[];
  terminates_at_listener?: boolean;
}
export interface PathEndpoint {
  cidr?: string | null;
  family?: Family | null;
  kind: EndpointKind;
  node?: string | null;
}
export interface Hop {
  candidates?: HopCandidate[];
  evidence?: Evidence[];
  hop: string;
  missing_data?: string[];
  node: string | null;
  partial_ranges?: PartialRange[];
  segments?: HopSegment[];
  seq: number;
}
export interface HopCandidate {
  result: HopResult;
  subnet_id: string;
}
export interface PartialRange {
  action: NaclAction;
  cidr: string;
  rule_number?: number | null;
}
export interface HopSegment {
  /**
   * @minItems 2
   * @maxItems 2
   */
  port_range: [number, number];
  result: HopResult;
}
export interface PathSegment {
  /**
   * @minItems 2
   * @maxItems 2
   */
  port_range: [number, number];
  verdict: HopResult;
}
export interface PathVia {
  action_order?: number | null;
  az?: string | null;
  conditions_summary?: string | null;
  listener?: string | null;
  rule_priority?: number | "default" | null;
  target_group?: string | null;
}
/**
 * Managed prefix list referenced by an SG rule or route (docs/QUESTIONS.md Q-010).
 *
 * `entries` is null when GetManagedPrefixListEntries failed (analysis treats it as unknown).
 */
export interface PrefixList {
  address_family: string | null;
  entries: string[] | null;
  id: string;
  name: string | null;
  owner_id: string | null;
  region: string;
}
export interface Relationship {
  category: RelationshipCategory;
  certainty: Certainty;
  /**
   * @minItems 1
   */
  evidence: [Evidence, ...Evidence[]];
  id: string;
  kind: RelationshipKind;
  properties?: {
    [k: string]: unknown;
  };
  source: string;
  target: string;
}
export interface Unresolved {
  candidates?: string[];
  detail?: string | null;
  expected_kind: string;
  id: string;
  reason: UnresolvedReason;
  subject: string;
}
