"""S3 rules S3-001, S3-002 (SPEC §7.9). Effective BPA = account OR bucket, per flag (V-017)."""

from __future__ import annotations

from typing import Any

from infraviz.analyze.confidence import ConfidenceInput
from infraviz.analyze.context import AnalysisContext
from infraviz.analyze.rules.base import LIMIT_POLICY, Draft, RuleSpec
from infraviz.schema.enums import Category as C
from infraviz.schema.enums import DecisionBasis, NodeType, Severity
from infraviz.schema.enums import ExposureType as X
from infraviz.schema.models import BpaFlags

FLAGS = (
    "block_public_acls",
    "ignore_public_acls",
    "block_public_policy",
    "restrict_public_buckets",
)
S3_OPS = (
    ("s3", "ListBuckets"),
    ("s3control", "GetPublicAccessBlock"),
    ("s3", "GetPublicAccessBlock"),
    ("s3", "GetBucketPolicyStatus"),
    ("s3", "GetBucketAcl"),
)


def _flag(value: Any, name: str) -> bool | None:
    """True / False, or None when not collected. None value (no BPA configured) = all off."""
    if value == "not_collected":
        return None
    if value is None:
        return False
    assert isinstance(value, BpaFlags)
    return bool(getattr(value, name))


def effective(account: Any, bucket: Any, name: str) -> bool | None:
    a, b = _flag(account, name), _flag(bucket, name)
    if a is True or b is True:
        return True
    if a is None or b is None:
        return None
    return False


def _account_bpa(ctx: AnalysisContext) -> Any:
    acct = next((n for n in ctx.nodes.values() if n.type == NodeType.ACCOUNT), None)
    return acct.properties.bpa_account if acct else "not_collected"


def _buckets(ctx: AnalysisContext) -> list[Any]:
    return sorted(
        (n for n in ctx.nodes.values() if n.type == NodeType.S3_BUCKET), key=lambda n: n.id
    )


class S3001:
    spec = RuleSpec(
        "S3-001",
        1,
        "S3 Block Public Access is not fully on",
        S3_OPS,
        (NodeType.S3_BUCKET,),
        (),
        ((C.CONFIGURATION_RISK, X.NONE),),
        ("V-017",),
    )

    def evaluate(self, ctx: AnalysisContext) -> list[Draft]:
        out = []
        account = _account_bpa(ctx)
        for b in _buckets(ctx):
            off = [f for f in FLAGS if effective(account, b.properties.bpa_bucket, f) is False]
            if not off:
                continue
            out.append(
                Draft(
                    C.CONFIGURATION_RISK,
                    X.NONE,
                    Severity.LOW,
                    [b.id],
                    f"Bucket {b.name} does not have every Block Public Access setting on",
                    DecisionBasis.SINGLE_SETTING,
                    b.region,
                    description="Off (account and bucket combined): " + ", ".join(off),
                )
            )
        return out


class S3002:
    spec = RuleSpec(
        "S3-002",
        1,
        "S3 bucket is public through its policy or ACL",
        S3_OPS,
        (NodeType.S3_BUCKET,),
        (),
        (
            (C.CONFIGURATION_EXPOSURE, X.RESOURCE_POLICY_PUBLIC),
            (C.POTENTIAL_EXPOSURE, X.RESOURCE_POLICY_PUBLIC),
        ),
        ("V-017",),
    )

    def evaluate(self, ctx: AnalysisContext) -> list[Draft]:
        out = []
        account = _account_bpa(ctx)
        for b in _buckets(ctx):
            props = b.properties
            restrict = effective(account, props.bpa_bucket, "restrict_public_buckets")
            ignore_acls = effective(account, props.bpa_bucket, "ignore_public_acls")
            # Policy: AWS's own PolicyStatus, never our reading of the policy text (§7.9).
            if restrict is not True:
                if props.policy_is_public is True and restrict is False:
                    out.append(
                        self._draft(
                            b,
                            C.CONFIGURATION_EXPOSURE,
                            DecisionBasis.POLICY_STATUS_PUBLIC,
                            "bucket policy is public",
                        )
                    )
                elif props.policy_is_public is True:  # RestrictPublicBuckets unknown
                    out.append(
                        self._draft(
                            b,
                            C.POTENTIAL_EXPOSURE,
                            DecisionBasis.POLICY_STATUS_PUBLIC,
                            "bucket policy is public",
                            ["effective RestrictPublicBuckets not collected"],
                        )
                    )
                elif props.policy_is_public is None:  # GetBucketPolicyStatus failed
                    out.append(
                        self._draft(
                            b,
                            C.POTENTIAL_EXPOSURE,
                            DecisionBasis.POLICY_STATUS_PUBLIC,
                            "bucket policy status could not be read",
                            ["bucket policy status not collected"],
                        )
                    )
            if props.acl_public_grants and ignore_acls is not True:
                category = (
                    C.CONFIGURATION_EXPOSURE if ignore_acls is False else C.POTENTIAL_EXPOSURE
                )
                missing = (
                    [] if ignore_acls is False else ["effective IgnorePublicAcls not collected"]
                )
                grants = ", ".join(f"{g.grantee} {g.permission}" for g in props.acl_public_grants)
                out.append(
                    self._draft(
                        b,
                        category,
                        DecisionBasis.ACL_PUBLIC_GRANT,
                        f"bucket ACL grants {grants}",
                        missing,
                    )
                )
        return out

    @staticmethod
    def _draft(
        b: Any, category: C, basis: DecisionBasis, what: str, missing: list[str] | None = None
    ) -> Draft:
        severity = Severity.HIGH if category == C.CONFIGURATION_EXPOSURE else Severity.MEDIUM
        title = (
            f"Bucket {b.name} is public: {what}"
            if category == C.CONFIGURATION_EXPOSURE
            else f"Bucket {b.name} may be public: {what}"
        )
        missing = missing or []
        return Draft(
            category,
            X.RESOURCE_POLICY_PUBLIC,
            severity,
            [b.id],
            title,
            basis,
            b.region,
            missing_data=missing,
            limitations=[LIMIT_POLICY],
            decisive_hops=[basis.value],
            confidence=ConfidenceInput(unknown_hops=len(missing)),
        )
