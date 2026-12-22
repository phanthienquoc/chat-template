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

## Current-master reconciliation — 2026-12-22 / Đối chiếu master hiện tại — 2026-12-22

The initial status is partially stale: Helm chart files and staging values are present under deploy/helm/rag-platform on current master. F9.3 is implementation-present but render/acceptance-pending; eval image/entrypoint completeness and Helm rendering have not been verified.

Trạng thái ban đầu đã cũ một phần: Helm chart và staging values đã có trong deploy/helm/rag-platform trên master. F9.3 có implementation nhưng chờ render/acceptance; chưa xác minh eval image/entrypoint và Helm rendering.

- **Remaining implementation:** no infra/ CDK application is present on current master. F9.1/F9.2/F9.6 remain open.
- **Implementer 1 owns odd tasks:** isolate EKS cluster construct behind its own stack and continue independent network/data/observability work. F9.1's EKS-specific piece waits on the 0.5 construct compatibility spike; this must not block independent CDK network, data or Helm work.
- No CDK deploy/bootstrap, cloud provisioning, Helm install/upgrade, image push or production migration.
- Validation remains NOT RUN / DEFERRED. See [ADR-0001](../architecture/ADR-0001-unblock-contracts.md), §8.


## Implementer 1 source update — 2026-12-22 / Cập nhật source Implementer 1 — 2026-12-22

A first isolated CDK source slice is authored on branch \`feat/rag-mvp-implementer-1-f9-1-network-master-refresh\`:

- Added the TypeScript CDK application skeleton under \`infra/\`.
- Added \`RagNetworkStack\`: VPC \`10.40.0.0/16\`, two AZs, public and private-with-egress subnet groups, one NAT gateway, DNS support/hostnames, restricted default security group and reusable VPC/subnet outputs.
- Added CDK assertion test source for VPC CIDR/DNS, four subnets, one NAT gateway, internet gateway, default security-group restrictions and output contract.
- Deliberately did not create EKS, node groups, LB controller, CSI or IRSA. Those remain isolated behind task 0.5 compatibility decision, as ADR-0001 §8 requires.
- No data stack (RDS/S3/SQS/ECR/Cognito/Secrets) or observability stack is included in this slice.

**Dependency/toolchain boundary:** source uses \`aws-cdk-lib@2.279.0\` and CDK CLI \`2.1151.0\` (latest published versions checked 2026-12-22). No \`infra/package-lock.json\` is generated because there is no runnable Node/npm environment. \`npm --prefix infra test\` and \`npm --prefix infra run synth:stg\` are NOT RUN / DEFERRED. No AWS bootstrap, CDK diff, synth, deploy or cloud operation was executed.

F9.1 remains partial until EKS construct decision is resolved and network stack source is reviewed. F9.2/F9.6 remain open.
