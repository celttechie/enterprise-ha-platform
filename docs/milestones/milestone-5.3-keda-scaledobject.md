# Milestone 5.3: Event-Driven Autoscaling (`KEDA ScaledObject` 2 → 25 Replicas)

* **Status:** Complete & Validated (Dual-Trigger KEDA `ScaledObject`, `keda` NetworkPolicy Allowance, `kubeconform -strict`, and Live `kind` Queue-Burst Scaling E2E Verified)
* **Target Environments:** `local-kvm` (Talos KVM), `aws` (AWS EKS), `gcp` (GCP GKE)
* **Architecture References:** [ADR-0004: Event-Driven Autoscaling with KEDA](../adr/0004-event-driven-autoscaling-with-keda.md), [Milestone 4.2: Metrics Server & KEDA](milestone-4.2-metrics-server-and-keda.md), [Milestone 4.4: Prometheus & Grafana](milestone-4.4-prometheus-and-grafana.md), [Milestone 5.2: Workload Resilience](milestone-5.2-pdb-affinity-and-netpol.md)
* **Date:** 2026-12-18

---

## 1. Overview & Objective

**Milestone 5.3** completes **Phase 5 (High-Throughput Workload & Autoscaling Tier)** by attaching a dual-trigger **KEDA `ScaledObject`** (`demo-app-worker-scaler`) to `demo-app-worker`, scaling dynamically between **2 and 25 replicas**:

1. **Redis Queue-Depth Trigger (`redis`):** Polls `LLEN jobs` on `demo-app-redis.demo-app.svc.cluster.local:6379` every `10s`, targeting `10` queued jobs per worker replica (`activationListLength: "1"`).
2. **Prometheus Ingestion-Rate Trigger (`prometheus`):** Queries `sum(rate(demo_app_ingest_jobs_total{namespace="demo-app"}[1m]))` from M4.4's Prometheus server (`monitoring`), scaling out when ingestion rate exceeds `20` jobs/sec (`ignoreNullValues: "true"`).
3. **Asymmetric HPA Scaling Behavior:** Fast scale-up (`stabilizationWindowSeconds: 0`, `+100%` every `15s`) to absorb sudden traffic spikes immediately, and smooth scale-down (`stabilizationWindowSeconds: 60`, `-50%` every `30s`) to prevent thrashing.
4. **Zero-Trust NetworkPolicy Update:** Updates `demo-app-redis-isolation` to allow TCP `6379` ingress from the `keda` namespace so KEDA's Redis scaler operates seamlessly under enforcing CNIs (e.g., Cilium eBPF).

---

## 2. File Layout

* [`workloads/demo-app/manifests/scaledobject.yaml`](../../workloads/demo-app/manifests/scaledobject.yaml): `keda.sh/v1alpha1` `ScaledObject` (`minReplicaCount: 2`, `maxReplicaCount: 25`, `redis` + `prometheus` triggers).
* [`workloads/demo-app/manifests/networkpolicy.yaml`](../../workloads/demo-app/manifests/networkpolicy.yaml): Updated `demo-app-redis-isolation` permitting namespace `keda` on port `6379/TCP`.
* [`workloads/demo-app/kustomization.yaml`](../../workloads/demo-app/kustomization.yaml): Includes `manifests/scaledobject.yaml` in the Argo CD-reconciled workload bundle.

---

## 3. Verification & Validation

1. **Schema, Lint & Unit Tests (`make ci` + `kubeconform -strict`):** Validated `ScaledObject/demo-app-worker-scaler` (`keda.sh/v1alpha1`) and all 15 rendered `workloads/demo-app` resources with 0 errors and passed `pytest`.
2. **Live `kind` Queue-Burst Scaling E2E Test (`keda-burst-e2e`):**
   - Installed KEDA `v2.16.1` and applied `workloads/demo-app`.
   - Throttled worker speed (`WORK_MS=3000`) and burst-sent **60 `POST /ingest` requests**.
   - Verified KEDA detected the Redis backlog and automatically scaled `demo-app-worker` from **2** up past the threshold (**>= 4 Ready replicas**).
