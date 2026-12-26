"""Scenario builder on top of fakeaws.World. Produces AWS-shaped API items."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fakeaws import World
from infraviz.scan import ScanOptions, run_scan
from infraviz.schema.models import Snapshot

R = "ap-northeast-2"
ACCOUNT = "123456789012"
FIXED = datetime(2026, 11, 18, 9, 0, 0, tzinfo=UTC)
GOLDEN_DIR = Path(__file__).parent / "golden" / "data"


def _tags(name: str | None, extra: dict[str, str] | None = None) -> list[dict[str, str]]:
    tags = dict(extra or {})
    if name:
        tags["Name"] = name
    return [{"Key": k, "Value": v} for k, v in sorted(tags.items())]


def ingress(proto: str, lo: int | None, hi: int | None, *sources: str) -> dict[str, Any]:
    """Security group permission. sources: '0.0.0.0/0', '::/0', 'sg-x', 'pl-x'."""
    perm: dict[str, Any] = {
        "IpProtocol": proto,
        "IpRanges": [],
        "Ipv6Ranges": [],
        "UserIdGroupPairs": [],
        "PrefixListIds": [],
    }
    if lo is not None:
        perm["FromPort"], perm["ToPort"] = lo, hi
    for s in sources:
        if s.startswith("sg-"):
            perm["UserIdGroupPairs"].append({"GroupId": s})
        elif s.startswith("pl-"):
            perm["PrefixListIds"].append({"PrefixListId": s})
        elif ":" in s:
            perm["Ipv6Ranges"].append({"CidrIpv6": s})
        else:
            perm["IpRanges"].append({"CidrIp": s})
    return perm


def route(dest: str, **target: str) -> dict[str, Any]:
    r: dict[str, Any] = {"State": target.pop("State", "active")}
    if dest.startswith("pl-"):
        r["DestinationPrefixListId"] = dest
    elif ":" in dest:
        r["DestinationIpv6CidrBlock"] = dest
    else:
        r["DestinationCidrBlock"] = dest
    r.update(target)
    return r


def nacl_entry(
    n: int,
    action: str,
    cidr: str = "0.0.0.0/0",
    egress: bool = False,
    proto: str = "-1",
    ports: tuple[int, int] | None = None,
) -> dict[str, Any]:
    e: dict[str, Any] = {"RuleNumber": n, "RuleAction": action, "Egress": egress, "Protocol": proto}
    e["Ipv6CidrBlock" if ":" in cidr else "CidrBlock"] = cidr
    if ports:
        e["PortRange"] = {"From": ports[0], "To": ports[1]}
    return e


ALLOW_ALL = [
    nacl_entry(100, "allow"),
    nacl_entry(32767, "deny"),
    nacl_entry(100, "allow", egress=True),
    nacl_entry(32767, "deny", egress=True),
]
ALLOW_ALL_V6 = [
    *ALLOW_ALL,
    nacl_entry(101, "allow", "::/0"),
    nacl_entry(32768, "deny", "::/0"),
    nacl_entry(101, "allow", "::/0", egress=True),
    nacl_entry(32768, "deny", "::/0", egress=True),
]


class B:
    """World builder. Region defaults to ap-northeast-2."""

    def __init__(self, region: str = R) -> None:
        self.r = region
        self.w = World()
        self.subnet_vpc: dict[str, str] = {}
        self.subnet_az: dict[str, str] = {}
        self.w.put(
            "sts",
            None,
            "GetCallerIdentity",
            {"Account": ACCOUNT, "Arn": f"arn:aws:iam::{ACCOUNT}:user/tester", "UserId": "AIDA"},
        )
        self.w.put(
            "ec2",
            region,
            "DescribeRegions",
            [{"RegionName": region, "OptInStatus": "opt-in-not-required"}],
        )
        self.w.fail(
            "s3control", None, "GetPublicAccessBlock", "NoSuchPublicAccessBlockConfiguration", 404
        )

    def _add(self, op: str, item: dict[str, Any], service: str = "ec2") -> None:
        self.w.add(service, self.r, op, item)

    # ------------------------------------------------------------------ VPC

    def vpc(
        self,
        vpc_id: str = "vpc-1",
        cidr: str = "10.0.0.0/16",
        ipv6: str | None = None,
        name: str | None = None,
    ) -> B:
        item: dict[str, Any] = {
            "VpcId": vpc_id,
            "OwnerId": ACCOUNT,
            "IsDefault": False,
            "Tags": _tags(name),
            "CidrBlockAssociationSet": [
                {"CidrBlock": cidr, "CidrBlockState": {"State": "associated"}}
            ],
            "Ipv6CidrBlockAssociationSet": [],
        }
        if ipv6:
            item["Ipv6CidrBlockAssociationSet"] = [
                {"Ipv6CidrBlock": ipv6, "Ipv6CidrBlockState": {"State": "associated"}}
            ]
        self._add("DescribeVpcs", item)
        return self

    def subnet(
        self,
        sid: str,
        vpc: str = "vpc-1",
        az: str = "a",
        cidr: str | None = "10.0.1.0/24",
        ipv6: str | None = None,
        name: str | None = None,
        public_ip: bool = False,
        ipv6_native: bool = False,
    ) -> B:
        self.subnet_vpc[sid] = vpc
        self.subnet_az[sid] = f"{self.r}{az}"
        item: dict[str, Any] = {
            "SubnetId": sid,
            "VpcId": vpc,
            "OwnerId": ACCOUNT,
            "AvailabilityZone": f"{self.r}{az}",
            "MapPublicIpOnLaunch": public_ip,
            "AssignIpv6AddressOnCreation": False,
            "Ipv6Native": ipv6_native,
            "Tags": _tags(name),
            "Ipv6CidrBlockAssociationSet": [],
        }
        if cidr:
            item["CidrBlock"] = cidr
        if ipv6:
            item["Ipv6CidrBlockAssociationSet"] = [
                {"Ipv6CidrBlock": ipv6, "Ipv6CidrBlockState": {"State": "associated"}}
            ]
        self._add("DescribeSubnets", item)
        return self

    def igw(self, gid: str = "igw-1", vpc: str | None = "vpc-1", name: str | None = None) -> B:
        att = [{"VpcId": vpc, "State": "available"}] if vpc else []
        self._add(
            "DescribeInternetGateways",
            {"InternetGatewayId": gid, "OwnerId": ACCOUNT, "Attachments": att, "Tags": _tags(name)},
        )
        return self

    def eigw(self, gid: str = "eigw-1", vpc: str = "vpc-1") -> B:
        self._add(
            "DescribeEgressOnlyInternetGateways",
            {
                "EgressOnlyInternetGatewayId": gid,
                "Attachments": [{"VpcId": vpc, "State": "attached"}],
                "Tags": [],
            },
        )
        return self

    def nat(
        self,
        nid: str,
        subnet: str,
        public_ip: str = "203.0.113.10",
        private_ip: str = "10.0.0.15",
        name: str | None = None,
    ) -> B:
        self._add(
            "DescribeNatGateways",
            {
                "NatGatewayId": nid,
                "SubnetId": subnet,
                "VpcId": self.subnet_vpc[subnet],
                "State": "available",
                "ConnectivityType": "public",
                "Tags": _tags(name),
                "NatGatewayAddresses": [{"PublicIp": public_ip, "PrivateIp": private_ip}],
            },
        )
        return self

    def endpoint(
        self,
        eid: str,
        kind: str = "Interface",
        vpc: str = "vpc-1",
        subnets: list[str] | None = None,
        service: str = "com.amazonaws.x",
    ) -> B:
        self._add(
            "DescribeVpcEndpoints",
            {
                "VpcEndpointId": eid,
                "VpcEndpointType": kind,
                "VpcId": vpc,
                "ServiceName": service,
                "State": "available",
                "SubnetIds": subnets or [],
                "RouteTableIds": [],
                "Tags": [],
            },
        )
        return self

    def rt(
        self,
        rid: str,
        routes: list[dict[str, Any]],
        subnets: list[str] = (),  # type: ignore[assignment]
        vpc: str = "vpc-1",
        main: bool = False,
        name: str | None = None,
    ) -> B:
        assoc = [{"SubnetId": s, "Main": False} for s in subnets]
        if main:
            assoc.append({"Main": True})
        vpc_cidr = "10.0.0.0/16"
        for item in self.w.data.get(("ec2", self.r, "DescribeVpcs"), []):
            if item["VpcId"] == vpc:
                vpc_cidr = item["CidrBlockAssociationSet"][0]["CidrBlock"]
        local = [route(vpc_cidr, GatewayId="local")]
        self._add(
            "DescribeRouteTables",
            {
                "RouteTableId": rid,
                "VpcId": vpc,
                "OwnerId": ACCOUNT,
                "Associations": assoc,
                "Routes": local + routes,
                "Tags": _tags(name),
            },
        )
        return self

    def nacl(
        self,
        aid: str,
        subnets: list[str],
        entries: list[dict[str, Any]] | None = None,
        vpc: str = "vpc-1",
        default: bool = False,
    ) -> B:
        self._add(
            "DescribeNetworkAcls",
            {
                "NetworkAclId": aid,
                "VpcId": vpc,
                "OwnerId": ACCOUNT,
                "IsDefault": default,
                "Associations": [{"SubnetId": s} for s in subnets],
                "Entries": entries if entries is not None else ALLOW_ALL,
                "Tags": [],
            },
        )
        return self

    def sg(
        self,
        gid: str,
        ingress_: list[dict[str, Any]] = (),  # type: ignore[assignment]
        egress: list[dict[str, Any]] | None = None,
        vpc: str = "vpc-1",
        name: str | None = None,
    ) -> B:
        self._add(
            "DescribeSecurityGroups",
            {
                "GroupId": gid,
                "GroupName": name or gid,
                "VpcId": vpc,
                "OwnerId": ACCOUNT,
                "IpPermissions": list(ingress_),
                "IpPermissionsEgress": egress
                if egress is not None
                else [ingress("-1", None, None, "0.0.0.0/0")],
                "Tags": [],
            },
        )
        return self

    def eni(
        self,
        eid: str,
        subnet: str,
        ip: str,
        sgs: list[str] = (),  # type: ignore[assignment]
        instance: str | None = None,
        device: int = 0,
        public_ip: str | None = None,
        ipv6: list[str] = (),
        requester_managed: bool = False,  # type: ignore[assignment]
        interface_type: str = "interface",
        name: str | None = None,
    ) -> B:
        item: dict[str, Any] = {
            "NetworkInterfaceId": eid,
            "SubnetId": subnet,
            "VpcId": self.subnet_vpc[subnet],
            "OwnerId": ACCOUNT,
            "InterfaceType": interface_type,
            "RequesterManaged": requester_managed,
            "SourceDestCheck": True,
            "AvailabilityZone": self.subnet_az[subnet],
            "PrivateIpAddresses": [{"PrivateIpAddress": ip, "Primary": True}],
            "Ipv6Addresses": [{"Ipv6Address": a} for a in ipv6],
            "Groups": [{"GroupId": g} for g in sgs],
            "TagSet": _tags(name),
            "Description": "ignored by normalize",
        }
        if public_ip:
            item["Association"] = {"PublicIp": public_ip}
        if instance:
            item["Attachment"] = {
                "InstanceId": instance,
                "DeviceIndex": device,
                "NetworkCardIndex": 0,
                "Status": "attached",
            }
        self._add("DescribeNetworkInterfaces", item)
        return self

    def instance(
        self,
        iid: str,
        enis: list[tuple[str, str, str, list[str]]],
        name: str | None = None,
        state: str = "running",
        **eni_kw: Any,
    ) -> B:
        """enis: [(eni_id, subnet, private_ip, sgs)], first is primary (device 0)."""
        nis = []
        for idx, (eid, subnet, ip, sgs) in enumerate(enis):
            self.eni(eid, subnet, ip, sgs, instance=iid, device=idx, **(eni_kw if idx == 0 else {}))
            nis.append(
                {
                    "NetworkInterfaceId": eid,
                    "SubnetId": subnet,
                    "Attachment": {"DeviceIndex": idx, "NetworkCardIndex": 0},
                }
            )
        inst = {
            "InstanceId": iid,
            "InstanceType": "t3.small",
            "State": {"Name": state},
            "SubnetId": enis[0][1] if enis else None,
            "NetworkInterfaces": nis,
            "Tags": _tags(name),
        }
        self._add("DescribeInstances", {"ReservationId": f"r-{iid}", "Instances": [inst]})
        return self

    # ------------------------------------------------------------------ ELB

    def lb_arn(self, name: str, kind: str = "app") -> str:
        return f"arn:aws:elasticloadbalancing:{self.r}:{ACCOUNT}:loadbalancer/{kind}/{name}/1"

    def tg_arn(self, name: str) -> str:
        return f"arn:aws:elasticloadbalancing:{self.r}:{ACCOUNT}:targetgroup/{name}/1"

    def lb(
        self,
        name: str,
        subnets: list[str],
        sgs: list[str] = (),  # type: ignore[assignment]
        lb_type: str = "application",
        scheme: str = "internet-facing",
        ip_type: str = "ipv4",
        vpc: str = "vpc-1",
    ) -> str:
        arn = self.lb_arn(name, "app" if lb_type == "application" else "net")
        item: dict[str, Any] = {
            "LoadBalancerArn": arn,
            "LoadBalancerName": name,
            "Type": lb_type,
            "Scheme": scheme,
            "VpcId": vpc,
            "IpAddressType": ip_type,
            "DNSName": f"{name}.elb.example",
            "AvailabilityZones": [
                {"ZoneName": self.subnet_az[s], "SubnetId": s, "LoadBalancerAddresses": []}
                for s in subnets
            ],
        }
        if sgs:
            item["SecurityGroups"] = list(sgs)
        self.w.add("elbv2", self.r, "DescribeLoadBalancers", item)
        self.w.put_keyed("elbv2", self.r, "DescribeListeners", arn, [])
        return arn

    def listener(
        self,
        lb_arn: str,
        port: int,
        protocol: str,
        default_tg: str | None,
        rules: list[dict[str, Any]] | None = None,
    ) -> str:
        larn = lb_arn.replace(":loadbalancer/", ":listener/") + f"/{port}"
        default = (
            [
                {
                    "Type": "forward",
                    "Order": 1,
                    "TargetGroupArn": default_tg,
                    "ForwardConfig": {
                        "TargetGroups": [{"TargetGroupArn": default_tg, "Weight": 1}]
                    },
                }
            ]
            if default_tg
            else [{"Type": "fixed-response", "Order": 1}]
        )
        self.w.keyed[("elbv2", self.r, "DescribeListeners")][lb_arn].append(
            {
                "ListenerArn": larn,
                "LoadBalancerArn": lb_arn,
                "Port": port,
                "Protocol": protocol,
                "DefaultActions": default,
            }
        )
        if "/app/" in lb_arn:
            all_rules = list(rules or []) + [
                {
                    "RuleArn": f"{larn}/default",
                    "Priority": "default",
                    "IsDefault": True,
                    "Conditions": [],
                    "Actions": default,
                }
            ]
            self.w.put_keyed("elbv2", self.r, "DescribeRules", larn, all_rules)
        return larn

    def tg(
        self,
        name: str,
        target_type: str = "instance",
        port: int = 80,
        targets: list[dict[str, Any]] = (),
        vpc: str | None = "vpc-1",  # type: ignore[assignment]
        protocol: str = "HTTP",
    ) -> str:
        arn = self.tg_arn(name)
        item: dict[str, Any] = {
            "TargetGroupArn": arn,
            "TargetGroupName": name,
            "TargetType": target_type,
            "Port": port,
            "Protocol": protocol,
            "HealthCheckProtocol": protocol,
            "HealthCheckPort": "traffic-port",
        }
        if vpc and target_type != "lambda":
            item["VpcId"] = vpc
        self.w.add("elbv2", self.r, "DescribeTargetGroups", item)
        self.w.put_keyed(
            "elbv2",
            self.r,
            "DescribeTargetHealth",
            arn,
            [{"Target": t, "TargetHealth": {"State": "healthy"}} for t in targets],
        )
        return arn

    # ------------------------------------------------------------------ RDS / ECS / Lambda / S3

    def rds(
        self,
        ident: str,
        az: str,
        subnets: list[str],
        sgs: list[str] = (),  # type: ignore[assignment]
        multi_az: bool = False,
        secondary: str | None = None,
        public: bool = False,
        vpc: str = "vpc-1",
    ) -> str:
        arn = f"arn:aws:rds:{self.r}:{ACCOUNT}:db:{ident}"
        self.w.add(
            "rds",
            self.r,
            "DescribeDBInstances",
            {
                "DBInstanceIdentifier": ident,
                "DBInstanceArn": arn,
                "Engine": "postgres",
                "DBInstanceClass": "db.t4g.medium",
                "MultiAZ": multi_az,
                "PubliclyAccessible": public,
                "Endpoint": {"Port": 5432},
                "AvailabilityZone": f"{self.r}{az}",
                "SecondaryAvailabilityZone": f"{self.r}{secondary}" if secondary else None,
                "DBSubnetGroup": {
                    "VpcId": vpc,
                    "Subnets": [
                        {
                            "SubnetIdentifier": s,
                            "SubnetAvailabilityZone": {"Name": self.subnet_az[s]},
                        }
                        for s in subnets
                    ],
                },
                "VpcSecurityGroups": [{"VpcSecurityGroupId": g} for g in sgs],
                "NetworkType": "IPV4",
                "TagList": [],
                "MasterUsername": "admin-SENTINEL",
            },
        )
        return arn

    def ecs_cluster(self, name: str) -> str:
        arn = f"arn:aws:ecs:{self.r}:{ACCOUNT}:cluster/{name}"
        self.w.add("ecs", self.r, "ListClusters", arn)
        self.w.add(
            "ecs",
            self.r,
            "DescribeClusters",
            {"clusterArn": arn, "clusterName": name, "status": "ACTIVE", "tags": []},
        )
        return arn

    def ecs_service(
        self,
        cluster: str,
        name: str,
        subnets: list[str] | None = None,
        sgs: list[str] = (),
        tg: str | None = None,  # type: ignore[assignment]
        task_enis: list[str] = (),
    ) -> str:  # type: ignore[assignment]
        cname = cluster.rsplit("/", 1)[1]
        arn = f"arn:aws:ecs:{self.r}:{ACCOUNT}:service/{cname}/{name}"
        keyed = self.w.keyed.setdefault(("ecs", self.r, "ListServices"), {})
        keyed.setdefault(cluster, []).append(arn)
        svc: dict[str, Any] = {
            "serviceArn": arn,
            "serviceName": name,
            "clusterArn": cluster,
            "launchType": "FARGATE" if subnets is not None else "EC2",
            "desiredCount": 2,
            "runningCount": 2,
            "tags": [],
            "loadBalancers": [{"targetGroupArn": tg, "containerName": "app", "containerPort": 8080}]
            if tg
            else [],
        }
        if subnets is not None:
            svc["networkConfiguration"] = {
                "awsvpcConfiguration": {
                    "subnets": subnets,
                    "securityGroups": list(sgs),
                    "assignPublicIp": "DISABLED",
                }
            }
            task_arn = f"arn:aws:ecs:{self.r}:{ACCOUNT}:task/{cname}/{name}-1"
            self.w.put_keyed("ecs", self.r, "ListTasks", name, [task_arn])
            self.w.add(
                "ecs",
                self.r,
                "DescribeTasks",
                {
                    "taskArn": task_arn,
                    "attachments": [
                        {
                            "type": "ElasticNetworkInterface",
                            "details": [
                                {"name": "networkInterfaceId", "value": e} for e in task_enis
                            ],
                        }
                    ],
                },
            )
        self.w.add("ecs", self.r, "DescribeServices", svc)
        return arn

    def lambda_fn(
        self,
        name: str,
        subnets: list[str] | None = None,
        sgs: list[str] = (),
        vpc: str = "vpc-1",  # type: ignore[assignment]
        env: dict[str, str] | None = None,
    ) -> str:
        arn = f"arn:aws:lambda:{self.r}:{ACCOUNT}:function:{name}"
        fn: dict[str, Any] = {
            "FunctionName": name,
            "FunctionArn": arn,
            "Runtime": "python3.12",
            "Role": f"arn:aws:iam::{ACCOUNT}:role/{name}",
        }
        if subnets is not None:
            fn["VpcConfig"] = {"VpcId": vpc, "SubnetIds": subnets, "SecurityGroupIds": list(sgs)}
        if env is not None:
            fn["Environment"] = {"Variables": env}
        self.w.add("lambda", self.r, "ListFunctions", fn)
        self.w.put_keyed("lambda", self.r, "ListTags", arn, {"Tags": {}})
        return arn

    def bucket(
        self,
        name: str,
        region: str | None = R,
        pab: dict[str, bool] | None = None,
        public_policy: bool | None = False,
        acl_public: bool = False,
        location: Any = "unset",
    ) -> None:
        item: dict[str, Any] = {"Name": name}
        if region:
            item["BucketRegion"] = region
        self.w.add("s3", None, "ListBuckets", item)
        if location != "unset":
            if isinstance(location, Exception):
                self.w.fail("s3", None, "GetBucketLocation", "AccessDenied", key=name)
            else:
                self.w.put_keyed(
                    "s3", None, "GetBucketLocation", name, {"LocationConstraint": location}
                )
        r = region if region else (location if isinstance(location, str) else None)
        if pab is None:
            self.w.fail(
                "s3",
                r,
                "GetPublicAccessBlock",
                "NoSuchPublicAccessBlockConfiguration",
                404,
                key=name,
            )
        else:
            self.w.put_keyed(
                "s3",
                r,
                "GetPublicAccessBlock",
                name,
                {
                    "PublicAccessBlockConfiguration": {
                        "BlockPublicAcls": pab["bpa"],
                        "IgnorePublicAcls": pab["ipa"],
                        "BlockPublicPolicy": pab["bpp"],
                        "RestrictPublicBuckets": pab["rpb"],
                    }
                },
            )
        if public_policy is None:
            self.w.fail("s3", r, "GetBucketPolicyStatus", "NoSuchBucketPolicy", 404, key=name)
        else:
            self.w.put_keyed(
                "s3",
                r,
                "GetBucketPolicyStatus",
                name,
                {"PolicyStatus": {"IsPublic": public_policy}},
            )
        grants = [
            {"Grantee": {"Type": "CanonicalUser", "ID": "owner"}, "Permission": "FULL_CONTROL"}
        ]
        if acl_public:
            grants.append(
                {
                    "Grantee": {
                        "Type": "Group",
                        "URI": "http://acs.amazonaws.com/groups/global/AllUsers",
                    },
                    "Permission": "READ",
                }
            )
        self.w.put_keyed("s3", r, "GetBucketAcl", name, {"Grants": grants})
        self.w.fail("s3", r, "GetBucketTagging", "NoSuchTagSet", 404, key=name)

    # ------------------------------------------------------------------ run

    def scan(self, **opts: Any) -> Snapshot:
        return run_scan(self.w.session(self.r), ScanOptions(**opts), clock=lambda: FIXED)


# ---------------------------------------------------------------------- golden helpers


def canonical(snap: Snapshot, tool_version: str = "test") -> str:
    doc = json.loads(snap.model_dump_json())
    doc["metadata"]["sdk"] = None
    doc["metadata"]["tool_version"] = tool_version
    return json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def assert_golden(name: str, snap: Snapshot) -> None:
    """Compare against tests/golden/data/{name}.json. INFRAVIZ_UPDATE_GOLDEN=1 rewrites."""
    path = GOLDEN_DIR / f"{name}.json"
    text = canonical(snap)
    if os.environ.get("INFRAVIZ_UPDATE_GOLDEN") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return
    assert path.exists(), f"golden {path.name} missing; run with INFRAVIZ_UPDATE_GOLDEN=1"
    assert text == path.read_text(encoding="utf-8"), f"golden mismatch: {path.name}"
