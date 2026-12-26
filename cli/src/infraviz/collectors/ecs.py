"""ECS collector (SPEC §5.1, §6.7). Tasks are read only to find running awsvpc task ENIs."""

from __future__ import annotations

from typing import Any

from infraviz.collectors.base import CollectContext, chunks
from infraviz.schema.enums import CollectionStatus

SERVICE = "ecs"

FIELDS_USED: dict[str, list[str]] = {
    "ListClusters": ["clusterArns"],
    "DescribeClusters": [
        "clusters[].clusterArn",
        "clusters[].clusterName",
        "clusters[].status",
        "clusters[].tags[].key",
        "clusters[].tags[].value",
    ],
    "ListServices": ["serviceArns"],
    "DescribeServices": [
        "services[].serviceArn",
        "services[].serviceName",
        "services[].clusterArn",
        "services[].launchType",
        "services[].capacityProviderStrategy[].capacityProvider",
        "services[].capacityProviderStrategy[].weight",
        "services[].capacityProviderStrategy[].base",
        "services[].desiredCount",
        "services[].runningCount",
        "services[].networkConfiguration.awsvpcConfiguration.subnets",
        "services[].networkConfiguration.awsvpcConfiguration.securityGroups",
        "services[].networkConfiguration.awsvpcConfiguration.assignPublicIp",
        "services[].loadBalancers[].targetGroupArn",
        "services[].loadBalancers[].containerName",
        "services[].loadBalancers[].containerPort",
        "services[].tags[].key",
        "services[].tags[].value",
    ],
    "ListTasks": ["taskArns"],
    "DescribeTasks": [
        "tasks[].taskArn",
        "tasks[].attachments[].type",
        "tasks[].attachments[].details[].name",
        "tasks[].attachments[].details[].value",
    ],
}


def collect(ctx: CollectContext, region: str) -> None:
    client = ctx.session.client(SERVICE, region)
    raw = ctx.raw.region(region)
    cluster_arns, _ = ctx.paginate(
        SERVICE, region, "ListClusters", client.get_paginator("list_clusters"), "clusterArns"
    )
    clusters: list[dict[str, Any]] = []
    services: list[dict[str, Any]] = []
    task_enis: dict[str, list[str] | None] = {}
    raw["ecs:DescribeClusters"] = clusters
    raw["ecs:DescribeServices"] = services
    raw["ecs:task_enis"] = task_enis

    if not cluster_arns:
        for op in ("DescribeClusters", "ListServices", "DescribeServices"):
            ctx.mark(SERVICE, region, op, CollectionStatus.NOT_APPLICABLE)
    for batch in chunks(cluster_arns, 100):
        resp = ctx.call(
            SERVICE,
            region,
            "DescribeClusters",
            lambda: client.describe_clusters(clusters=batch, include=["TAGS"]),
        )
        if isinstance(resp, dict):
            clusters.extend(resp.get("clusters", []))

    services_paginator = client.get_paginator("list_services")
    for cluster_arn in cluster_arns:
        service_arns, _ = ctx.paginate(
            SERVICE,
            region,
            "ListServices",
            services_paginator,
            "serviceArns",
            cluster=cluster_arn,
        )
        if not service_arns:
            ctx.mark(SERVICE, region, "DescribeServices", CollectionStatus.NOT_APPLICABLE)
        for batch in chunks(service_arns, 10):
            resp = ctx.call(
                SERVICE,
                region,
                "DescribeServices",
                lambda: client.describe_services(
                    cluster=cluster_arn, services=batch, include=["TAGS"]
                ),
            )
            if isinstance(resp, dict):
                services.extend(resp.get("services", []))

    awsvpc = [
        s for s in services if (s.get("networkConfiguration") or {}).get("awsvpcConfiguration")
    ]
    if not awsvpc:
        for op in ("ListTasks", "DescribeTasks"):
            ctx.mark(SERVICE, region, op, CollectionStatus.NOT_APPLICABLE)
    tasks_paginator = client.get_paginator("list_tasks")
    for svc in awsvpc:
        task_arns, status = ctx.paginate(
            SERVICE,
            region,
            "ListTasks",
            tasks_paginator,
            "taskArns",
            cluster=svc["clusterArn"],
            serviceName=svc["serviceName"],
        )
        enis: list[str] | None = [] if status == CollectionStatus.SUCCESS else None
        if not task_arns:
            ctx.mark(SERVICE, region, "DescribeTasks", CollectionStatus.NOT_APPLICABLE)
        for batch in chunks(task_arns, 100):
            resp = ctx.call(
                SERVICE,
                region,
                "DescribeTasks",
                lambda: client.describe_tasks(cluster=svc["clusterArn"], tasks=batch),
            )
            if not isinstance(resp, dict):
                enis = None
                continue
            for task in resp.get("tasks", []):
                for att in task.get("attachments", []):
                    if att.get("type") != "ElasticNetworkInterface":
                        continue
                    for d in att.get("details", []):
                        if d.get("name") == "networkInterfaceId" and enis is not None:
                            enis.append(d["value"])
        task_enis[svc["serviceArn"]] = sorted(set(enis)) if enis is not None else None
