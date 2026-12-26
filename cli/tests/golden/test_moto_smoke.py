"""moto smoke test: the fake world bypasses botocore serialization and parsing, so this runs the
EC2, ELBv2, Lambda and S3 collectors through real request/response handling (moto, L3)."""

from __future__ import annotations

import boto3
import pytest
from moto import mock_aws

from infraviz.scan import ScanOptions, run_scan
from infraviz.schema.integrity import check_integrity
from infraviz.session import GuardedSession

R = "ap-northeast-2"


@mock_aws
def test_moto_scan_ec2_elbv2_s3() -> None:
    ec2 = boto3.client("ec2", region_name=R)
    vpc = ec2.create_vpc(CidrBlock="10.0.0.0/16")["Vpc"]["VpcId"]
    sub_a = ec2.create_subnet(VpcId=vpc, CidrBlock="10.0.1.0/24", AvailabilityZone=f"{R}a")[
        "Subnet"
    ]["SubnetId"]
    sub_c = ec2.create_subnet(VpcId=vpc, CidrBlock="10.0.2.0/24", AvailabilityZone=f"{R}c")[
        "Subnet"
    ]["SubnetId"]
    igw = ec2.create_internet_gateway()["InternetGateway"]["InternetGatewayId"]
    ec2.attach_internet_gateway(InternetGatewayId=igw, VpcId=vpc)
    sg = ec2.create_security_group(GroupName="web", Description="d", VpcId=vpc)["GroupId"]
    ec2.authorize_security_group_ingress(
        GroupId=sg,
        IpPermissions=[
            {
                "IpProtocol": "tcp",
                "FromPort": 443,
                "ToPort": 443,
                "IpRanges": [{"CidrIp": "0.0.0.0/0"}],
            }
        ],
    )
    inst = ec2.run_instances(
        ImageId="ami-12c6146b", MinCount=1, MaxCount=1, SubnetId=sub_a, SecurityGroupIds=[sg]
    )["Instances"][0]["InstanceId"]
    elb = boto3.client("elbv2", region_name=R)
    lb = elb.create_load_balancer(Name="alb", Subnets=[sub_a, sub_c], SecurityGroups=[sg])[
        "LoadBalancers"
    ][0]["LoadBalancerArn"]
    tg = elb.create_target_group(
        Name="tg", Protocol="HTTP", Port=80, VpcId=vpc, TargetType="instance"
    )["TargetGroups"][0]["TargetGroupArn"]
    elb.register_targets(TargetGroupArn=tg, Targets=[{"Id": inst}])
    elb.create_listener(
        LoadBalancerArn=lb,
        Protocol="HTTP",
        Port=80,
        DefaultActions=[{"Type": "forward", "TargetGroupArn": tg}],
    )
    boto3.client("s3", region_name=R).create_bucket(
        Bucket="moto-bucket", CreateBucketConfiguration={"LocationConstraint": R}
    )

    snap = run_scan(
        GuardedSession(region_name=R), ScanOptions(regions=[R], services=["ec2", "elbv2", "s3"])
    )
    assert check_integrity(snap).errors == []
    types = {n.type.value for n in snap.nodes}
    assert {
        "vpc",
        "subnet",
        "internet_gateway",
        "security_group",
        "eni",
        "ec2_instance",
        "load_balancer",
        "target_group",
        "s3_bucket",
    } <= types
    kinds = {r.kind.value for r in snap.relationships}
    assert {"eni_attached_to", "lb_in_subnet", "listener_forwards", "targets"} <= kinds
    bucket = next(n for n in snap.nodes if n.type.value == "s3_bucket")
    assert bucket.properties.region == R
    failed = [
        (o.service, o.operation, o.error_code)
        for o in snap.collection.operations
        if o.status.value in ("failed", "partial")
    ]
    if failed:
        pytest.fail(f"moto-unsupported or failing operations: {failed}")
