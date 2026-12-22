# RAG MVP infrastructure

Source-only AWS CDK application for the approved staging architecture.

## Stacks

- RagNetwork-{stage}: two-AZ VPC, public/private-with-egress subnets, one NAT gateway, DNS and restricted default security group.
- RagData-{stage}: private single-AZ PostgreSQL db.t4g.small, generated database credentials in Secrets Manager, versioned raw/processed S3 buckets, encrypted ingest SQS plus DLQ, immutable/scanned ECR repository.
- The data stack exports an application security group for later attachment by the approved workload/cluster construct.

## Deliberate exclusions

- EKS, node groups, LB controller, CSI and IRSA remain gated by task 0.5 compatibility decision (ADR-0001 §8).
- Cognito app-client/resource-server scope configuration remains gated by QA-0017 and task 0.3 issuer verification. No scope mapping or OAuth client is guessed here.
- Observability resources remain a separate F9.6 slice.
- Route 53 zone, ACM certificate and domain remain user-owned.

## Validation (NOT RUN / DEFERRED)

```bash
npm --prefix infra test
npm --prefix infra run synth:stg
```

Do not run CDK bootstrap, AWS-account diff, deploy or any cloud operation in this phase. A lockfile is deferred until a usable Node/npm toolchain is supplied.
