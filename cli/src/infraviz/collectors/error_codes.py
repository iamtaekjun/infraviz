"""Error code -> error_class table (SPEC §4.9). Codes are data; each group carries its VERIFY id.

Unknown codes map to `unknown` and never stop the scan.
"""

from __future__ import annotations

from infraviz.schema.enums import ErrorClass

PERMISSION_CODES = frozenset(
    {"AccessDenied", "AccessDeniedException", "UnauthorizedOperation", "AuthorizationError"}
)
THROTTLING_CODES = frozenset(
    {"Throttling", "ThrottlingException", "RequestLimitExceeded", "TooManyRequestsException"}
)
# VERIFY: V-015 — code returned for an opt-in region that is not enabled.
REGION_DISABLED_CODES = frozenset({"OptInRequired"})
SERVICE_CODES = frozenset(
    {"InternalError", "InternalFailure", "ServiceUnavailable", "Unavailable", "ServerException"}
)
CLIENT_CODES = frozenset(
    {
        "ValidationError",
        "ValidationException",
        "InvalidParameterValue",
        "InvalidParameterCombination",
        "InvalidParameterException",
        "MissingParameter",
    }
)

# VERIFY: V-008 — S3 "configuration does not exist" codes. Not failures: "not configured".
NOT_CONFIGURED_CODES = frozenset(
    {"NoSuchPublicAccessBlockConfiguration", "NoSuchBucketPolicy", "NoSuchTagSet"}
)


def classify_code(code: str | None, http_status: int | None = None) -> ErrorClass:
    if code in PERMISSION_CODES:
        return ErrorClass.PERMISSION
    if code in THROTTLING_CODES:
        return ErrorClass.THROTTLING
    if code in REGION_DISABLED_CODES:
        return ErrorClass.REGION_DISABLED
    if code in SERVICE_CODES or (http_status is not None and http_status >= 500):
        return ErrorClass.SERVICE
    if code in CLIENT_CODES:
        return ErrorClass.CLIENT
    return ErrorClass.UNKNOWN
