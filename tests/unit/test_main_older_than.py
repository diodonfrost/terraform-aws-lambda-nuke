# -*- coding: utf-8 -*-
"""Tests for the older_than handling of the lambda entrypoint."""

import boto3
import pytest
from moto import mock_aws

from package.nuke.main import lambda_handler

AWS_REGION = "eu-west-1"

# Exclude every resource that has a creation date, so only the resources
# without creation date (eip, key_pair, security_group, network_acl) are
# processed by the lambda handler.
RESOURCES_WITH_DATE = (
    "ami,ebs,snapshot,ec2,spot,endpoint,ecr,emr,kafka,autoscaling,dlm,eks,"
    "elasticbeanstalk,elb,dynamodb,elasticache,rds,redshift,cloudwatch,efs,"
    "glacier,s3"
)


def create_resources_without_creation_date(ec2):
    """Create one resource of each type that has no creation date."""
    vpc_id = ec2.describe_vpcs()["Vpcs"][0]["VpcId"]
    return {
        "eip": ec2.allocate_address(Domain="vpc")["AllocationId"],
        "key_pair": ec2.create_key_pair(KeyName="nuke-test")["KeyName"],
        "security_group": ec2.create_security_group(
            GroupName="nuke-test", Description="nuke test", VpcId=vpc_id
        )["GroupId"],
        "network_acl": ec2.create_network_acl(VpcId=vpc_id)["NetworkAcl"][
            "NetworkAclId"
        ],
    }


def list_existing_resources(ec2, resources):
    """Return the resource types that still exist."""
    existing = {
        "eip": [a["AllocationId"] for a in ec2.describe_addresses()["Addresses"]],
        "key_pair": [k["KeyName"] for k in ec2.describe_key_pairs()["KeyPairs"]],
        "security_group": [
            s["GroupId"] for s in ec2.describe_security_groups()["SecurityGroups"]
        ],
        "network_acl": [
            n["NetworkAclId"] for n in ec2.describe_network_acls()["NetworkAcls"]
        ],
    }
    return sorted(key for key, value in resources.items() if value in existing[key])


@pytest.mark.parametrize(
    "older_than, expected_resources",
    [
        ("0d", []),
        ("0h", []),
        ("7d", ["eip", "key_pair", "network_acl", "security_group"]),
        ("10d", ["eip", "key_pair", "network_acl", "security_group"]),
        ("30d", ["eip", "key_pair", "network_acl", "security_group"]),
        ("90d", ["eip", "key_pair", "network_acl", "security_group"]),
        ("100d", ["eip", "key_pair", "network_acl", "security_group"]),
    ],
)
@mock_aws
def test_older_than_resources_without_creation_date(
    monkeypatch, older_than, expected_resources
):
    """Resources without creation date are only nuked when older_than is 0."""
    monkeypatch.setenv("AWS_REGIONS", AWS_REGION)
    monkeypatch.setenv("OLDER_THAN", older_than)
    monkeypatch.setenv("EXCLUDE_RESOURCES", RESOURCES_WITH_DATE)
    ec2 = boto3.client("ec2", region_name=AWS_REGION)
    resources = create_resources_without_creation_date(ec2)

    lambda_handler(None, None)

    assert list_existing_resources(ec2, resources) == expected_resources


@pytest.mark.parametrize("older_than", ["0", "abc", ""])
def test_older_than_invalid_value(monkeypatch, older_than):
    """An invalid older_than value raises an explicit error."""
    monkeypatch.setenv("AWS_REGIONS", AWS_REGION)
    monkeypatch.setenv("OLDER_THAN", older_than)
    monkeypatch.setenv("EXCLUDE_RESOURCES", RESOURCES_WITH_DATE)

    with pytest.raises(ValueError, match="OLDER_THAN"):
        lambda_handler(None, None)
