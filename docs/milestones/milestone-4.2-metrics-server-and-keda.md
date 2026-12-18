# Milestone 4.2: Metrics Server & KEDA (Event-Driven Autoscaling) via Argo CD

* **Status:** Complete & Validated (HA Helm Values, Argo CD ApplicationSets, kubeconform Schema Checks, and Live `kind` KEDA E2E Verified)
* **Target Environments:** `local-kvm` (Metrics Server + KEDA), `aws` (Metrics Server + KEDA), `gcp` (GKE Native Metrics Server + KEDA)
* **Architecture References:** [ADR-0004: Event-Driven Autoscaling with KEDA](../adr/0004-event-driven-autoscaling-with-keda.md), [ADR-0010: GitOps ApplicationSet & External Secrets Operator](../adr/0010-gitops-applicationset-and-external-secrets-operator.md)
* **Date:** 2026-12-18

---

## 1. Overview & Objective

**Milestone 4.2** establishes the horizontal autoscaling tier across all three clusters via **Argo CD `ApplicationSet`**:

1. **Kubernetes Metrics Server (`v3.12.2`):** Deployed in High Availability mode (2 replicas, `PodDisruptionBudget: minAvailable=1`, hostname topology spread, 15s metric resolution) to `local-kvm` and `aws` (GCP GKE includes Metrics Server natively).
2. **KEDA Operator (`v2.16.1`):** Deployed in High Availability mode across all three targets (`local-kvm`, `aws`, `gcp`) with 2 replicas each for `operator`, `metricsServer`, and `webhooks`, per-component `PodDisruptionBudget`s, and **Prometheus `/metrics` endpoints enabled** so M4.4 (Prometheus & Grafana) can scrape KEDA scaler telemetry directly.
3. **GitOps Reconciliation:** Both components are delivered via multi-source Argo CD `ApplicationSet`s with `prune: true`, `selfHeal: true`, and `ServerSideApply=true`.

---

## 2. File Layout

* **Platform Layer (`platform/autoscaling/`):**
  * [`platform/autoscaling/metrics-server/values.yaml`](../../platform/autoscaling/metrics-server/values.yaml): HA Metrics Server Helm values (`v3.12.2`).
  * [`platform/autoscaling/keda/values.yaml`](../../platform/autoscaling/keda/values.yaml): HA KEDA Helm values (`v2.16.1`) with PDBs and Prometheus metrics enabled.
* **GitOps Layer (`argocd/`):**
  * [`argocd/applicationsets/platform-metrics-server.yaml`](../../argocd/applicationsets/platform-metrics-server.yaml): Multi-source Argo CD `ApplicationSet` targeting `local-kvm` and `aws`.
  * [`argocd/applicationsets/platform-keda.yaml`](../../argocd/applicationsets/platform-keda.yaml): Multi-source Argo CD `ApplicationSet` targeting `local-kvm`, `aws`, and `gcp`.
  * [`argocd/projects/platform-project.yaml`](../../argocd/projects/platform-project.yaml): Scoped `AppProject` permitting Metrics Server & KEDA Helm repos, `keda`/`kube-system` namespaces, `APIService`, and `ClusterTriggerAuthentication`.

---

## 3. Verification & Validation

1. **Schema & Lint Validation (`make ci` + `kubeconform -strict`):** Validated `platform-metrics-server.yaml`, `platform-keda.yaml`, `platform-project.yaml`, and Helm values with `yamllint`, `kubeconform`, and `pytest`.
2. **Live `kind` E2E Test (`keda-e2e`):** Installed `kedacore/keda` (`v2.16.1`) using unmodified `platform/autoscaling/keda/values.yaml`, verified all HA pods (`operator`, `metrics-apiserver`, `admission-webhooks`) + PDBs reached Ready, applied a `ScaledObject` targeting a test Deployment, and confirmed KEDA automatically generated an HPA and scaled replicas.
