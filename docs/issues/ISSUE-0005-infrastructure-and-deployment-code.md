# ISSUE-0005 — CDK, Helm and infrastructure validation are not implemented

- **Status:** Open
- **Severity:** High
- **Affected area:** F9 infrastructure and CI

## Observation

Local Docker Compose dependencies and the initial PostgreSQL schema are present. The AWS CDK stacks, EKS managed node group and IRSA, RDS/S3/SQS/Cognito/ECR/Secrets Manager resources, Helm charts, observability resources and CDK assertion tests remain incomplete.

## Required work

1. Implement CDK network, cluster, data and observability stacks according to `docs/external/diagrams/rag-infra-components.drawio`.
2. Implement Helm charts and stage values for the four services, Redis and eval runner.
3. Add CDK assertions and Helm template tests.
4. Generate and commit `infra/package-lock.json` and `uv.lock` from a usable local toolchain.
5. Validate with `cdk synth`, CDK tests and `helm template` only.

## Guardrails

No `cdk deploy`, AWS bootstrap, cloud resource provisioning, Helm install/upgrade against a real cluster, image push, production migration or deployment/release action.
