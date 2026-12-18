# Milestone 4.4: Observability Stack (Prometheus & Grafana via Argo CD)

* **Status:** Complete & Validated (Helm Values, Auto-Loaded Dashboard ConfigMap, KEDA ServiceMonitor, Argo CD ApplicationSet, kubeconform CRD Validation, and Live `kind` E2E Verified)
* **Target Environments:** `local-kvm` (Talos KVM), `aws` (AWS EKS), `gcp` (GCP GKE)
* **Architecture References:** [ADR-0002: Decoupled Monorepo Tiering](../adr/0002-decoupled-monorepo-tiering.md), [ADR-0004: Event-Driven Autoscaling with KEDA](../adr/0004-event-driven-autoscaling-with-keda.md), [ADR-0010: GitOps ApplicationSet & External Secrets Operator](../adr/0010-gitops-applicationset-and-external-secrets-operator.md)
* **Date:** 2026-12-18

---

## 1. Overview & Objective

**Milestone 4.4** completes **Phase 4 (Common Kubernetes Platform Services Layer)** by deploying a unified **Prometheus & Grafana (`kube-prometheus-stack` `67.9.0`)** observability stack across all three environments via **Argo CD**:

1. **Cluster-Wide Prometheus Scraping:** Configures 15s scrape/evaluation intervals, 7-day retention, and unrestricted `ServiceMonitor`/`PodMonitor`/`PrometheusRule` selectors (`*SelectorNilUsesHelmValues: false`) so platform components across every namespace are discovered automatically. Managed control-plane scrapes (`kubeEtcd`, `kubeControllerManager`, `kubeScheduler`, `kubeProxy`) are disabled for clean portability across EKS, GKE, Talos, and `kind`.
2. **Pre-Configured HA & Autoscaling Grafana Dashboard:** Delivers `ConfigMap/enterprise-ha-autoscaling-dashboard` labeled `grafana_dashboard: "1"`, auto-loaded by the Grafana sidecar across all namespaces. Tracks Ready Kubernetes Nodes, Active KEDA ScaledObjects, Available Workload Replicas (`demo-app`), and CloudNative-PG cluster health & replication lag.
3. **KEDA Metrics Integration & Zero Plaintext Secrets:** Ships `ServiceMonitor/keda-metrics` scraping `keda` operator metrics (`port: metricsservice`, `/metrics`, 15s interval) and configures Grafana admin credentials strictly through `existingSecret: grafana-admin-credentials` (synced by External Secrets Operator).

---

## 2. File Layout

* **Platform Layer (`platform/observability/`):**
  * [`platform/observability/kube-prometheus-stack/values.yaml`](../../platform/observability/kube-prometheus-stack/values.yaml): Production Helm values (`67.9.0`) for Prometheus, Alertmanager, and Grafana with ESO secret reference and dashboard sidecar.
  * [`platform/observability/dashboards/ha-autoscaling-dashboard-cm.yaml`](../../platform/observability/dashboards/ha-autoscaling-dashboard-cm.yaml): `ConfigMap` containing `enterprise-ha-overview.json` (4-panel HA, KEDA, and CNPG dashboard).
  * [`platform/observability/monitors/keda-servicemonitor.yaml`](../../platform/observability/monitors/keda-servicemonitor.yaml): `monitoring.coreos.com/v1` `ServiceMonitor` targeting the `keda` namespace.
  * [`platform/observability/kustomization.yaml`](../../platform/observability/kustomization.yaml): Kustomize bundle applying the dashboard and ServiceMonitor manifests.
* **GitOps Layer (`argocd/`):**
  * [`argocd/applicationsets/platform-observability.yaml`](../../argocd/applicationsets/platform-observability.yaml): Multi-source Argo CD `ApplicationSet` deploying `kube-prometheus-stack` and `platform/observability` to `monitoring` across `local-kvm`, `aws`, and `gcp`.
  * [`argocd/projects/platform-project.yaml`](../../argocd/projects/platform-project.yaml): Scoped `AppProject` permitting `https://prometheus-community.github.io/helm-charts` and the `monitoring` namespace.

---

## 3. Verification & Validation

1. **Schema & Lint Validation (`make ci` + `kubeconform -strict`):** Validated `platform-observability.yaml`, `ha-autoscaling-dashboard-cm.yaml`, and `keda-servicemonitor.yaml` (`monitoring.coreos.com/v1`) against Kubernetes & Datree CRD catalogs, `yamllint`, and `pytest`.
2. **Live `kind` E2E Test (`obs-e2e`):**
   - Installed `prometheus-community/kube-prometheus-stack` (`67.9.0`) using unmodified `platform/observability/kube-prometheus-stack/values.yaml` with an ephemeral `grafana-admin-credentials` Secret.
   - Applied `kubectl apply -k platform/observability` and confirmed `ServiceMonitor/keda-metrics` registered cleanly.
   - Verified Prometheus `/-/ready` returned HTTP 200, Grafana `/api/health` returned HTTP 200, and Grafana `/api/search` auto-loaded the **Enterprise HA & Autoscaling Overview** dashboard (`uid: enterprise-ha-overview`).
