"""Snapshot redaction (SPEC §9.4). Applied after analysis, so it never changes analysis results.

The transform is structural: every field is rewritten according to what it means (account ID,
resource ID, address, DNS name, tag value, ...). Plain substring replacement would also hit
unrelated values that happen to be equal (a tag value "postgres" vs. an engine name).

Pseudonym: prefix + hex(HMAC-SHA256(salt, domain + ":" + original))[:10]. `<h8>` is the first 8.
"""

from __future__ import annotations

import copy
import hashlib
import hmac
import ipaddress
import os
import re
import secrets
import stat
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from infraviz.schema.enums import RedactionLevel

Network = ipaddress.IPv4Network | ipaddress.IPv6Network

SALT_HEADER = "infraviz-salt-v1"
FINGERPRINT_INPUT = b"infraviz:salt-fingerprint:v1"
_LEVELS = [
    RedactionLevel.NONE,
    RedactionLevel.BASIC,
    RedactionLevel.STANDARD,
    RedactionLevel.STRICT,
]

# AWS short-ID prefixes rewritten at strict. Explicit list: a generic "word-word" pattern would
# also match resource names such as "web-alb".
SHORT_PREFIXES = (
    "vpc",
    "subnet",
    "sg",
    "eni",
    "i",
    "igw",
    "eigw",
    "nat",
    "rtb",
    "acl",
    "vpce",
    "pl",
    "tgw",
    "pcx",
    "vgw",
    "cagw",
    "lgw",
    "eipalloc",
    "r",
)
SHORT_RE = re.compile(rf"^({'|'.join(SHORT_PREFIXES)})-[0-9a-zA-Z]+$")
SHORT_IN_TEXT = re.compile(rf"\b(?:{'|'.join(SHORT_PREFIXES)})-[0-9a-zA-Z]+\b")
ACCOUNT_RE = re.compile(r"^\d{12}$")
ACCOUNT_IN_TEXT = re.compile(r"(?<!\d)\d{12}(?!\d)")
ARN_IN_TEXT = re.compile(r"arn:[a-z0-9-]+:[^\s;,()\"']+")
IP_IN_TEXT = re.compile(
    r"(?<![\w.:])(?:\d{1,3}(?:\.\d{1,3}){3}(?:/\d{1,2})?|[0-9a-fA-F:]*:[0-9a-fA-F:]+(?:/\d{1,3})?)(?![\w.:])"
)

# ARN resource segments that are resource-type words, kept at strict.
ARN_TYPE_WORDS = frozenset(
    {
        "vpc",
        "subnet",
        "security-group",
        "network-interface",
        "instance",
        "internet-gateway",
        "egress-only-internet-gateway",
        "natgateway",
        "vpc-endpoint",
        "route-table",
        "network-acl",
        "prefix-list",
        "loadbalancer",
        "targetgroup",
        "listener",
        "listener-rule",
        "app",
        "net",
        "gwy",
        "db",
        "function",
        "cluster",
        "service",
        "task",
        "role",
        "instance-profile",
        "user",
        "root",
        "account",
        "core-network",
    }
)

# Address ranges that are not public. Documentation ranges (RFC 5737/3849) are deliberately
# NOT listed: fixtures use them as stand-ins for public addresses.
_NOT_PUBLIC = [
    ipaddress.ip_network(n)
    for n in (
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "100.64.0.0/10",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "224.0.0.0/4",
        "240.0.0.0/4",
        "0.0.0.0/8",
        "fc00::/7",
        "fe80::/10",
        "::1/128",
        "::/128",
        "ff00::/8",
    )
]
_POOLS_V4 = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
_POOLS_V6 = [ipaddress.ip_network("fd00::/8")]

NAME_PREFIX = {
    "ec2_instance": "ec2",
    "load_balancer": "lb",
    "target_group": "tg",
    "rds_instance": "rds",
    "ecs_service": "ecs-service",
    "ecs_cluster": "ecs-cluster",
    "lambda_function": "lambda",
    "s3_bucket": "s3",
    "vpc": "vpc",
    "subnet": "subnet",
    "eni": "eni",
    "security_group": "sg",
    "route_table": "rt",
    "network_acl": "acl",
    "internet_gateway": "igw",
    "egress_only_internet_gateway": "eigw",
    "nat_gateway": "nat",
    "vpc_endpoint": "vpce",
    "external_target": "ext",
}
KEEP_NAME_TYPES = {"region", "az", "aws_managed_network", "internet"}
STANDARD_KEEP_TAGS = {"Name", "Env"}

