# Demo App — Decoupled Microservice Workload (`workloads/demo-app/`)

High-throughput decoupled ingestion platform implemented for **Milestone 5.1**:

```text
Gateway API (HTTPRoute) -> demo-app-api (2 replicas, :8080)
                                |  RPUSH jobs
                                v
                          demo-app-redis (:6379)
                                |  BLPOP jobs
                                v
                          demo-app-worker (2 replicas)
```

---

## Key Capabilities & Integrations

* **Standardized Gateway API (`manifests/httproute.yaml`):** Exposes `demo-app-api:8080` through `Gateway/enterprise-ha-gateway` (compatible with Envoy Gateway on Local KVM/EKS and GKE Managed Gateway).
* **Crossplane Namespace Claim (`crossplane-namespace-claim.yaml`):** Demonstrates self-service provisioning via `PlatformNamespace` (`gatewayAccess: "true"`, `podSecurityStandard: restricted`).
* **External Secrets Operator (ESO):** `demo-app-api` and `demo-app-worker` consume optional runtime credentials from `Secret/demo-app-runtime-secret` (synced by ESO `ExternalSecret`).
* **Prometheus Observability (`manifests/servicemonitor.yaml`):** `GET /metrics` exposes `demo_app_http_requests_total`, `demo_app_ingest_jobs_total`, and `demo_app_redis_queue_depth`, scraped every 15s.
* **PodSecurity `restricted`:** All three Deployments (`redis`, `api`, `worker`) enforce `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `seccompProfile: RuntimeDefault`, and `capabilities.drop: [ALL]`.
* **Argo CD GitOps Delivery:** Reconciled across `local-kvm`, `aws`, and `gcp` by `argocd/applicationsets/workloads-demo-app.yaml`.

---

## Quick Verification

```bash
# Render Kustomize bundle (zero-registry-push runtime)
kubectl kustomize workloads/demo-app

# Build production container image (optional)
docker build -t enterprise-ha/demo-app:latest workloads/demo-app

# Test API ingestion & Prometheus metrics after port-forwarding svc/demo-app-api 18080:8080
curl -sf http://127.0.0.1:18080/healthz
curl -sf -X POST -d '{"order_id":"demo-001"}' http://127.0.0.1:18080/ingest
curl -sf http://127.0.0.1:18080/metrics
```
