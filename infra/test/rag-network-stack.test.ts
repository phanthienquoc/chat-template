import test from "node:test";
import * as cdk from "aws-cdk-lib";
import { Template } from "aws-cdk-lib/assertions";
import { RagNetworkStack } from "../lib/rag-network-stack.js";

test("RagNetwork provisions a two-AZ VPC with one NAT gateway", () => {
  const app = new cdk.App();
  const stack = new RagNetworkStack(app, "RagNetworkTest", {
    stage: "stg",
    env: { account: "111111111111", region: "ap-southeast-1" },
  });
  const template = Template.fromStack(stack);

  template.resourceCountIs("AWS::EC2::VPC", 1);
  template.hasResourceProperties("AWS::EC2::VPC", {
    CidrBlock: "10.40.0.0/16",
    EnableDnsSupport: true,
    EnableDnsHostnames: true,
  });
  template.resourceCountIs("AWS::EC2::Subnet", 4);
  template.resourceCountIs("AWS::EC2::NatGateway", 1);
  template.resourceCountIs("AWS::EC2::InternetGateway", 1);
  template.hasResourceProperties("AWS::EC2::SecurityGroup", {
    SecurityGroupIngress: [],
    SecurityGroupEgress: [],
  });
  template.hasResourceProperties("AWS::EC2::Subnet", {
    MapPublicIpOnLaunch: true,
  });
  template.hasResourceProperties("AWS::EC2::Subnet", {
    MapPublicIpOnLaunch: false,
  });
});

test("RagNetwork exports VPC and subnet identifiers for dependent stacks", () => {
  const app = new cdk.App();
  const stack = new RagNetworkStack(app, "RagNetworkOutputsTest", {
    stage: "dev",
    env: { account: "111111111111", region: "ap-southeast-1" },
  });
  const template = Template.fromStack(stack);
  template.hasOutput("VpcId", {});
  template.hasOutput("PublicSubnetIds", {});
  template.hasOutput("PrivateSubnetIds", {});
  template.hasOutput("NatGatewayCount", {});
});