IP_KEYS = {
    "cidr_ipv4",
    "cidr_ipv6",
    "cidr_ipv4_blocks",
    "cidr_ipv6_blocks",
    "private_ipv4s",
    "public_ipv4",
    "public_ipv4s",
    "ipv6_addresses",
    "ipv4_prefixes",
    "ipv6_prefixes",
    "cidr_v4",
    "cidr_v6",
    "restricted_sources",
}


class RedactionError(RuntimeError):
    """Redaction cannot be completed safely (exit 2). Never silently falls back."""


class SaltFileError(RuntimeError):
    """Salt file rejected (exit 2)."""


# ----------------------------------------------------------------------------- salt (§9.4)


def new_salt() -> bytes:
    return secrets.token_bytes(32)


def fingerprint(salt: bytes) -> str:
    return hmac.new(salt, FINGERPRINT_INPUT, hashlib.sha256).hexdigest()[:16]


def init_salt_file(path: Path) -> None:
    """Create a salt file. Refuses to overwrite (O_EXCL), mode 0600."""
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise SaltFileError(f"{path} already exists; refusing to overwrite a salt file") from None
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write(f"{SALT_HEADER}\n{new_salt().hex()}\n")


def read_salt_file(path: Path, warn: Callable[[str], None] = lambda _m: None) -> bytes:
    if os.name == "nt":  # pragma: no cover - POSIX checks cannot be done reliably (§13-15)
        warn("salt file permission checks are not supported on Windows; continuing")
    else:
        _check_salt_file(path)
    lines = path.read_text(encoding="ascii").splitlines()
    if len(lines) != 2 or lines[0] != SALT_HEADER or not re.fullmatch(r"[0-9a-f]{64}", lines[1]):
        raise SaltFileError(f"{path} is not an infraviz salt file ({SALT_HEADER} + 64 hex chars)")
    return bytes.fromhex(lines[1])


def _check_salt_file(path: Path) -> None:
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        raise SaltFileError(f"{path} does not exist; create it with `infraviz salt init`") from None
    if stat.S_ISLNK(st.st_mode):
        raise SaltFileError(f"{path} is a symbolic link; use the real file path")
    if st.st_uid != os.getuid():
        raise SaltFileError(f"{path} is owned by another user")
    mode = stat.S_IMODE(st.st_mode)
    if mode not in (0o600, 0o400):
        raise SaltFileError(f"{path} has mode {mode:04o}; run `chmod 600 {path}`")
    parent = os.stat(path.parent)
    if parent.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise SaltFileError(
            f"{path.parent} is writable by group or others; run `chmod go-w {path.parent}`"
        )


def check_diff_compatible(a: dict[str, Any], b: dict[str, Any]) -> None:
    """Two snapshots can be compared only with the same level and salt (§8.8, §9.4)."""
    ra = a.get("metadata", {}).get("redaction", {})
    rb = b.get("metadata", {}).get("redaction", {})
    la, lb = ra.get("level", "none"), rb.get("level", "none")
    fa, fb = ra.get("salt_fingerprint"), rb.get("salt_fingerprint")
    if la != lb or fa != fb:
        raise RedactionError(
            f"snapshots were redacted differently: {la}/{fa} vs {lb}/{fb}; "
            "redact both with the same --redact level and --redact-salt-file"
        )


# ----------------------------------------------------------------------------- addresses


def _within(inner: Network, outer: Network) -> bool:
    """subnet_of across the IPv4/IPv6 union (mypy cannot narrow the pair)."""
    return inner.version == outer.version and inner.subnet_of(outer)  # type: ignore[arg-type]


def is_public(net: Network) -> bool:
    return not any(_within(net, p) for p in _NOT_PUBLIC)


def _parse(value: str) -> tuple[Network, bool] | None:
    try:
        return ipaddress.ip_network(value, strict=False), "/" in value
    except ValueError:
        return None


@dataclass
class _Block:
    vpc: str
    original: Network
    synthetic: Network


def _pool_start(salt: bytes, pool: Network) -> int:
    """Where allocation begins inside a pool, drawn from the salt (same salt, same start)."""
    digest = hmac.new(salt, f"cidr-pool:{pool}".encode(), hashlib.sha256).digest()
    return int(pool.network_address) + int.from_bytes(digest, "big") % pool.num_addresses


