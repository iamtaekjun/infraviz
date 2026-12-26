// Own glyphs, not AWS Architecture Icons: their terms allow diagrams but say nothing about
// redistribution inside an MIT tool (SPEC §8.10, §13-2). One file maps every node type.
// Colour marks the family; the shape and the type label tell types apart, so colour is
// never the only cue (validated with the dataviz checks: 3 hues, all pairs, both modes).
import type { NodeType } from "../../types/snapshot";
import { isKnownType } from "../policy";

export type Family = "compute" | "data" | "traffic" | "network";

export const FAMILY: Partial<Record<NodeType, Family>> = {
  ec2_instance: "compute",
  ecs_service: "compute",
  ecs_cluster: "compute",
  lambda_function: "compute",
  rds_instance: "data",
  s3_bucket: "data",
  load_balancer: "traffic",
  target_group: "traffic",
  internet_gateway: "traffic",
  egress_only_internet_gateway: "traffic",
  nat_gateway: "traffic",
  vpc_endpoint: "traffic",
  eni: "network",
  security_group: "network",
  route_table: "network",
  network_acl: "network",
  external_target: "network",
};

export const FAMILY_LABEL: Record<Family, string> = {
  compute: "Compute (EC2, ECS, Lambda)",
  data: "Data (RDS, S3)",
  traffic: "Traffic entry (load balancers, gateways, endpoints)",
  network: "Network detail (ENI, security groups, routes)",
};

// Paths on a 28×28 grid, drawn as 1.6px strokes in the glyph ink.
export const SHAPE: Partial<Record<NodeType, string>> = {
  // chip with pins
  ec2_instance:
    "M9 9h10v10H9z M11 6v3 M14 6v3 M17 6v3 M11 19v3 M14 19v3 M17 19v3 M6 11h3 M6 14h3 M6 17h3 M19 11h3 M19 14h3 M19 17h3",
  // stacked containers
  ecs_service: "M7 15h6v6H7z M15 15h6v6h-6z M11 7h6v6h-6z",
  ecs_cluster: "M6 6h16v16H6z M9 14h4v5H9z M15 14h4v5h-4z M12 9h4v4h-4z",
  // lambda
  lambda_function: "M9 7h3l7 14 M12.5 11.5 8 21",
  // database cylinder
  rds_instance:
    "M8 9c0-2.2 12-2.2 12 0v10c0 2.2-12 2.2-12 0z M8 9c0 2.2 12 2.2 12 0 M8 14c0 2.2 12 2.2 12 0",
  // bucket
  s3_bucket:
    "M7 9c0-2 14-2 14 0l-2 11c-.3 1.6-9.7 1.6-10 0z M7 9c0 2 14 2 14 0",
  // one stream fanned out to three
  load_balancer:
    "M5 14h7 M12 14l9-6 M12 14h9 M12 14l9 6 M18 6.5l3 1.5-1.5 3 M18 12.5l3 1.5-3 1.5 M19.5 17l1.5 3-3 1.5",
  // three targets in a bracket
  target_group:
    "M8 7H6v14h2 M20 7h2v14h-2 M14 10.5a1.5 1.5 0 1 0 0 .01 M14 14a1.5 1.5 0 1 0 0 .01 M14 17.5a1.5 1.5 0 1 0 0 .01",
  // globe
  internet_gateway:
    "M14 6a8 8 0 1 0 0 16a8 8 0 1 0 0-16z M6 14h16 M14 6c-3.5 4.5-3.5 11.5 0 16 M14 6c3.5 4.5 3.5 11.5 0 16",
  // globe with an outbound arrow
  egress_only_internet_gateway:
    "M12 8a6 6 0 1 0 0 12a6 6 0 1 0 0-12z M6 14h12 M12 8c-2.5 3.5-2.5 8.5 0 12 M17 11l5-5 M18 6h4v4",
  // many-to-one arrow through a gate
  nat_gateway: "M6 9l6 5-6 5 M12 14h10 M19 11l3 3-3 3 M12 7v14",
  // plug into a ring
  vpc_endpoint:
    "M16 8a6 6 0 1 0 0 12a6 6 0 1 0 0-12z M16 12a2 2 0 1 0 0 4a2 2 0 1 0 0-4z M4 14h6",
  // network card
  eni: "M6 9h16v10H6z M9 19v3 M13 19v3 M17 19v3 M10 12h4v4h-4z",
  // shield
  security_group: "M14 5l8 3v6c0 4.5-3.5 7.5-8 9-4.5-1.5-8-4.5-8-9V8z",
  // signpost
  route_table: "M14 5v18 M14 8h7l2 2-2 2h-7 M14 14H7l-2 2 2 2h7",
  // rule list
  network_acl: "M7 8h14 M7 12h14 M7 16h14 M7 20h9",
  // dashed circle with an arrow out of scope
  external_target: "M14 6a8 8 0 1 0 0 16a8 8 0 1 0 0-16z M11 17l6-6 M13 11h4v4",
};

export function familyOf(type: string): Family | undefined {
  return FAMILY[type as NodeType];
}

export function TypeGlyph({
  type,
  size = 28,
}: {
  type: NodeType;
  size?: number;
}) {
  const shape = SHAPE[type];
  const family = familyOf(type);
  return (
    <svg
      className="glyph"
      data-family={family ?? "unknown"}
      width={size}
      height={size}
      viewBox="0 0 28 28"
      aria-hidden="true"
    >
      <rect className="glyph-tile" x="1" y="1" width="26" height="26" rx="5" />
      {shape ? (
        <path
          className={`glyph-shape${type === "external_target" ? " is-dashed" : ""}`}
          d={shape}
        />
      ) : isKnownType(type) ? null : (
        // A node type from a newer CLI (SPEC §13-23): no glyph to show.
        <text
          x="14"
          y="15"
          dominantBaseline="middle"
          textAnchor="middle"
          fontSize={12}
        >
          ?
        </text>
      )}
    </svg>
  );
}
