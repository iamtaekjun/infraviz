// Synthetic snapshot for viewer performance checks (SPEC §11 Phase 1b DoD: 300 nodes).
// Shape follows the schema types so drift is a compile error.
import type { Relationship, Snapshot } from "../src/types/snapshot";

const ACC = "123456789012";
const R = "ap-northeast-2";
const T = "2026-11-18T09:00:00Z";
const ev = (operation: string, field_path: string) => [
  {
    type: "api_field" as const,
    operation,
    field_path,
    region: R,
    collected_at: T,
  },
];

/** vpcs × 3 AZ × 2 subnets, `perSubnet` instances each, one IGW and one ALB per VPC. */
export function synthetic(vpcs = 3, perSubnet = 15): Snapshot {
  const nodes: NonNullable<Snapshot["nodes"]> = [];
  const relationships: Relationship[] = [];
  const account = `synthetic:account:${ACC}`;
  const region = `synthetic:region:${R}`;
  const base = {
    account_id: ACC,
    tags: {},
    source_operations: [],
    console_url: null,
    out_of_scope: false,
  };
  nodes.push({
    ...base,
    id: account,
    type: "account",
    name: ACC,
    region: null,
    properties: { bpa_account: null },
    containment: { parent: null, certainty: "confirmed", evidence: [] },
  });
  nodes.push({
    ...base,
    id: region,
    type: "region",
    name: R,
    region: R,
    properties: {},
    containment: { parent: account, certainty: "confirmed", evidence: [] },
  });
  for (let v = 0; v < vpcs; v++) {
    const vpcId = `vpc-${v}`;
    const vpc = `arn:aws:ec2:${R}:${ACC}:vpc/${vpcId}`;
    nodes.push({
      ...base,
      id: vpc,
      type: "vpc",
      name: `vpc-${v}`,
      region: R,
      properties: {
        cidr_ipv4_blocks: [`10.${v}.0.0/16`],
        cidr_ipv6_blocks: [],
        is_default: false,
      },
      containment: {
        parent: region,
        certainty: "confirmed",
        evidence: ev("ec2:DescribeVpcs", "Vpcs[].VpcId"),
      },
    });
    const igw = `arn:aws:ec2:${R}:${ACC}:internet-gateway/igw-${v}`;
    nodes.push({
      ...base,
      id: igw,
      type: "internet_gateway",
      name: `igw-${v}`,
      region: R,
      properties: { vpc_id: vpcId },
      containment: {
        parent: vpc,
        certainty: "confirmed",
        evidence: ev(
          "ec2:DescribeInternetGateways",
          "InternetGateways[].Attachments[].VpcId",
        ),
      },
    });
    const lb = `arn:aws:elasticloadbalancing:${R}:${ACC}:loadbalancer/app/alb-${v}/1`;
    const tg = `arn:aws:elasticloadbalancing:${R}:${ACC}:targetgroup/tg-${v}/1`;
    nodes.push({
      ...base,
      id: lb,
      type: "load_balancer",
      name: `alb-${v}`,
      region: R,
      properties: {
        lb_type: "application",
        scheme: "internet-facing",
        ip_address_type: "ipv4",
        dns_name: null,
        security_group_ids: [],
        sg_enforced: false,
        az_mappings: [],
        listeners: [],
        rules_collected: true,
      },
      containment: {
        parent: vpc,
        certainty: "confirmed",
        evidence: ev("elbv2:DescribeLoadBalancers", "LoadBalancers[].VpcId"),
      },
    });
    const targets: {
      id: string;
      port: number;
      az: string;
      health_state: string;
    }[] = [];
    for (const az of ["a", "b", "c"]) {
      const azNode = `synthetic:az:${R}:${R}${az}:${vpcId}`;
      nodes.push({
        ...base,
        id: azNode,
        type: "az",
        name: `${R}${az}`,
        region: R,
        properties: { az: `${R}${az}`, vpc_id: vpcId },
        containment: {
          parent: vpc,
          certainty: "confirmed",
          evidence: ev("ec2:DescribeSubnets", "Subnets[].AvailabilityZone"),
        },
      });
      for (let s = 0; s < 2; s++) {
        const sid = `subnet-${v}${az}${s}`;
        const subnet = `arn:aws:ec2:${R}:${ACC}:subnet/${sid}`;
        nodes.push({
          ...base,
          id: subnet,
          type: "subnet",
          name: sid,
          region: R,
          properties: {
            cidr_ipv4: `10.${v}.${az.charCodeAt(0) * 2 + s}.0/24`,
            cidr_ipv6: [],
            az: `${R}${az}`,
            map_public_ip_on_launch: false,
            assign_ipv6_on_creation: false,
            ipv6_native: false,
            routing_summary: null,
          },
          containment: {
            parent: azNode,
            certainty: "confirmed",
            evidence: ev("ec2:DescribeSubnets", "Subnets[].AvailabilityZone"),
          },
        });
        for (let i = 0; i < perSubnet; i++) {
          const iid = `i-${v}${az}${s}${String(i).padStart(2, "0")}`;
          const inst = `arn:aws:ec2:${R}:${ACC}:instance/${iid}`;
          nodes.push({
            ...base,
            id: inst,
            type: "ec2_instance",
            name: iid,
            region: R,
            properties: {
              instance_type: "t3.micro",
              state: "running",
              primary_eni_id: null,
              eni_ids: [],
              iam_instance_profile_arn: null,
            },
            containment: {
              parent: subnet,
              certainty: "confirmed",
              evidence: ev(
                "ec2:DescribeInstances",
                "Reservations[].Instances[].SubnetId",
              ),
            },
          });
          if (i < 2) {
            targets.push({
              id: iid,
              port: 80,
              az: `${R}${az}`,
              health_state: "healthy",
            });
            relationships.push({
              id: `rel:traffic:targets:${tg}:${inst}:80`,
              category: "traffic",
              kind: "targets",
              source: tg,
              target: inst,
              certainty: "confirmed",
              evidence: ev(
                "elbv2:DescribeTargetHealth",
                "TargetHealthDescriptions[].Target.Id",
              ),
            });
          }
        }
      }
    }
    nodes.push({
      ...base,
      id: tg,
      type: "target_group",
      name: `tg-${v}`,
      region: R,
      properties: {
        target_type: "instance",
        protocol: "HTTP",
        port: 80,
        vpc_id: vpcId,
        health_check: null,
        targets,
      },
      containment: {
        parent: vpc,
        certainty: "confirmed",
        evidence: ev("elbv2:DescribeTargetGroups", "TargetGroups[].VpcId"),
      },
    });
    relationships.push({
      id: `rel:traffic:listener_forwards:${lb}:${tg}:80:default:1`,
      category: "traffic",
      kind: "listener_forwards",
      source: lb,
      target: tg,
      certainty: "confirmed",
      evidence: ev(
        "elbv2:DescribeListeners",
        "Listeners[].DefaultActions[].TargetGroupArn",
      ),
    });
  }
  return {
    schema_version: "2.0",
    metadata: {
      tool_version: "synthetic",
      generated_at: T,
      account_id: ACC,
      partition: "aws",
      redaction: { level: "none", salt_fingerprint: null, notes: [] },
      sdk: null,
      scope: {
        pre_collection: { regions: [R], services: [] },
        default_view: { vpc_ids: [], tags: {} },
        trimmed: false,
      },
    },
    collection: { operations: [], summary: [] },
    nodes,
    relationships,
    unresolved: [],
    prefix_lists: [],
    paths: [],
    findings: [],
    analysis_coverage: [],
  };
}