def _place(pool: Network, net: Network, start: int, taken: list[tuple[int, int]]) -> int | None:
    """First aligned slot from `start` (wrapping) that overlaps nothing taken and is not `net`."""
    size = net.num_addresses
    low = int(pool.network_address)
    slots = pool.num_addresses // size
    first = (start - low) // size
    for k in range(slots):
        pos = low + ((first + k) % slots) * size
        if pos == int(net.network_address):
            continue  # never map a block onto its own range
        if any(pos < end and begin < pos + size for begin, end in taken):
            continue
        return pos
    return None


def _allocate(blocks: list[tuple[str, Network]], salt: bytes) -> list[_Block]:
    """Give each VPC block a non-overlapping synthetic block of the same size (§9.4 strict).

    Allocation starts at a salt-derived point in each pool and skips the block's own range.
    Starting at the beginning of 10.0.0.0/8 mapped the most common VPC ranges onto themselves.
    """
    out: list[_Block] = []
    cursors: dict[Network, int] = {}
    taken: dict[Network, list[tuple[int, int]]] = {}
    for vpc, net in sorted(
        blocks, key=lambda b: (b[1].version, int(b[1].network_address), b[1].prefixlen, b[0])
    ):
        pools = _POOLS_V4 if net.version == 4 else _POOLS_V6
        size = net.num_addresses
        for pool in pools:
            if size > pool.num_addresses:
                continue
            start = cursors.setdefault(pool, _pool_start(salt, pool))
            pos = _place(pool, net, start, taken.setdefault(pool, []))
            if pos is not None:
                taken[pool].append((pos, pos + size))
                cursors[pool] = pos + size
                out.append(_Block(vpc, net, ipaddress.ip_network((pos, net.prefixlen))))
                break
        else:
            raise RedactionError(f"synthetic address pool exhausted while remapping {net}")
    return out


# ----------------------------------------------------------------------------- redactor


