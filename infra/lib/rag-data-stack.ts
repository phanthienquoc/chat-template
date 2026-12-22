import * as cdk from "aws-cdk-lib";
import { Construct } from "constructs";
import * as ec2 from "aws-cdk-lib/aws-ec2";
import * as ecr from "aws-cdk-lib/aws-ecr";
import * as rds from "aws-cdk-lib/aws-rds";
import * as s3 from "aws-cdk-lib/aws-s3";
import * as sqs from "aws-cdk-lib/aws-sqs";

export interface RagDataStackProps extends cdk.StackProps {
  readonly stage: string;
  readonly vpc: ec2.IVpc;
}

export class RagDataStack extends cdk.Stack {
  public readonly applicationSecurityGroup: ec2.SecurityGroup;
  public readonly database: rds.DatabaseInstance;
  public readonly rawBucket: s3.Bucket;
  public readonly processedBucket: s3.Bucket;
  public readonly ingestQueue: sqs.Queue;
  public readonly ingestDeadLetterQueue: sqs.Queue;
  public readonly imageRepository: ecr.Repository;

  public constructor(scope: Construct, id: string, props: RagDataStackProps) {
    super(scope, id, props);

    this.applicationSecurityGroup = new ec2.SecurityGroup(this, "ApplicationSecurityGroup", {
      vpc: props.vpc,
      description: "Security-group identity for approved RAG workloads accessing private data services",
      allowAllOutbound: true,
    });

    const databaseSecurityGroup = new ec2.SecurityGroup(this, "DatabaseSecurityGroup", {
      vpc: props.vpc,
      description: "PostgreSQL accepts traffic only from the RAG application security group",
      allowAllOutbound: false,
    });
    databaseSecurityGroup.addIngressRule(
      this.applicationSecurityGroup,
      ec2.Port.tcp(5432),
      "PostgreSQL from RAG application workloads only",
    );

    this.database = new rds.DatabaseInstance(this, "RagPostgres", {
      engine: rds.DatabaseInstanceEngine.postgres({
        version: rds.PostgresEngineVersion.VER_16_4,
      }),
      instanceType: ec2.InstanceType.of(ec2.InstanceClass.T4G, ec2.InstanceSize.SMALL),
      vpc: props.vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS },
      securityGroups: [databaseSecurityGroup],
      databaseName: "rag",
      credentials: rds.Credentials.fromGeneratedSecret("rag_app"),
      allocatedStorage: 20,
      maxAllocatedStorage: 100,
      storageEncrypted: true,
      publiclyAccessible: false,
      multiAz: false,
      deletionProtection: true,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    });

    const bucketDefaults: s3.BucketProps = {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      versioned: true,
      objectOwnership: s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    };
    this.rawBucket = new s3.Bucket(this, "RawDocumentsBucket", bucketDefaults);
    this.processedBucket = new s3.Bucket(this, "ProcessedDocumentsBucket", bucketDefaults);

    this.ingestDeadLetterQueue = new sqs.Queue(this, "IngestDeadLetterQueue", {
      encryption: sqs.QueueEncryption.SQS_MANAGED,
      enforceSSL: true,
      retentionPeriod: cdk.Duration.days(14),
    });
    this.ingestQueue = new sqs.Queue(this, "IngestQueue", {
      encryption: sqs.QueueEncryption.SQS_MANAGED,
      enforceSSL: true,
      deadLetterQueue: {
        queue: this.ingestDeadLetterQueue,
        maxReceiveCount: 5,
      },
    });

    this.imageRepository = new ecr.Repository(this, "RagApplicationImages", {
      imageScanOnPush: true,
      imageTagMutability: ecr.TagMutability.IMMUTABLE,
      encryption: ecr.RepositoryEncryption.AES_256,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    });

    new cdk.CfnOutput(this, "DatabaseEndpoint", {
      value: this.database.dbInstanceEndpointAddress,
    });
    new cdk.CfnOutput(this, "DatabaseSecretArn", {
      value: this.database.secret!.secretArn,
      description: "Generated PostgreSQL credentials; never export the secret value",
    });
    new cdk.CfnOutput(this, "ApplicationSecurityGroupId", {
      value: this.applicationSecurityGroup.securityGroupId,
      description: "Attach to approved application workloads when the EKS construct is resolved",
    });
    new cdk.CfnOutput(this, "RawBucketName", { value: this.rawBucket.bucketName });
    new cdk.CfnOutput(this, "ProcessedBucketName", { value: this.processedBucket.bucketName });
    new cdk.CfnOutput(this, "IngestQueueUrl", { value: this.ingestQueue.queueUrl });
    new cdk.CfnOutput(this, "IngestQueueArn", { value: this.ingestQueue.queueArn });
    new cdk.CfnOutput(this, "IngestDeadLetterQueueArn", {
      value: this.ingestDeadLetterQueue.queueArn,
    });
    new cdk.CfnOutput(this, "ImageRepositoryUri", {
      value: this.imageRepository.repositoryUri,
    });
  }
}
