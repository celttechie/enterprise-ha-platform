# Milestone 5.1: Decoupled Microservice Workload (API + Redis Queue + Worker Pool)

* **Status:** Complete & Validated (Python Stdlib API/Worker, Redis Queue, Gateway API `HTTPRoute`, `ServiceMonitor`, Crossplane Claim, Argo CD `ApplicationSet`, `kubeconform -strict`, and Live `kind` `PodSecurity: restricted` E2E Verified)
* **Target Environments:** `local-kvm` (Talos KVM), `aws` (AWS EKS), `gcp` (GCP GKE)
* **Architecture References:** [ADR-0002: Decoupled Monorepo Tiering](../adr/0002-decoupled-monorepo-tiering.md), [ADR-0009: Crossplane Control Plane Boundary with OpenTofu](../adr/0009-crossplane-control-plane-boundary-with-opentofu.md), [ADR-0010: GitOps ApplicationSet & External Secrets Operator](../adr/0010-gitops-applicationset-and-external-secrets-operator.md)
* **Date:** 2026-12-18

---

## 1. Overview & Objective

**Milestone 5.1** kicks off **Phase 5 (High-Throughput Workload & Autoscaling Tier)** by packaging a production-hardened, decoupled ingestion microservice (`workloads/demo-app/`) that ties together every layer built in Phases 1–4:

```text
Gateway API (HTTPRoute) -> demo-app-api (2 replicas, :8080)
                                |  RPUSH jobs
                                v
                          demo-app-redis (:6379)
                                |  BLPOP jobs
                                v
                          demo-app-worker (2 replicas)
```

1. **Crossplane XRD Schema Evolution:** Extended `XPlatformNamespace` (`gatewayAccess: "true" | "false"`, default `"false"`) and its Pipeline Composition to propagate `platform.enterprise-ha.io/gateway-access`, allowing `demo-app` to self-service both hardened namespace isolation and shared Gateway API routing via [`crossplane-namespace-claim.yaml`](../../workloads/demo-app/crossplane-namespace-claim.yaml).
2. **Standardized Layer-7 Routing (`HTTPRoute`):** Exposes `demo-app-api:8080` through `Gateway/enterprise-ha-gateway`—portable across Envoy Gateway (`local-kvm`, `aws`) and GKE Managed Gateway (`gcp`).
3. **Strict `PodSecurity: restricted` Posture:** All three Deployments (`redis`, `api`, `worker`) enforce `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `seccompProfile: RuntimeDefault`, and `capabilities.drop: [ALL]`.
4. **ESO & Prometheus Observability:** API and Worker consume optional runtime secrets from ESO's `demo-app-runtime-secret`, and `GET /metrics` exposes `demo_app_http_requests_total`, `demo_app_ingest_jobs_total`, and `demo_app_redis_queue_depth` scraped every 15s by `ServiceMonitor/demo-app-metrics`.
5. **Argo CD GitOps Delivery:** Reconciled across `local-kvm`, `aws`, and `gcp` by `argocd/applicationsets/workloads-demo-app.yaml`.

---

## 2. File Layout

* **Application Source & Container (`workloads/demo-app/`):**
  * [`src/api.py`](../../workloads/demo-app/src/api.py): Stdlib-only threaded HTTP ingestion API (`/healthz`, `/ingest`, `/metrics`) speaking raw Redis RESP.
  * [`src/worker.py`](../../workloads/demo-app/src/worker.py): Stdlib-only resilient Redis queue worker (`BLPOP jobs 5`, graceful `SIGTERM`/`SIGINT`).
  * [`Dockerfile`](../../workloads/demo-app/Dockerfile): Non-root (`USER 10001`) `python:3.12-alpine` container image.
  * [`crossplane-namespace-claim.yaml`](../../workloads/demo-app/crossplane-namespace-claim.yaml): `PlatformNamespace` claim requesting `restricted` PSA and `gatewayAccess: "true"`.
* **Kubernetes & GitOps Manifests:**
  * [`manifests/`](../../workloads/demo-app/manifests/namespace.yaml): `Namespace`, `redis`, `api`, `worker`, `HTTPRoute`, and `ServiceMonitor`.
  * [`kustomization.yaml`](../../workloads/demo-app/kustomization.yaml): `configMapGenerator` for zero-registry-push runtime deployment.
  * [`argocd/applicationsets/workloads-demo-app.yaml`](../../argocd/applicationsets/workloads-demo-app.yaml): Multi-cluster Argo CD `ApplicationSet` (`local-kvm`, `aws`, `gcp`).

---

## 3. Verification & Validation

1. **Schema, Lint & Unit Tests (`make ci` + `kubeconform -strict`):** Validated rendered `workloads/demo-app` manifests (including `HTTPRoute` & `ServiceMonitor` CRDs), Crossplane `gatewayAccess` XRD evolution, `flake8` across `api.py`/`worker.py`, and `pytest`.
2. **Live `kind` E2E Test (`demo-app-e2e`):**
   - Deployed `workloads/demo-app` into a real `PodSecurity: restricted` namespace (1/1 `redis`, 2/2 `api`, 2/2 `worker` Ready).
   - Verified `GET /healthz` (`HTTP 200`), `POST /ingest` (`HTTP 202`, `{"order_id": "e2e-001"}`), `GET /metrics` (`demo_app_ingest_jobs_total 1`), and worker logs showing `Processed job` with `e2e-001`.