@dataclass
class Redactor:
    level: RedactionLevel
    salt: bytes
    blocks: list[_Block] = field(default_factory=list)
    names: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def at(self, level: RedactionLevel) -> bool:
        return _LEVELS.index(self.level) >= _LEVELS.index(level)

    @property
    def strict(self) -> bool:
        return self.level == RedactionLevel.STRICT

    def h(self, domain: str, original: str) -> str:
        return hmac.new(self.salt, f"{domain}:{original}".encode(), hashlib.sha256).hexdigest()

    def pseudo(self, prefix: str, domain: str, original: str) -> str:
        return f"{prefix}-{self.h(domain, original)[:10]}"

    # -------------------------------------------------------------- scalar kinds

    def account(self, value: str) -> str:
        if not value or not self.at(RedactionLevel.BASIC) or not ACCOUNT_RE.match(value):
            return value
        return self.pseudo("acct", "account", value)

    def short(self, value: str) -> str:
        if not self.strict or not SHORT_RE.match(value):
            return value
        prefix = value.split("-", 1)[0]
        return self.pseudo(prefix, f"id:{prefix}", value)

    def bucket(self, value: str) -> str:
        return self.pseudo("bucket", "bucket", value) if self.at(RedactionLevel.STANDARD) else value

    def dns(self, value: str | None) -> str | None:
        if not value or not self.at(RedactionLevel.STANDARD):
            return value
        return self.pseudo("dns", "dns", value)

    def tag(self, key: str, value: str) -> str:
        if self.strict or (self.at(RedactionLevel.STANDARD) and key not in STANDARD_KEEP_TAGS):
            return self.pseudo("tag", "tag", value)
        return value

    def strict_value(self, value: str, domain: str = "value") -> str:
        return self.pseudo("val", domain, value) if self.strict else value

    def address(self, value: str | None, vpc: str | None = None) -> str | None:
        if value is None or self.level == RedactionLevel.NONE:
            return value
        parsed = _parse(value)
        if parsed is None:
            return self.idlike(value)
        net, is_cidr = parsed
        if net.prefixlen == 0:
            return value  # 0.0.0.0/0 and ::/0 are analysis facts; never replaced
        if self.strict:
            mapped = self._remap(net, vpc)
            if mapped is not None:
                return str(mapped) if is_cidr else str(mapped.network_address)
        if is_public(net):
            return f"public-{self.h('ip', str(net))[:8]}/{net.prefixlen}"
        if self.strict:
            return f"cidr-{self.h('cidr', str(net))[:8]}/{net.prefixlen}"
        return value

    def _remap(self, net: Network, vpc: str | None) -> Network | None:
        def containing(blocks: list[_Block]) -> list[_Block]:
            return [b for b in blocks if _within(net, b.original)]

        hits = containing([b for b in self.blocks if b.vpc == vpc]) if vpc else []
        if not hits:
            hits = containing(self.blocks)
            if len({(b.vpc, b.original) for b in hits}) != 1:
                return None  # outside every VPC block, or ambiguous between overlapping VPCs
        b = hits[0]
        offset = int(net.network_address) - int(b.original.network_address)
        return ipaddress.ip_network((int(b.synthetic.network_address) + offset, net.prefixlen))

    def arn(self, value: str) -> str:
        parts = value.split(":", 5)
        if len(parts) < 6 or self.level == RedactionLevel.NONE:
            return value
        _, partition, service, region, account, resource = parts
        account = self.account(account)
        if service == "s3" and not account and not region:
            resource = self.bucket(resource)
        elif self.strict:
            resource = "".join(
                tok
                if tok in ("/", ":", "") or tok in ARN_TYPE_WORDS
                else self.short(tok)
                if SHORT_RE.match(tok)
                else self.pseudo("n", f"name:{service}", tok)
                for tok in re.split(r"([/:])", resource)
            )
        return ":".join(["arn", partition, service, region, account, resource])

    def idlike(self, value: str) -> str:
        if SHORT_RE.match(value):
            return self.short(value)
        if value.startswith("arn:"):
            return self.arn(value)
        if ACCOUNT_RE.match(value):
            return self.account(value)
        return value

    def node_id(self, value: str | None) -> str | None:
        if value is None:
            return None
        if value.startswith("synthetic:"):
            parts = value.split(":")
            if parts[1] == "account":
                return f"synthetic:account:{self.account(parts[2])}"
            if parts[1] == "az":
                return f"synthetic:az:{parts[2]}:{parts[3]}:{self.short(parts[4])}"
            return value
        if value.startswith("external:"):
            _, vpc, rest = value.split(":", 2)
            if rest.startswith("ip:"):
                return f"external:{self.short(vpc)}:ip:{self.address(rest[3:], vpc)}"
            return f"external:{self.short(vpc)}:{self.idlike(rest)}"
        return self.idlike(value)

    def text(self, value: str | None) -> str | None:
        """Free text (operation detail, unresolved detail): rewrite embedded identifiers."""
        if not value or self.level == RedactionLevel.NONE:
            return value
        out = ARN_IN_TEXT.sub(lambda m: self.arn(m.group()), value)
        out = ACCOUNT_IN_TEXT.sub(lambda m: self.account(m.group()), out)
        out = IP_IN_TEXT.sub(lambda m: self.address(m.group()) or m.group(), out)
        if self.strict:
            out = SHORT_IN_TEXT.sub(lambda m: self.short(m.group()), out)
        return out

    def discriminator(self, value: str, vpc: str | None) -> str:
        family, sep, rest = value.partition(":")
        if sep and family in ("ipv4", "ipv6", "prefix_list", "unknown"):
            return f"{family}:{self.address(rest, vpc)}"
        if _parse(value) is not None:
            return self.address(value, vpc) or value
        return self.node_id(value) or value


# ----------------------------------------------------------------------------- document walk


def _vpc_of(nodes: dict[str, dict[str, Any]], node_id: str) -> str | None:
    seen = set()
    cur: str | None = node_id
    while cur and cur in nodes and cur not in seen:
        seen.add(cur)
        n = nodes[cur]
        if n["type"] == "vpc":
            return str(cur.rsplit("/", 1)[-1])
        if n["type"] == "az":
            return str(n["properties"]["vpc_id"])
        vpc_id = n.get("properties", {}).get("vpc_id")
        if isinstance(vpc_id, str):
            return vpc_id
        cur = n["containment"]["parent"]
    return None


def _props(r: Redactor, value: Any, vpc: str | None, key: str = "") -> Any:
    if isinstance(value, list):
        if key == "sources":
            return [_source(r, s, vpc) for s in value]
        if key == "conditions":
            return [_condition(r, c, vpc) for c in value]
        return [_props(r, v, vpc, key) for v in value]
    if isinstance(value, dict):
        if "target_kind" in value and "external_id" in value:
            out = dict(value)
            out["external_id"] = (
                r.address(value["external_id"], vpc)
                if value["target_kind"] == "ip"
                else r.idlike(value["external_id"])
            )
            return out
        return {k: _props(r, v, vpc, k) for k, v in value.items()}
    if not isinstance(value, str):
        if key == "env_var_count" and r.strict:
            return None
        return value
    if key in IP_KEYS or key == "destination":
        return r.address(value, vpc)
    if key == "arn" or key.endswith("_arn"):
        return r.arn(value)
    if key in ("id", "target_id", "via_instance_id") or key.endswith(("_id", "_ids")):
        return r.address(value, vpc) if _parse(value) else r.node_id(value)
    if key == "dns_name":
        return r.dns(value)
    if key == "container_name":
        return r.strict_value(value, "name:container")
    if key == "service_name":
        return r.text(value)
    return value


