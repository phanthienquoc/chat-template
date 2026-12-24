#!/usr/bin/env node
import * as cdk from "aws-cdk-lib";
import { RagDataStack } from "../lib/rag-data-stack.js";
import { RagNetworkStack } from "../lib/rag-network-stack.js";

const app = new cdk.App();
const stage = String(app.node.tryGetContext("stage") ?? "stg");
if (!["dev", "stg"].includes(stage)) {
  throw new Error("Only dev and stg infrastructure stages are in scope");
}
const env: cdk.Environment = {
  account: process.env.CDK_DEFAULT_ACCOUNT,
  region: process.env.CDK_DEFAULT_REGION ?? "ap-southeast-1",
};
const network = new RagNetworkStack(app, "RagNetwork-" + stage, {
  env,
  stage,
  description: "RAG MVP " + stage + " network foundation; EKS remains isolated",
});
const data = new RagDataStack(app, "RagData-" + stage, {
  env,
  stage,
  vpc: network.vpc,
  description: "RAG MVP " + stage + " durable data services",
});
data.addDependency(network);
cdk.Tags.of(network).add("Project", "rag-platform");
cdk.Tags.of(network).add("Stage", stage);
cdk.Tags.of(data).add("Project", "rag-platform");
cdk.Tags.of(data).add("Stage", stage);
