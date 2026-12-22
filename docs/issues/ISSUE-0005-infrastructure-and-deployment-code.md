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


## Fresh-master network foundation — PR #41 (2026-12-22) / Nền tảng network fresh-master — PR #41 (2026-12-22)

PR #41 is the current F9.1 network-source candidate, 12 ahead / 0 behind master at review. It adds the CDK app skeleton and isolated VPC/network foundation only. EKS cluster/node groups, load-balancer controller, CSI and IRSA remain excluded until task 0.5's compatibility decision. CDK tests/synth/deploy and cloud operations are NOT RUN / DEFERRED. See QA-0017.

PR #41 là candidate source F9.1, chỉ bổ sung CDK app và VPC/network foundation. Không thêm EKS trước quyết định task 0.5. Không chạy CDK validation hoặc cloud operation.


## Fresh-master F9.1/F9.2 candidate — PR #53 / Candidate F9.1/F9.2 fresh-master — PR #53

PR #53 is the current I1 network/data CDK candidate, refreshed from master `5f150d5bc15acf11fab6f8d4fef99bb29befa985`. It contains ten infra-owned paths: CDK app/context, VPC/network stack, data stack, package metadata and assertion-test source. EKS/node groups/IRSA/LB controller/CSI remain gated by task 0.5; Cognito app-client provisioning, Route53/ACM/domain and F9.6 remain outside this PR. Tests, synth and cloud operations remain NOT RUN / DEFERRED.

PR #53 hiện là candidate CDK network/data của I1, refresh từ master `5f150d5bc15acf11fab6f8d4fef99bb29befa985`. PR chỉ gồm mười path infra: CDK app/context, VPC/network stack, data stack, package metadata và test assertion source. EKS/node groups/IRSA/LB controller/CSI vẫn chờ task 0.5; Cognito app-client, Route53/ACM/domain và F9.6 nằm ngoài PR. Tests, synth và cloud operations vẫn NOT RUN / DEFERRED.
