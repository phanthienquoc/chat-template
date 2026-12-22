# RAG MVP infrastructure

This CDK application is source-only until a command-capable validation environment is available.

## Current stack boundary

- \`RagNetwork-{stage}\` creates the two-AZ VPC, public/private subnet groups, one NAT gateway and reusable subnet/VPC outputs.
- EKS is deliberately not created here. The EKS cluster construct remains isolated behind the unresolved task 0.5 compatibility spike, as required by ADR-0001 §8.
- Data resources (RDS, S3, SQS, ECR, Cognito, Secrets Manager) and CloudWatch alarms belong in separate stacks/tasks.

## Source validation commands (NOT RUN / DEFERRED)

\`\`\`bash
npm --prefix infra test
npm --prefix infra run synth:stg
\`\`\`

Do not run \`cdk bootstrap\`, \`cdk deploy\`, \`cdk diff\` against an AWS account, or any cloud operation in this phase. \`infra/package-lock.json\` is deferred until a usable Node/npm toolchain is provided.
