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


## Bản tiếng Việt

- **Trạng thái:** Đang mở.
- **Mức độ:** Cao.
- **Phạm vi ảnh hưởng:** Hạ tầng và quy trình CI.

### Hiện trạng
Docker Compose local và schema PostgreSQL ban đầu đã có. AWS CDK stacks, EKS managed node group/IRSA, tài nguyên RDS/S3/SQS/Cognito/ECR/Secrets Manager, Helm charts, observability và CDK assertion tests vẫn chưa hoàn thành.

### Công việc cần làm
1. Xây dựng CDK network, cluster, data và observability stacks theo sơ đồ `docs/external/diagrams/rag-infra-components.drawio`.
2. Xây dựng Helm charts và stage values cho bốn service, Redis và eval runner.
3. Thêm CDK assertions và Helm template tests.
4. Tạo/commit `infra/package-lock.json` và `uv.lock` khi có toolchain phù hợp.
5. Chỉ xác thực bằng `cdk synth`, CDK tests và `helm template`.

### Ràng buộc
Không chạy `cdk deploy`, AWS bootstrap, provision cloud, Helm install/upgrade vào cluster thật, push image, migration production hoặc release/deployment action.
