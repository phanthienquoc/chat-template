#!/usr/bin/env node
import * as cdk from "aws-cdk-lib";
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
  description: "RAG MVP " + stage + " network foundation; no EKS resources in this stack",
});

cdk.Tags.of(network).add("Project", "rag-platform");
cdk.Tags.of(network).add("Stage", stage);
