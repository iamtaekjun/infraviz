import type { CollectionStatus, ErrorClass } from "../types/snapshot";

export const STATUS_LABEL: Record<CollectionStatus, string> = {
  success: "Collected",
  partial: "Partly collected",
  failed: "Failed",
  skipped: "Skipped",
  not_applicable: "Nothing to collect",
};

// SPEC §11 Phase 1b DoD: permission, network and region problems must read differently.
export const ERROR_CLASS_LABEL: Record<ErrorClass, string> = {
  permission: "Permission denied",
  throttling: "Throttled by AWS",
  network: "Network error",
  region_disabled: "Region disabled",
  service: "AWS service error",
  client: "Request rejected",
  unknown: "Unknown error",
};

export const ERROR_CLASS_HELP: Record<ErrorClass, string> = {
  permission: "Add the IAM action below to the scanning role, then scan again.",
  throttling: "AWS slowed the requests down. Scanning again usually succeeds.",
  network:
    "The request did not reach AWS. Check connectivity and scan again. This is not a permission problem.",
  region_disabled:
    "This region is not enabled for the account. Enable it in the account settings to scan it.",
  service: "AWS returned a server error. Scanning again usually succeeds.",
  client:
    "AWS rejected the request. This may be a bug in infraviz; please report it.",
  unknown:
    "The error code is not in infraviz's table. The code is shown as AWS returned it.",
};