def _source(r: Redactor, s: dict[str, Any], vpc: str | None) -> dict[str, Any]:
    cidr = s["kind"] in ("cidr_v4", "cidr_v6")
    return {**s, "value": r.address(s["value"], vpc) if cidr else r.idlike(s["value"])}


def _condition(r: Redactor, c: dict[str, Any], vpc: str | None) -> dict[str, Any]:
    field_name = c.get("field", "")

    def rewrite(v: str) -> str:
        if field_name == "host-header":
            return r.dns(v) or v
        if field_name == "source-ip":
            return r.address(v, vpc) or v
        return r.strict_value(v, f"condition:{field_name}")

    def walk(x: Any) -> Any:
        if isinstance(x, str):
            return rewrite(x)
        if isinstance(x, list):
            return [walk(i) for i in x]
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        return x

    return {k: (v if k == "field" else walk(v)) for k, v in c.items()}


def _conditions_summary(r: Redactor, summary: str | None, vpc: str | None) -> str | None:
    """`field=v1,v2; field=...` written by the analyzer; same rules as listener conditions."""
    if not summary or r.level == RedactionLevel.NONE:
        return summary
    parts = []
    for part in summary.split("; "):
        field_name, _, values = part.partition("=")
        cond = _condition(r, {"field": field_name, "values": values.split(",")}, vpc)
        parts.append(f"{field_name}={','.join(cond['values'])}")
    return "; ".join(parts)


