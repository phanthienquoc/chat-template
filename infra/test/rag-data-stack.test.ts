import test from "node:test";
import * as cdk from "aws-cdk-lib";
import { Match, Template } from "aws-cdk-lib/assertions";
import { RagDataStack } from "../lib/rag-data-stack.js";
import { RagNetworkStack } from "../lib/rag-network-stack.js";

function createDataTemplate(): Template {
  const app = new cdk.App();
  const network = new RagNetworkStack(app, "Network", {
    stage: "stg",
    env: { account: "111111111111", region: "ap-southeast-1" },
  });
  const data = new RagDataStack(app, "Data", {
    stage: "stg",
    env: { account: "111111111111", region: "ap-southeast-1" },
    vpc: network.vpc,
  });
  data.addDependency(network);
  return Template.fromStack(data);
}

test("RagData provisions encrypted private PostgreSQL with generated credentials", () => {
  const template = createDataTemplate();
  template.resourceCountIs("AWS::RDS::DBInstance", 1);
  template.hasResourceProperties("AWS::RDS::DBInstance", {
    Engine: "postgres",
    MasterUsername: "rag",
    DBInstanceClass: "db.t4g.small",
    PubliclyAccessible: false,
    StorageEncrypted: true,
    MultiAZ: false,
    DeletionProtection: true,
  });
  template.resourceCountIs("AWS::RDS::DBSubnetGroup", 1);
  template.resourceCountIs("AWS::SecretsManager::Secret", 1);
});

test("RagData limits database ingress to a security-group source", () => {
  const template = createDataTemplate();
  template.hasResourceProperties("AWS::EC2::SecurityGroupIngress", {
    IpProtocol: "tcp",
    FromPort: 5432,
    ToPort: 5432,
    SourceSecurityGroupId: Match.anyValue(),
  });
});

test("RagData creates two versioned, encrypted, non-public buckets", () => {
  const template = createDataTemplate();
  template.resourceCountIs("AWS::S3::Bucket", 2);
  template.hasResourceProperties("AWS::S3::Bucket", {
    VersioningConfiguration: { Status: "Enabled" },
    PublicAccessBlockConfiguration: {
      BlockPublicAcls: true,
      BlockPublicPolicy: true,
      IgnorePublicAcls: true,
      RestrictPublicBuckets: true,
    },
    BucketEncryption: Match.anyValue(),
  });
});

test("RagData creates encrypted ingest queue with a bounded DLQ redrive policy", () => {
  const template = createDataTemplate();
  template.resourceCountIs("AWS::SQS::Queue", 2);
  template.hasResourceProperties("AWS::SQS::Queue", Match.objectLike({
    RedrivePolicy: { maxReceiveCount: "5" },
    SqsManagedSseEnabled: true,
  }));
});

test("RagData creates immutable scanned ECR repository", () => {
  const template = createDataTemplate();
  template.resourceCountIs("AWS::ECR::Repository", 1);
  template.hasResourceProperties("AWS::ECR::Repository", {
    ImageTagMutability: "IMMUTABLE",
    ImageScanningConfiguration: { ScanOnPush: true },
    EncryptionConfiguration: [{ EncryptionType: "AES256" }],
  });
});
