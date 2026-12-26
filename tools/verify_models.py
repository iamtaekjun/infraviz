"""Check ALLOWLIST against the installed botocore service models (SPEC §5.5, L2).

Checks:
  1. every (service, Operation) in ALLOWLIST exists in the botocore model
  2. operations that collectors paginate have a paginator definition
  3. every FIELDS_USED path declared by a collector exists in the operation's output shape
"""

from __future__ import annotations

import importlib
import sys

import boto3
import botocore
import botocore.session

from infraviz.allowlist import ALLOWLIST

# Operations collectors call through get_paginator (SPEC §5.1: use a paginator whenever one exists).
PAGINATED: frozenset[tuple[str, str]] = frozenset(
    {
        ("ec2", "DescribeVpcs"),
        ("ec2", "DescribeSubnets"),
        ("ec2", "DescribeInternetGateways"),
        ("ec2", "DescribeEgressOnlyInternetGateways"),
        ("ec2", "DescribeNatGateways"),
        ("ec2", "DescribeRouteTables"),
        ("ec2", "DescribeNetworkAcls"),
        ("ec2", "DescribeSecurityGroups"),
        ("ec2", "DescribeNetworkInterfaces"),
        ("ec2", "DescribeInstances"),
        ("ec2", "DescribeVpcEndpoints"),
        ("ec2", "DescribeManagedPrefixLists"),
        ("ec2", "GetManagedPrefixListEntries"),
        ("elbv2", "DescribeLoadBalancers"),
        ("elbv2", "DescribeListeners"),
        ("elbv2", "DescribeRules"),
        ("elbv2", "DescribeTargetGroups"),
        ("rds", "DescribeDBInstances"),
        ("ecs", "ListClusters"),
        ("ecs", "ListServices"),
        ("ecs", "ListTasks"),
        ("lambda", "ListFunctions"),
        ("s3", "ListBuckets"),
    }
)


# collector module -> {service: FIELDS_USED attribute}
FIELD_TABLES: dict[str, dict[str, str]] = {
    "ec2": {"ec2": "FIELDS_USED"},
    "elbv2": {"elbv2": "FIELDS_USED"},
    "rds": {"rds": "FIELDS_USED"},
    "ecs": {"ecs": "FIELDS_USED"},
    "lambda_": {"lambda": "FIELDS_USED"},
    "s3": {"s3": "FIELDS_USED", "s3control": "S3CONTROL_FIELDS_USED"},
    "sts": {"sts": "FIELDS_USED"},
}


def _path_exists(shape: object, path: str) -> bool:
    for segment in path.split("."):
        is_list = segment.endswith("[]")
        name = segment.removesuffix("[]")
        members = getattr(shape, "members", None)
        if not members or name not in members:
            return False
        shape = members[name]
        if is_list:
            if shape.type_name != "list":
                return False
            shape = shape.member
    return True


def check_fields() -> list[str]:
    session = botocore.session.get_session()
    errors = []
    for module, tables in FIELD_TABLES.items():
        mod = importlib.import_module(f"infraviz.collectors.{module}")
        for service, attr in tables.items():
            model = session.get_service_model(service)
            for operation, paths in getattr(mod, attr).items():
                output = model.operation_model(operation).output_shape
                for path in paths:
                    if not _path_exists(output, path):
                        errors.append(f"field not in {service}:{operation} output: {path}")
    return errors


def main() -> int:
    session = botocore.session.get_session()
    errors: list[str] = []
    for op in ALLOWLIST:
        model = session.get_service_model(op.service)
        if op.operation not in model.operation_names:
            errors.append(f"missing operation: {op.service}:{op.operation}")
    for service, operation in sorted(PAGINATED):
        try:
            paginators = session.get_paginator_model(service)._paginator_config
        except botocore.exceptions.UnknownServiceError:
            paginators = {}
        if operation not in paginators:
            errors.append(f"missing paginator: {service}:{operation}")
        if not any(a.service == service and a.operation == operation for a in ALLOWLIST):
            errors.append(f"paginated op not in ALLOWLIST: {service}:{operation}")
    errors += check_fields()
    print(f"boto3 {boto3.__version__} / botocore {botocore.__version__}")
    print(f"checked {len(ALLOWLIST)} allowlisted operations, {len(PAGINATED)} paginators")
    for e in errors:
        print(f"error: {e}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
