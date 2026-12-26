"""Fields that change without anyone changing the infrastructure (SPEC §8.8).

They are left out of the default diff and listed separately ("include volatile changes").
Collection timing (`collected_at`, operation durations) is never compared at all.
"""

from __future__ import annotations

from typing import Any

# node type -> property paths; "[]" marks a list whose items are compared element-wise
VOLATILE_PROPERTIES: dict[str, tuple[str, ...]] = {
    "target_group": ("targets[].health_state",),
    "ecs_service": ("running_count", "running_task_eni_ids"),
}


def split_volatile(node_type: str, props: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (stable, volatile) views of a properties dict."""
    stable = dict(props)
    volatile: dict[str, Any] = {}
    for path in VOLATILE_PROPERTIES.get(node_type, ()):
        if "[]." in path:
            key, sub = path.split("[].", 1)
            items = stable.get(key)
            if isinstance(items, list):
                volatile[path] = [i.get(sub) if isinstance(i, dict) else None for i in items]
                stable[key] = [
                    {k: v for k, v in i.items() if k != sub} if isinstance(i, dict) else i
                    for i in items
                ]
        elif path in stable:
            volatile[path] = stable.pop(path)
    return stable, volatile
