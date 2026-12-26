"""after-call sanitize hook (SPEC §9.5).

Runs on the parsed response before any collector sees it. Nothing downstream
(collectors, normalize, logs, --dump-raw) can observe the removed values.
"""

from __future__ import annotations

from typing import Any

ENV_COUNT_FIELD = "_infraviz_env_var_count"

# Secret-bearing keys inside ELBv2 authenticate actions (V-011).
# Removed whether or not AWS actually returns them.
_AUTH_SECRET_KEYS = ("ClientSecret",)


def _sanitize_lambda_functions(parsed: dict[str, Any]) -> None:
    for fn in parsed.get("Functions", []) or []:
        env = fn.get("Environment")
        if not isinstance(env, dict):
            continue
        variables = env.get("Variables")
        # VERIFY: V-013 — shape of Environment in ListFunctions (plain dict vs error field).
        count = len(variables) if isinstance(variables, dict) else None
        fn.pop("Environment", None)
        fn[ENV_COUNT_FIELD] = count


def _sanitize_rds_instances(parsed: dict[str, Any]) -> None:
    for db in parsed.get("DBInstances", []) or []:
        db.pop("MasterUsername", None)


def _strip_auth_secrets(actions: list[dict[str, Any]] | None) -> None:
    for action in actions or []:
        for cfg_key in ("AuthenticateOidcConfig", "AuthenticateCognitoConfig"):
            cfg = action.get(cfg_key)
            if isinstance(cfg, dict):
                for key in _AUTH_SECRET_KEYS:
                    cfg.pop(key, None)


def _sanitize_elbv2_rules(parsed: dict[str, Any]) -> None:
    for rule in parsed.get("Rules", []) or []:
        _strip_auth_secrets(rule.get("Actions"))


def _sanitize_elbv2_listeners(parsed: dict[str, Any]) -> None:
    for listener in parsed.get("Listeners", []) or []:
        _strip_auth_secrets(listener.get("DefaultActions"))


_SANITIZERS = {
    ("lambda", "ListFunctions"): _sanitize_lambda_functions,
    ("rds", "DescribeDBInstances"): _sanitize_rds_instances,
    ("elbv2", "DescribeRules"): _sanitize_elbv2_rules,
    ("elbv2", "DescribeListeners"): _sanitize_elbv2_listeners,
}


def sanitize_response(service: str, operation: str, parsed: dict[str, Any]) -> None:
    """Mutates `parsed` in place."""
    fn = _SANITIZERS.get((service, operation))
    if fn is not None:
        fn(parsed)


def after_call_handler(parsed: dict[str, Any], model: Any, **_: Any) -> None:
    # VERIFY: V-001 — after-call gets the parsed dict; in-place mutation reaches the caller.
    if isinstance(parsed, dict):
        sanitize_response(model.service_model.service_name, model.name, parsed)
