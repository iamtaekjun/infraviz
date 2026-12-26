"""Normalization: RawData -> snapshot graph (SPEC §6). Never calls AWS (SPEC §12)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from infraviz.normalize import elb, network, services
from infraviz.normalize.console_urls import console_url
from infraviz.normalize.evidence import EvidenceFactory, WhenFn
from infraviz.normalize.graph import Graph
from infraviz.raw import RawData
from infraviz.schema.enums import CollectionStatus

StatusFn = Callable[[str, str | None, str], CollectionStatus]


def normalize(raw: RawData, when: WhenFn, status: StatusFn) -> Graph:
    g = Graph(raw.account_id, raw.partition, EvidenceFactory(when), status)
    services.account(g, raw.global_, raw.regions)
    for region in raw.regions:
        data = raw.regional.get(region, {})
        network.build_nodes(g, data, region)
        elb.build_nodes(g, data, region)
        services.lambdas(g, data, region)
    for region in raw.regions:
        data = raw.regional.get(region, {})
        network.build_links(g, data, region)
        elb.build_links(g, data, region)
        services.rds(g, data, region)
        services.ecs(g, data, region)
    services.s3_buckets(g, raw.global_)
    for (node_region, short_id), node_id in g.short.items():
        node = g.nodes[node_id]
        node["console_url"] = console_url(node["type"], node_region, short_id)
    return g


def prefix_lists(raw: RawData) -> list[dict[str, Any]]:
    out = []
    for region in raw.regions:
        for pl_id, rec in raw.regional.get(region, {}).get("ec2:prefix_lists", {}).items():
            pl = rec["list"] or {}
            out.append(
                {
                    "id": pl_id,
                    "region": region,
                    "name": pl.get("PrefixListName"),
                    "address_family": pl.get("AddressFamily"),
                    "owner_id": pl.get("OwnerId"),
                    "entries": sorted(rec["entries"]) if rec["entries"] is not None else None,
                }
            )
    return sorted(out, key=lambda p: (p["region"], p["id"]))
