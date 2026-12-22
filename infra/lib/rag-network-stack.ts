import * as cdk from "aws-cdk-lib";
import { Construct } from "constructs";
import * as ec2 from "aws-cdk-lib/aws-ec2";

export interface RagNetworkStackProps extends cdk.StackProps {
  readonly stage: "dev" | "stg" | string;
}

export class RagNetworkStack extends cdk.Stack {
  public readonly vpc: ec2.IVpc;

  public constructor(
    scope: Construct,
    id: string,
    props: RagNetworkStackProps,
  ) {
    super(scope, id, props);

    const vpc = new ec2.Vpc(this, "RagVpc", {
      ipAddresses: ec2.IpAddresses.cidr("10.40.0.0/16"),
      maxAzs: 2,
      natGateways: 1,
      enableDnsSupport: true,
      enableDnsHostnames: true,
      restrictDefaultSecurityGroup: true,
      subnetConfiguration: [
        {
          name: "Public",
          subnetType: ec2.SubnetType.PUBLIC,
          cidrMask: 24,
        },
        {
          name: "Private",
          subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS,
          cidrMask: 20,
        },
      ],
    });
    this.vpc = vpc;

    new cdk.CfnOutput(this, "VpcId", {
      value: vpc.vpcId,
      description: "RAG MVP VPC ID for dependent CDK stacks",
      exportName: props.stage + "-RagVpcId",
    });
    new cdk.CfnOutput(this, "PublicSubnetIds", {
      value: vpc.publicSubnets.map((subnet) => subnet.subnetId).join(","),
      description: "Public subnet IDs for the ALB layer",
    });
    new cdk.CfnOutput(this, "PrivateSubnetIds", {
      value: vpc.privateSubnets.map((subnet) => subnet.subnetId).join(","),
      description: "Private subnet IDs for EKS/data stacks",
    });
    new cdk.CfnOutput(this, "NatGatewayCount", {
      value: "1",
      description: "Single NAT gateway as specified by the staging architecture",
    });
  }
}
