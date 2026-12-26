// Rendering policy (SPEC §8.3, defaults from §4.6). Independent of the data model:
// changing what is drawn never changes what is in the snapshot.
import type { NodeType } from "../types/snapshot";

export type Visibility = "shown" | "hidden" | "collapsed_into_edge";

export interface TypePolicy {
  visibility: Visibility;
  container: boolean;
  label: string; // human name of the resource type
  small?: boolean;
}

export const POLICY: Record<NodeType, TypePolicy> = {
  account: { visibility: "shown", container: true, label: "Account" },
  region: { visibility: "shown", container: true, label: "Region" },
  aws_managed_network: {
    visibility: "shown",
    container: true,
    label: "Outside VPC",
  },
  vpc: { visibility: "shown", container: true, label: "VPC" },
  az: { visibility: "shown", container: true, label: "Availability Zone" },
  subnet: { visibility: "shown", container: true, label: "Subnet" },
  internet: { visibility: "hidden", container: false, label: "Internet" },
  internet_gateway: {
    visibility: "shown",
    container: false,
    label: "Internet gateway",
  },
  egress_only_internet_gateway: {
    visibility: "shown",
    container: false,
    label: "Egress-only gateway",
  },
  nat_gateway: { visibility: "shown", container: false, label: "NAT gateway" },
  vpc_endpoint: {
    visibility: "shown",
    container: false,
    label: "VPC endpoint",
  },
  route_table: { visibility: "hidden", container: false, label: "Route table" },
  network_acl: { visibility: "hidden", container: false, label: "Network ACL" },
  security_group: {
    visibility: "hidden",
    container: false,
    label: "Security group",
  },
  eni: { visibility: "hidden", container: false, label: "Network interface" },
  ec2_instance: {
    visibility: "shown",
    container: false,
    label: "EC2 instance",
  },
  load_balancer: {
    visibility: "shown",
    container: false,
    label: "Load balancer",
  },
  target_group: {
    visibility: "collapsed_into_edge",
    container: false,
    label: "Target group",
  },
  rds_instance: {
    visibility: "shown",
    container: false,
    label: "RDS instance",
  },
  ecs_cluster: { visibility: "hidden", container: false, label: "ECS cluster" },
  ecs_service: { visibility: "shown", container: false, label: "ECS service" },
  lambda_function: {
    visibility: "shown",
    container: false,
    label: "Lambda function",
  },
  s3_bucket: { visibility: "shown", container: false, label: "S3 bucket" },
  external_target: {
    visibility: "shown",
    container: false,
    label: "Outside this scan",
    small: true,
  },
};

/** A type added in a newer MINOR schema than this Viewer knows (SPEC §13-22): drawn, marked unknown. */
const UNKNOWN_POLICY: Omit<TypePolicy, "label"> = {
  visibility: "shown",
  container: false,
};

export const isKnownType = (type: string): type is NodeType => type in POLICY;

/** Type name in the UI language. Unknown types from a newer CLI keep their raw name. */
export function typeLabel(
  type: string,
  t: (source: string, vars?: Record<string, string>) => string,
): string {
  return isKnownType(type)
    ? t(POLICY[type].label)
    : t("Unknown type ({type})", { type });
}

export function policyOf(type: string): TypePolicy {
  return isKnownType(type)
    ? POLICY[type]
    : { ...UNKNOWN_POLICY, label: `Unknown type (${type})` };
}

/** Container depth decides line weight on the canvas (site-plan convention). */
export const CONTAINER_DEPTH: Partial<Record<NodeType, number>> = {
  account: 0,
  region: 1,
  aws_managed_network: 2,
  vpc: 2,
  az: 3,
  subnet: 4,
};

/** Above this many drawable nodes the Viewer asks for a scope instead of laying out (SPEC §10.5). */
export const AUTO_LAYOUT_LIMIT = 1000;
