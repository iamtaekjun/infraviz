"""S3 and S3 Control collector (SPEC §5.1, §5.3).

Bucket region: paginated ListBuckets `BucketRegion` first, GetBucketLocation only as fallback.
Buckets whose region cannot be determined get no bucket-level calls (`skipped`).
"""

from __future__ import annotations

import re
from typing import Any

from infraviz.collectors.base import CallFailed, CollectContext
from infraviz.raw import NOT_CONFIGURED
from infraviz.schema.enums import CollectionStatus, ErrorClass

SERVICE = "s3"
BUCKET_OPS = ("GetPublicAccessBlock", "GetBucketPolicyStatus", "GetBucketAcl", "GetBucketTagging")
REGION_RE = re.compile(r"^[a-z]{2}(-[a-z]+)+-\d$")

FIELDS_USED: dict[str, list[str]] = {
    "ListBuckets": ["Buckets[].Name", "Buckets[].BucketRegion"],
    "GetBucketLocation": ["LocationConstraint"],
    "GetPublicAccessBlock": [
        "PublicAccessBlockConfiguration.BlockPublicAcls",
        "PublicAccessBlockConfiguration.IgnorePublicAcls",
        "PublicAccessBlockConfiguration.BlockPublicPolicy",
        "PublicAccessBlockConfiguration.RestrictPublicBuckets",
    ],
    "GetBucketPolicyStatus": ["PolicyStatus.IsPublic"],
    "GetBucketAcl": ["Grants[].Grantee.URI", "Grants[].Grantee.Type", "Grants[].Permission"],
    "GetBucketTagging": ["TagSet[].Key", "TagSet[].Value"],
}

S3CONTROL_FIELDS_USED: dict[str, list[str]] = {
    "GetPublicAccessBlock": [
        "PublicAccessBlockConfiguration.BlockPublicAcls",
        "PublicAccessBlockConfiguration.IgnorePublicAcls",
        "PublicAccessBlockConfiguration.BlockPublicPolicy",
        "PublicAccessBlockConfiguration.RestrictPublicBuckets",
    ],
}


def normalize_location(constraint: Any) -> str | None:
    """GetBucketLocation LocationConstraint -> region code (V-006). None = unsupported value."""
    if constraint in (None, ""):
        return "us-east-1"
    if constraint == "EU":
        return "eu-west-1"
    if isinstance(constraint, str) and REGION_RE.match(constraint):
        return constraint
    return None


def resolve_bucket_region(
    ctx: CollectContext, client: Any, bucket: dict[str, Any]
) -> tuple[str | None, str | None]:
    """Returns (region, unresolved_reason). reason is None when the region is known."""
    # VERIFY: V-005 — BucketRegion is present in paginated ListBuckets responses.
    region = bucket.get("BucketRegion")
    if region:
        return region, None
    name = bucket["Name"]
    resp = ctx.call(
        SERVICE, None, "GetBucketLocation", lambda: client.get_bucket_location(Bucket=name)
    )
    if isinstance(resp, CallFailed):
        reason = (
            "permission_denied" if resp.error_class == ErrorClass.PERMISSION else "not_collected"
        )
        return None, reason
    if not isinstance(resp, dict):
        return None, "not_collected"
    resolved = normalize_location(resp.get("LocationConstraint"))
    return (resolved, None) if resolved else (None, "unsupported")


def collect(ctx: CollectContext, home_region: str, scan_regions: list[str]) -> None:
    client = ctx.session.client(SERVICE, home_region)
    buckets, status = ctx.paginate(
        SERVICE,
        None,
        "ListBuckets",
        client.get_paginator("list_buckets"),
        "Buckets",
        PaginationConfig={"PageSize": 1000},
    )
    records: list[dict[str, Any]] = []
    ctx.raw.global_["s3:buckets"] = records
    ctx.raw.global_["s3:list_status"] = status

    out_of_scope: dict[str, int] = {}
    regional_clients: dict[str, Any] = {}
    unknown_region = 0
    for bucket in buckets:
        region, reason = resolve_bucket_region(ctx, client, bucket)
        if region is not None and region not in scan_regions:
            out_of_scope[region] = out_of_scope.get(region, 0) + 1
            continue
        rec: dict[str, Any] = {
            "Name": bucket["Name"],
            "region": region,
            "region_unresolved": reason,
            "pab": None,
            "policy_status": None,
            "acl": None,
            "tags": None,
        }
        records.append(rec)
        if region is None:
            unknown_region += 1
            continue
        if region not in regional_clients:
            regional_clients[region] = ctx.session.client(SERVICE, region)
        _collect_bucket(ctx, regional_clients[region], region, rec)

    # Only takes effect when the fallback was never needed (mark() ignores called operations).
    ctx.mark(SERVICE, None, "GetBucketLocation", CollectionStatus.NOT_APPLICABLE)
    for region, count in sorted(out_of_scope.items()):
        for op in BUCKET_OPS:
            ctx.mark(
                SERVICE,
                region,
                op,
                CollectionStatus.SKIPPED,
                detail=f"{count} bucket(s) outside --regions",
            )
    if unknown_region:
        for op in BUCKET_OPS:
            ctx.mark(
                SERVICE,
                None,
                op,
                CollectionStatus.SKIPPED,
                detail=f"{unknown_region} bucket(s) with unknown region",
            )
    if not records and not out_of_scope:
        for op in BUCKET_OPS:
            for region in scan_regions:
                ctx.mark(SERVICE, region, op, CollectionStatus.NOT_APPLICABLE)


def _collect_bucket(ctx: CollectContext, client: Any, region: str, rec: dict[str, Any]) -> None:
    name = rec["Name"]
    pab = ctx.call(
        SERVICE,
        region,
        "GetPublicAccessBlock",
        lambda: client.get_public_access_block(Bucket=name),
        not_configured_ok=True,
    )
    rec["pab"] = (
        pab
        if pab is NOT_CONFIGURED
        else (pab.get("PublicAccessBlockConfiguration") if isinstance(pab, dict) else None)
    )
    ps = ctx.call(
        SERVICE,
        region,
        "GetBucketPolicyStatus",
        lambda: client.get_bucket_policy_status(Bucket=name),
        not_configured_ok=True,
    )
    rec["policy_status"] = (
        ps if ps is NOT_CONFIGURED else (ps.get("PolicyStatus") if isinstance(ps, dict) else None)
    )
    acl = ctx.call(SERVICE, region, "GetBucketAcl", lambda: client.get_bucket_acl(Bucket=name))
    rec["acl"] = acl if isinstance(acl, dict) else None
    tags = ctx.call(
        SERVICE,
        region,
        "GetBucketTagging",
        lambda: client.get_bucket_tagging(Bucket=name),
        not_configured_ok=True,
    )
    rec["tags"] = (
        tags
        if tags is NOT_CONFIGURED
        else (
            {t["Key"]: t.get("Value", "") for t in tags.get("TagSet", [])}
            if isinstance(tags, dict)
            else None
        )
    )


def collect_account_bpa(ctx: CollectContext, home_region: str, account_id: str) -> None:
    client = ctx.session.client("s3control", home_region)
    resp = ctx.call(
        "s3control",
        None,
        "GetPublicAccessBlock",
        lambda: client.get_public_access_block(AccountId=account_id),
        not_configured_ok=True,
    )
    ctx.raw.global_["s3control:GetPublicAccessBlock"] = (
        resp
        if resp is NOT_CONFIGURED
        else resp.get("PublicAccessBlockConfiguration")
        if isinstance(resp, dict)
        else None
    )
