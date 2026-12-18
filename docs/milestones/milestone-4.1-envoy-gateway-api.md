# Milestone 4.1: Standardized Ingress Gateway (Envoy Gateway / Kubernetes Gateway API via Argo CD)

* **Status:** Complete & Validated (Envoy Gateway HA Helm Values, GatewayClass, Standardized Gateway, and Argo CD ApplicationSet Configured)
* **Target Environments:** `local-kvm` (Talos KVM), `aws` (AWS EKS), `gcp` (GCP GKE — parity with M3.3 GKE Managed Gateway)
* **Architecture References:** [ADR-0002: Decoupled Monorepo Tiering](../adr/0002-decoupled-monorepo-tiering.md), [ADR-0010: GitOps ApplicationSet & External Secrets Operator](../adr/0010-gitops-applicationset-and-external-secrets-operator.md), [Milestone 3.3: GKE Gateway API & PD CSI](milestone-3.3-gcp-gateway-and-pd-csi.md)
* **Date:** 2026-12-18

---

## 1. Overview & Objective

**Milestone 4.1** kicks off **Phase 4 (Common Kubernetes Platform Services Layer)** by standardizing Layer-7 ingress across all three environments on the **Kubernetes Gateway API (`gateway.networking.k8s.io/v1`)**—replacing legacy `Ingress` annotations with a vendor-neutral routing contract reconciled declaratively by **Argo CD**:

1. **Envoy Gateway Control Plane (`local-kvm` & `aws`):** Deploys `oci://docker.io/envoyproxy/gateway-helm` (`v1.3.0`) in High Availability mode (2 replicas, `PodDisruptionBudget: minAvailable=1`, hostname topology spread, restricted non-root security context) via Argo CD `ApplicationSet`.
2. **Portable Gateway Contract Across All 3 Clouds:** Defines `Gateway/enterprise-ha-gateway` with the exact same HTTP port 80 listener and namespace-selector route isolation (`platform.enterprise-ha.io/gateway-access: "true"`) established in Milestone 3.3 for GCP GKE. Application `HTTPRoute` manifests now work identically across Local KVM, AWS EKS, and GCP GKE.
3. **GitOps Multi-Source Delivery:** `argocd/applicationsets/platform-envoy-gateway.yaml` combines the pinned OCI Helm chart, repo Helm values, and Kustomize `GatewayClass`/`Gateway` manifests under a single Argo CD `ApplicationSet` with `prune: true`, `selfHeal: true`, and `ServerSideApply=true`.

---

## 2. Multi-Cloud Gateway API Parity

| Target Environment | Gateway API Controller | `GatewayClass` | Shared `HTTPRoute` Contract |
| :--- | :--- | :--- | :--- |
| **Local KVM (`local-kvm`)** | Envoy Gateway (`v1.3.0`, Argo CD) | `envoy-gateway` | `enterprise-ha-gateway` (`gateway-access: "true"`) |
| **AWS EKS (`aws`)** | Envoy Gateway (`v1.3.0`, Argo CD) | `envoy-gateway` | `enterprise-ha-gateway` (`gateway-access: "true"`) |
| **GCP GKE (`gcp`)** | GKE Managed Gateway API (M3.3) | `gke-l7-global-external-managed` | `enterprise-ha-gateway` (`gateway-access: "true"`) |

---

## 3. File Layout

* **Platform Layer (`platform/ingress/envoy-gateway/`):**
  * [`values.yaml`](../../platform/ingress/envoy-gateway/values.yaml): HA Helm values (2 replicas, PDB, topology spread, non-root `readOnlyRootFilesystem: true`, `drop: [ALL]`).
  * [`gatewayclass.yaml`](../../platform/ingress/envoy-gateway/gatewayclass.yaml): `GatewayClass/envoy-gateway` (`gateway.envoyproxy.io/gatewayclass-controller`).
  * [`gateway.yaml`](../../platform/ingress/envoy-gateway/gateway.yaml): `Gateway/enterprise-ha-gateway` with namespace-selector route isolation.
  * [`kustomization.yaml`](../../platform/ingress/envoy-gateway/kustomization.yaml): Kustomize bundle for `GatewayClass` and `Gateway`.
* **GitOps Layer (`argocd/`):**
  * [`argocd/applicationsets/platform-envoy-gateway.yaml`](../../argocd/applicationsets/platform-envoy-gateway.yaml): Multi-source Argo CD `ApplicationSet` reconciling Envoy Gateway across `local-kvm` and `aws`.
  * [`argocd/projects/platform-project.yaml`](../../argocd/projects/platform-project.yaml): Scoped `AppProject` permitting `docker.io/envoyproxy`, `envoy-gateway-system`, and `GatewayClass`.
  * Updated `local-kvm` and `aws` overlays (`INGRESS_CLASS=envoy-gateway`).

---

## 4. Verification & Validation

1. **Schema Validation (`kubeconform -strict`):** Validated `GatewayClass`, `Gateway`, and `ApplicationSet/platform-envoy-gateway` against Kubernetes Gateway API (`gateway.networking.k8s.io/v1`) and Argo CD (`argoproj.io/v1alpha1`) CRD schemas.
2. **Kustomize & Unit Tests:** Verified `kubectl kustomize platform/ingress/envoy-gateway`, all three `argocd/overlays/*` overlays, `yamllint`, and `pytest` (`make ci`).