def redact(doc: dict[str, Any], level: RedactionLevel, salt: bytes) -> dict[str, Any]:
    """Return a redacted copy of a snapshot document (input is not modified)."""
    out = copy.deepcopy(doc)
    meta = out["metadata"]
    if level == RedactionLevel.NONE:
        meta["redaction"] = {"level": "none", "salt_fingerprint": None, "notes": []}
        return out
    r = Redactor(level, salt)
    nodes = {n["id"]: n for n in doc.get("nodes", [])}
    vpc_ctx = {nid: _vpc_of(nodes, nid) for nid in nodes}

    if r.strict:
        blocks: list[tuple[str, Network]] = []
        for n in doc.get("nodes", []):
            if n["type"] != "vpc":
                continue
            vpc = n["id"].rsplit("/", 1)[-1]
            for b in n["properties"].get("cidr_ipv4_blocks", []) + n["properties"].get(
                "cidr_ipv6_blocks", []
            ):
                blocks.append((vpc, ipaddress.ip_network(b)))
        r.blocks = _allocate(blocks, salt)
        nets = [b for _, b in blocks]
        if any(
            a.overlaps(b)
            for i, a in enumerate(nets)
            for b in nets[i + 1 :]
            if a.version == b.version
        ):
            r.notes.append("overlapping_vpc_cidrs_hidden")
        counters: dict[str, int] = {}
        for n in sorted(doc.get("nodes", []), key=lambda x: x["id"]):
            if n["type"] in KEEP_NAME_TYPES or n["type"] == "account":
                continue
            prefix = NAME_PREFIX.get(n["type"], n["type"])
            counters[prefix] = counters.get(prefix, 0) + 1
            r.names[n["id"]] = f"{prefix}-{counters[prefix]}"

    meta["account_id"] = r.account(meta["account_id"])

    rel_ids: dict[str, str] = {}
    new_rels = []
    for rel in out.get("relationships", []):
        vpc = vpc_ctx.get(rel["source"])
        src, tgt = r.node_id(rel["source"]), r.node_id(rel["target"])
        prefix = f"rel:{rel['category']}:{rel['kind']}:{rel['source']}:{rel['target']}"
        disc = rel["id"][len(prefix) + 1 :] if rel["id"].startswith(prefix + ":") else ""
        new_id = f"rel:{rel['category']}:{rel['kind']}:{src}:{tgt}"
        if disc:
            new_id += ":" + r.discriminator(disc, vpc)
        rel_ids[rel["id"]] = new_id
        new_rels.append(
            {
                **rel,
                "id": new_id,
                "source": src,
                "target": tgt,
                "properties": _props(r, rel.get("properties", {}), vpc),
            }
        )
    out["relationships"] = new_rels

    def premises(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {
                **e,
                "premises": [
                    {
                        **p,
                        "id": rel_ids.get(p["id"], p["id"])
                        if p["ref_type"] == "relationship"
                        else r.node_id(p["id"]),
                    }
                    for p in e.get("premises", [])
                ],
            }
            for e in evidence
        ]

    for rel in out["relationships"]:
        rel["evidence"] = premises(rel["evidence"])

    for n in out.get("nodes", []):
        orig_id = n["id"]
        vpc = vpc_ctx.get(orig_id)
        n["id"] = r.node_id(orig_id)
        n["account_id"] = r.account(n["account_id"])
        n["containment"]["parent"] = r.node_id(n["containment"]["parent"])
        n["containment"]["evidence"] = premises(n["containment"].get("evidence", []))
        n["tags"] = {k: r.tag(k, v) for k, v in n.get("tags", {}).items()}
        n["properties"] = _props(r, n.get("properties", {}), vpc)
        n["console_url"] = r.text(n.get("console_url"))
        if n["type"] == "s3_bucket":
            n["name"] = r.bucket(n["name"])
        if r.strict and orig_id in r.names:
            n["name"] = r.names[orig_id]
        elif n["type"] == "account":
            n["name"] = r.account(n["name"])

    for u in out.get("unresolved", []):
        vpc = vpc_ctx.get(u["subject"])
        prefix = f"unres:{u['subject']}:{u['expected_kind']}"
        disc = u["id"][len(prefix) + 1 :] if u["id"].startswith(prefix + ":") else ""
        u["subject"] = r.node_id(u["subject"])
        u["id"] = f"unres:{u['subject']}:{u['expected_kind']}" + (
            ":" + r.discriminator(disc, vpc) if disc else ""
        )
        u["candidates"] = [r.node_id(c) for c in u.get("candidates", [])]
        u["detail"] = r.text(u.get("detail"))

    for pl in out.get("prefix_lists", []):
        pl["id"] = r.short(pl["id"])
        pl["owner_id"] = r.account(pl.get("owner_id") or "") or pl.get("owner_id")
        if r.strict and pl.get("owner_id") != "AWS" and pl.get("name"):
            pl["name"] = r.pseudo("n", "name:prefix-list", pl["name"])
        if pl.get("entries") is not None:
            pl["entries"] = [r.address(e) for e in pl["entries"]]

    for op in out.get("collection", {}).get("operations", []):
        op["detail"] = r.text(op.get("detail"))

    for p in out.get("paths", []):
        vpc = vpc_ctx.get(p.get("destination", {}).get("node") or "")
        for end in ("source", "destination"):
            p[end]["node"] = r.node_id(p[end].get("node"))
            p[end]["cidr"] = r.address(p[end].get("cidr"), vpc)
        for hop in p.get("hops", []):
            hop["node"] = r.node_id(hop.get("node"))
            hop["evidence"] = premises(hop.get("evidence", []))
            hop["partial_ranges"] = [
                {**pr, "cidr": r.address(pr["cidr"], vpc)} for pr in hop.get("partial_ranges", [])
            ]
            hop["candidates"] = [
                {**c, "subnet_id": r.node_id(c["subnet_id"])} for c in hop.get("candidates", [])
            ]
            hop["missing_data"] = [r.text(m) for m in hop.get("missing_data", [])]
        p["via"] = _props(r, p.get("via", {}), vpc)
        for key in ("listener", "target_group"):  # ARNs under keys the generic rules do not know
            if p["via"].get(key):
                p["via"][key] = r.arn(p["via"][key])
        p["via"]["conditions_summary"] = _conditions_summary(
            r, p["via"].get("conditions_summary"), vpc
        )
        p["attributes"] = _props(r, p.get("attributes", {}), vpc)
    for f in out.get("findings", []):
        f["resource_ids"] = [r.node_id(x) for x in f["resource_ids"]]
        f["evidence"] = premises(f.get("evidence", []))
        f["missing_data"] = [r.text(m) for m in f.get("missing_data", [])]
        f["description"] = r.text(f.get("description", ""))
        f["title"] = r.text(f["title"])
    for c in out.get("analysis_coverage", []):
        c["detail"] = r.text(c.get("detail"))

    meta["redaction"] = {
        "level": level.value,
        "salt_fingerprint": fingerprint(salt),
        "notes": sorted(set(r.notes)),
    }
    return out
