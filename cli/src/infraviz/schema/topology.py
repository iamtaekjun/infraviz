"""Structural tables from SPEC §4.6 (allowed containment parents) and §4.8 (relationship kinds).

These tables are exported to `schema/topology.json` so the Viewer checks the same rules
(integrity errors 1-3, §4.11) without re-implementing them by hand.
"""

from __future__ import annotations

from infraviz.schema.enums import NodeType as T
from infraviz.schema.enums import RelationshipCategory as C
from infraviz.schema.enums import RelationshipKind as K

# §4.6 — `None` means "no parent" (only `account`).
ALLOWED_PARENTS: dict[T, frozenset[T | None]] = {
    T.ACCOUNT: frozenset({None}),
    T.REGION: frozenset({T.ACCOUNT}),
    T.AWS_MANAGED_NETWORK: frozenset({T.REGION}),
    T.VPC: frozenset({T.REGION}),
    T.AZ: frozenset({T.VPC}),
    T.SUBNET: frozenset({T.AZ}),
    T.INTERNET: frozenset({T.ACCOUNT}),
    T.INTERNET_GATEWAY: frozenset({T.VPC}),
    T.EGRESS_ONLY_INTERNET_GATEWAY: frozenset({T.VPC}),
    T.NAT_GATEWAY: frozenset({T.SUBNET}),
    T.VPC_ENDPOINT: frozenset({T.VPC}),
    T.ROUTE_TABLE: frozenset({T.VPC}),
    T.NETWORK_ACL: frozenset({T.VPC}),
    T.SECURITY_GROUP: frozenset({T.VPC}),
    T.ENI: frozenset({T.SUBNET}),
    T.EC2_INSTANCE: frozenset({T.SUBNET}),
    T.LOAD_BALANCER: frozenset({T.VPC}),
    T.TARGET_GROUP: frozenset({T.VPC, T.REGION}),
    T.RDS_INSTANCE: frozenset({T.SUBNET, T.AZ, T.VPC}),
    T.ECS_CLUSTER: frozenset({T.REGION}),
    T.ECS_SERVICE: frozenset({T.VPC, T.REGION}),
    T.LAMBDA_FUNCTION: frozenset({T.VPC, T.AWS_MANAGED_NETWORK}),
    # `account` only when the bucket region could not be determined (docs/QUESTIONS.md Q-002).
    T.S3_BUCKET: frozenset({T.AWS_MANAGED_NETWORK, T.ACCOUNT}),
    T.EXTERNAL_TARGET: frozenset({T.VPC}),
}


# §4.8 — kind -> (category, allowed source types, allowed target types)
RELATIONSHIP_RULES: dict[K, tuple[C, frozenset[T], frozenset[T]]] = {
    K.ENI_ATTACHED_TO: (C.NETWORK_ATTACHMENT, frozenset({T.ENI}), frozenset({T.EC2_INSTANCE})),
    K.ENI_IN_SUBNET: (C.NETWORK_ATTACHMENT, frozenset({T.ENI}), frozenset({T.SUBNET})),
    K.USES_SECURITY_GROUP: (
        C.NETWORK_ATTACHMENT,
        frozenset({T.ENI, T.LOAD_BALANCER, T.RDS_INSTANCE, T.LAMBDA_FUNCTION, T.ECS_SERVICE}),
        frozenset({T.SECURITY_GROUP}),
    ),
    K.SUBNET_ROUTE_TABLE: (C.NETWORK_ATTACHMENT, frozenset({T.SUBNET}), frozenset({T.ROUTE_TABLE})),
    K.SUBNET_NETWORK_ACL: (C.NETWORK_ATTACHMENT, frozenset({T.SUBNET}), frozenset({T.NETWORK_ACL})),
    K.GATEWAY_ATTACHED_TO_VPC: (
        C.NETWORK_ATTACHMENT,
        frozenset({T.INTERNET_GATEWAY, T.EGRESS_ONLY_INTERNET_GATEWAY}),
        frozenset({T.VPC}),
    ),
    K.LB_IN_SUBNET: (C.NETWORK_ATTACHMENT, frozenset({T.LOAD_BALANCER}), frozenset({T.SUBNET})),
    K.CONFIGURED_IN_SUBNET: (
        C.NETWORK_ATTACHMENT,
        frozenset({T.ECS_SERVICE, T.LAMBDA_FUNCTION}),
        frozenset({T.SUBNET}),
    ),
    K.DB_SUBNET_GROUP_MEMBER: (
        C.NETWORK_ATTACHMENT,
        frozenset({T.RDS_INSTANCE}),
        frozenset({T.SUBNET}),
    ),
    K.ENDPOINT_IN_SUBNET: (
        C.NETWORK_ATTACHMENT,
        frozenset({T.VPC_ENDPOINT}),
        frozenset({T.SUBNET}),
    ),
    K.ROUTE: (
        C.TRAFFIC,
        frozenset({T.ROUTE_TABLE}),
        frozenset(
            {
                T.INTERNET_GATEWAY,
                T.EGRESS_ONLY_INTERNET_GATEWAY,
                T.NAT_GATEWAY,
                T.VPC_ENDPOINT,
                T.ENI,
                T.EC2_INSTANCE,
                T.EXTERNAL_TARGET,
            }
        ),
    ),
    K.LISTENER_FORWARDS: (C.TRAFFIC, frozenset({T.LOAD_BALANCER}), frozenset({T.TARGET_GROUP})),
    K.TARGETS: (
        C.TRAFFIC,
        frozenset({T.TARGET_GROUP}),
        frozenset({T.EC2_INSTANCE, T.ENI, T.LAMBDA_FUNCTION, T.LOAD_BALANCER, T.EXTERNAL_TARGET}),
    ),
    K.SERVICE_REGISTERS: (C.TRAFFIC, frozenset({T.ECS_SERVICE}), frozenset({T.TARGET_GROUP})),
}


def export_topology() -> dict[str, object]:
    """JSON-serializable form, sorted for deterministic output."""
    return {
        "allowed_parents": {
            t.value: sorted(p.value if p is not None else "" for p in parents)
            for t, parents in sorted(ALLOWED_PARENTS.items())
        },
        "relationship_rules": {
            k.value: {
                "category": cat.value,
                "source_types": sorted(s.value for s in src),
                "target_types": sorted(t.value for t in tgt),
            }
            for k, (cat, src, tgt) in sorted(RELATIONSHIP_RULES.items())
        },
    }
