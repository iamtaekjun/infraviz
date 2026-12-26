"""STS identity (SPEC §5.1). GetCallerIdentity needs no IAM permission."""

from __future__ import annotations

from infraviz.collectors.base import CallFailed, CollectContext
from infraviz.schema.enums import ErrorClass

SERVICE = "sts"

FIELDS_USED: dict[str, list[str]] = {"GetCallerIdentity": ["Account", "Arn"]}


def caller_identity(ctx: CollectContext, region: str) -> tuple[str, str] | CallFailed:
    """Returns (account_id, partition)."""
    client = ctx.session.client(SERVICE, region)
    resp = ctx.call(SERVICE, None, "GetCallerIdentity", lambda: client.get_caller_identity())
    if isinstance(resp, CallFailed):
        return resp
    if not isinstance(resp, dict):
        return CallFailed(ErrorClass.UNKNOWN, None)
    return str(resp["Account"]), str(resp["Arn"]).split(":")[1]
