# RAG Platform Helm chart

This chart renders the four application workloads (doc-service, query-api,
mcp-server and ingest-worker), an in-cluster Redis instance, and an opt-in
evaluation CronJob.

## Configure images and secrets

Set `global.image.registry` and `global.image.tag` to the published image
location. The default workload image names are configurable under
`services`. Create the Kubernetes Secret named by
`global.envSecretName` before starting workloads. It must contain the
environment variables required by `rag_contracts.settings.Settings` and the
service-specific credentials. The chart never stores secret values.

For staging, start with `values-stg.yaml` and override the image tag and
secret name using a private values file or command-line values.

## Render locally

```bash
helm lint deploy/helm/rag-platform
helm template rag-platform deploy/helm/rag-platform -f deploy/helm/rag-platform/values-stg.yaml
```

The eval CronJob is disabled until the eval-runner image and module entrypoint
are published. Enable it only after those artifacts exist.

This chart is a deployment manifest generator only. It does not install or
upgrade a live cluster as part of repository validation.
