# -*- coding: utf-8 -*-

"""Main entrypoint function for destroy all aws resources."""

import os
import time

from nuke.analytic.emr import NukeEmr
from nuke.analytic.kafka import NukeKafka
from nuke.compute.ami import NukeAmi
from nuke.compute.autoscaling import NukeAutoscaling
from nuke.compute.dlm import NukeDlm
from nuke.compute.ebs import NukeEbs
from nuke.compute.ec2 import NukeEc2
from nuke.compute.ecr import NukeEcr
from nuke.compute.eks import NukeEks
from nuke.compute.elasticbeanstalk import NukeElasticbeanstalk
from nuke.compute.elb import NukeElb
from nuke.compute.key_pair import NukeKeypair
from nuke.compute.snapshot import NukeSnapshot
from nuke.compute.spot import NukeSpot
from nuke.database.dynamodb import NukeDynamodb
from nuke.database.elasticache import NukeElasticache
from nuke.database.rds import NukeRds
from nuke.database.redshift import NukeRedshift
from nuke.governance.cloudwatch import NukeCloudwatch
from nuke.network.eip import NukeEip
from nuke.network.endpoint import NukeEndpoint
from nuke.network.network_acl import NukeNetworkAcl
from nuke.network.security_group import NukeSecurityGroup
from nuke.storage.efs import NukeEfs
from nuke.storage.glacier import NukeGlacier
from nuke.storage.s3 import NukeS3
from nuke.timeparse import timeparse


def lambda_handler(event, context):
    """Main function entrypoint for lambda."""
    exclude_resources = os.getenv("EXCLUDE_RESOURCES", "no_value")
    # Older than date
    older_than = os.getenv("OLDER_THAN", "")
    older_than_delta = timeparse(older_than)
    if older_than_delta is None:
        raise ValueError(
            f"Invalid OLDER_THAN value {older_than!r}, "
            "expected a duration such as '0d', '12h' or '7d'"
        )
    # Convert older_than date to seconds
    older_than_seconds = time.time() - older_than_delta

    aws_regions = os.getenv("AWS_REGIONS").replace(" ", "").split(",")

    _strategy = {
        "ami": NukeAmi,
        "ebs": NukeEbs,
        "snapshot": NukeSnapshot,
        "ec2": NukeEc2,
        "spot": NukeSpot,
        "endpoint": NukeEndpoint,
        "ecr": NukeEcr,
        "emr": NukeEmr,
        "kafka": NukeKafka,
        "autoscaling": NukeAutoscaling,
        "dlm": NukeDlm,
        "eks": NukeEks,
        "elasticbeanstalk": NukeElasticbeanstalk,
        "elb": NukeElb,
        "dynamodb": NukeDynamodb,
        "elasticache": NukeElasticache,
        "rds": NukeRds,
        "redshift": NukeRedshift,
        "cloudwatch": NukeCloudwatch,
        "efs": NukeEfs,
        "glacier": NukeGlacier,
        "s3": NukeS3,
    }

    _strategy_with_no_date = {
        "eip": NukeEip,
        "key_pair": NukeKeypair,
        "security_group": NukeSecurityGroup,
        "network_acl": NukeNetworkAcl,
    }

    # When INCLUDE_RESOURCES is set, only destroy the listed resources
    include_resources = {
        resource.strip()
        for resource in os.getenv("INCLUDE_RESOURCES", "").split(",")
        if resource.strip()
    }
    if include_resources:
        supported_resources = set(_strategy) | set(_strategy_with_no_date)
        unknown_resources = include_resources - supported_resources
        if unknown_resources:
            raise ValueError(
                "Unknown INCLUDE_RESOURCES value(s): "
                f"{', '.join(sorted(unknown_resources))}. "
                f"Supported values: {', '.join(sorted(supported_resources))}"
            )
        _strategy = {
            key: value for key, value in _strategy.items() if key in include_resources
        }
        _strategy_with_no_date = {
            key: value
            for key, value in _strategy_with_no_date.items()
            if key in include_resources
        }

    for aws_region in aws_regions:
        for key, value in _strategy.items():
            if key not in exclude_resources:
                strategy = value(region_name=aws_region)
                strategy.nuke(older_than_seconds)

    # Resources without creation date cannot be compared with older_than,
    # so they are only destroyed when older_than is 0 (e.g. "0d").
    if older_than_delta == 0:
        for aws_region in aws_regions:
            for key, value in _strategy_with_no_date.items():
                if key not in exclude_resources:
                    strategy = value(region_name=aws_region)
                    strategy.nuke()
