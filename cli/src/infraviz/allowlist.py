"""Allowed AWS API operations — single source of truth (SPEC §9.1).

Changing this file is a human-approval matter (SPEC §0 rule 4).
The IAM policy (`policy/infraviz-readonly-policy.json`) is generated from it (§9.3).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ScopeStatus = Literal["wildcard_required", "unverified", "verified"]
RegionCondition = Literal["unverified", "verified", "not_supported"]


@dataclass(frozen=True)
class AllowedOperation:
    service: str  # botocore service_name
    operation: str  # botocore Operation name
    iam_action: str | None  # None = no IAM permission needed
    resource_arn_patterns: tuple[str, ...] = ()  # empty = "*" only; {partition} {account} {region}
    resource_scope_status: ScopeStatus = "unverified"
    region_condition: RegionCondition = "unverified"
    verify_ids: tuple[str, ...] = ("V-003",)


def _ec2_describe(op: str) -> AllowedOperation:
    # AWS docs: EC2 Describe* actions do not support resource-level permissions.
    return AllowedOperation("ec2", op, f"ec2:{op}", resource_scope_status="wildcard_required")


def _same(service: str, prefix: str, op: str, *patterns: str) -> AllowedOperation:
    return AllowedOperation(service, op, f"{prefix}:{op}", resource_arn_patterns=patterns)


ALLOWLIST: tuple[AllowedOperation, ...] = (
    AllowedOperation(
        "sts", "GetCallerIdentity", None, resource_scope_status="wildcard_required", verify_ids=()
    ),
    *(
        _ec2_describe(op)
        for op in (
            "DescribeRegions",
            "DescribeVpcs",
            "DescribeSubnets",
            "DescribeInternetGateways",
            "DescribeEgressOnlyInternetGateways",
            "DescribeNatGateways",
            "DescribeRouteTables",
            "DescribeNetworkAcls",
            "DescribeSecurityGroups",
            "DescribeNetworkInterfaces",
            "DescribeInstances",
            "DescribeVpcEndpoints",
            "DescribeManagedPrefixLists",
        )
    ),
    _same(
        "ec2",
        "ec2",
        "GetManagedPrefixListEntries",
        "arn:{partition}:ec2:{region}:{account}:prefix-list/*",
    ),
    *(
        _same("elbv2", "elasticloadbalancing", op)
        for op in (
            "DescribeLoadBalancers",
            "DescribeListeners",
            "DescribeRules",
            "DescribeTargetGroups",
            "DescribeTargetHealth",
            "DescribeTags",
        )
    ),
    _same("rds", "rds", "DescribeDBInstances", "arn:{partition}:rds:{region}:{account}:db:*"),
    _same("ecs", "ecs", "ListClusters"),
    _same("ecs", "ecs", "DescribeClusters", "arn:{partition}:ecs:{region}:{account}:cluster/*"),
    *(
        _same("ecs", "ecs", op)
        for op in ("ListServices", "DescribeServices", "ListTasks", "DescribeTasks")
    ),
    _same("lambda", "lambda", "ListFunctions"),
    _same("lambda", "lambda", "ListTags", "arn:{partition}:lambda:{region}:{account}:function:*"),
    AllowedOperation(
        "s3", "ListBuckets", "s3:ListAllMyBuckets", resource_scope_status="wildcard_required"
    ),
    # botocore operation is GetPublicAccessBlock; its IAM action is s3:GetBucketPublicAccessBlock.
    # SPEC v0.3 §5.1/§9.1 listed the IAM name as the operation (caught by verify_models). V-002.
    AllowedOperation(
        "s3",
        "GetPublicAccessBlock",
        "s3:GetBucketPublicAccessBlock",
        resource_arn_patterns=("arn:{partition}:s3:::*",),
    ),
    *(
        _same("s3", "s3", op, "arn:{partition}:s3:::*")
        for op in (
            "GetBucketLocation",
            "GetBucketPolicyStatus",
            "GetBucketAcl",
            "GetBucketTagging",
        )
    ),
    AllowedOperation("s3control", "GetPublicAccessBlock", "s3:GetAccountPublicAccessBlock"),
)

# Intentionally excluded (SPEC §9.1). Listed so tests can assert they never get allowed.
INTENTIONALLY_EXCLUDED_IAM_ACTIONS: tuple[str, ...] = (
    "secretsmanager:*",
    "ssm:GetParameter*",
    "ec2:DescribeInstanceAttribute",
    "ecs:DescribeTaskDefinition",
    "lambda:GetFunction",
    "lambda:GetFunctionConfiguration",
    "s3:GetBucketPolicy",
    "s3:GetObject",
    "kms:*",
    "s3:ListBucket",  # HeadBucket requirement (V-007)
)

_INDEX: frozenset[tuple[str, str]] = frozenset((a.service, a.operation) for a in ALLOWLIST)


def is_allowed(service: str, operation: str) -> bool:
    return (service, operation) in _INDEX


def iam_action_for(service: str, operation: str) -> str | None:
    for a in ALLOWLIST:
        if a.service == service and a.operation == operation:
            return a.iam_action
    raise KeyError(f"{service}:{operation} is not in ALLOWLIST")
