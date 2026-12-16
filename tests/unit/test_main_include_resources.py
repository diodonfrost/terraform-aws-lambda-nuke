# -*- coding: utf-8 -*-
"""Tests for the include_resources handling of the lambda entrypoint."""

import boto3
import pytest
from moto import mock_aws

from package.nuke.main import lambda_handler

AWS_REGION = "eu-west-1"


def create_resources(ec2, s3):
    """Create resources handled by the lambda handler."""
    vpc_id = ec2.describe_vpcs()["Vpcs"][0]["VpcId"]
    s3.create_bucket(
        Bucket="nuke-test-bucket",
        CreateBucketConfiguration={"LocationConstraint": AWS_REGION},
    )
    return {
        "s3": "nuke-test-bucket",
        "eip": ec2.allocate_address(Domain="vpc")["AllocationId"],
        "key_pair": ec2.create_key_pair(KeyName="nuke-test")["KeyName"],
        "security_group": ec2.create_security_group(
            GroupName="nuke-test", Description="nuke test", VpcId=vpc_id
        )["GroupId"],
    }


def list_existing_resources(ec2, s3, resources):
    """Return the resource types that still exist."""
    existing = {
        "s3": [b["Name"] for b in s3.list_buckets()["Buckets"]],
        "eip": [a["AllocationId"] for a in ec2.describe_addresses()["Addresses"]],
        "key_pair": [k["KeyName"] for k in ec2.describe_key_pairs()["KeyPairs"]],
        "security_group": [
            s["GroupId"] for s in ec2.describe_security_groups()["SecurityGroups"]
        ],
    }
    return sorted(key for key, value in resources.items() if value in existing[key])


@pytest.mark.parametrize(
    "include_resources, exclude_resources, expected_resources",
    [
        ("s3", None, ["eip", "key_pair", "security_group"]),
        ("eip,key_pair", None, ["s3", "security_group"]),
        (" eip , key_pair ", None, ["s3", "security_group"]),
        ("s3,eip,key_pair", "key_pair", ["key_pair", "security_group"]),
    ],
)
@mock_aws
def test_include_resources(
    monkeypatch, include_resources, exclude_resources, expected_resources
):
    """Only the resources listed in INCLUDE_RESOURCES are nuked."""
    monkeypatch.setenv("AWS_REGIONS", AWS_REGION)
    monkeypatch.setenv("OLDER_THAN", "0d")
    monkeypatch.setenv("INCLUDE_RESOURCES", include_resources)
    if exclude_resources:
        monkeypatch.setenv("EXCLUDE_RESOURCES", exclude_resources)
    else:
        monkeypatch.delenv("EXCLUDE_RESOURCES", raising=False)
    ec2 = boto3.client("ec2", region_name=AWS_REGION)
    s3 = boto3.client("s3", region_name=AWS_REGION)
    resources = create_resources(ec2, s3)

    lambda_handler(None, None)

    assert list_existing_resources(ec2, s3, resources) == expected_resources


@mock_aws
def test_include_resources_not_set(monkeypatch):
    """All resources are nuked when INCLUDE_RESOURCES is empty."""
    monkeypatch.setenv("AWS_REGIONS", AWS_REGION)
    monkeypatch.setenv("OLDER_THAN", "0d")
    monkeypatch.setenv("INCLUDE_RESOURCES", "")
    # Some resources are not supported by moto, only keep s3 and the
    # resources without creation date
    monkeypatch.setenv(
        "EXCLUDE_RESOURCES",
        "ami,ebs,snapshot,ec2,spot,endpoint,ecr,emr,kafka,autoscaling,dlm,eks,"
        "elasticbeanstalk,elb,dynamodb,elasticache,rds,redshift,cloudwatch,efs,"
        "glacier",
    )
    ec2 = boto3.client("ec2", region_name=AWS_REGION)
    s3 = boto3.client("s3", region_name=AWS_REGION)
    resources = create_resources(ec2, s3)

    lambda_handler(None, None)

    assert list_existing_resources(ec2, s3, resources) == []


@mock_aws
def test_include_resources_unknown_value(monkeypatch):
    """An unknown resource raises an error before anything is nuked."""
    monkeypatch.setenv("AWS_REGIONS", AWS_REGION)
    monkeypatch.setenv("OLDER_THAN", "0d")
    monkeypatch.setenv("INCLUDE_RESOURCES", "s3,ec22")
    monkeypatch.delenv("EXCLUDE_RESOURCES", raising=False)
    ec2 = boto3.client("ec2", region_name=AWS_REGION)
    s3 = boto3.client("s3", region_name=AWS_REGION)
    resources = create_resources(ec2, s3)

    with pytest.raises(ValueError, match="ec22"):
        lambda_handler(None, None)

    assert list_existing_resources(ec2, s3, resources) == sorted(resources)
