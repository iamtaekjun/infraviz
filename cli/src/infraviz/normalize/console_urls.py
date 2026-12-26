"""AWS console URL templates (SPEC §6.9). One place for every template.

# VERIFY: V-016 — templates are unverified, so they are disabled (conservative default: null).
"""

from __future__ import annotations

ENABLED = False

TEMPLATES: dict[str, str] = {
    "ec2_instance": "https://{region}.console.aws.amazon.com/ec2/home?region={region}"
    "#InstanceDetails:instanceId={short_id}",
    "vpc": "https://{region}.console.aws.amazon.com/vpcconsole/home?region={region}"
    "#VpcDetails:VpcId={short_id}",
}


def console_url(node_type: str, region: str | None, short_id: str) -> str | None:
    template = TEMPLATES.get(node_type)
    if not ENABLED or template is None or region is None:
        return None
    return template.format(region=region, short_id=short_id)
