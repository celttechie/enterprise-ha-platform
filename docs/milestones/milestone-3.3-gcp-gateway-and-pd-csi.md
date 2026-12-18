# Milestone 3.3: GKE Gateway API & GCP Compute Persistent Disk CSI Driver

* **Status:** Complete & Validated (OpenTofu Gateway API Channel, PD CSI Driver Config, StorageClass, and Gateway Manifest Configured)
* **Target Environment:** `gcp` (GCP GKE Zonal Free Tier / GKE Gateway API / Compute PD CSI Driver)
* **Architecture References:** [ADR-0002: Decoupled Monorepo Tiering](../adr/0002-decoupled-monorepo-tiering.md), [ADR-0003: Multi-Cloud Abstraction and Spot Cost Guardrails](../adr/0003-multi-cloud-abstraction-and-spot-cost-guardrails.md), [Security Architecture Model](../security/security-model.md)
* **Date:** 2026-12-18

---

## 1. Overview & Objective

**Milestone 3.3** completes **Phase 3 (Ephemeral GCP GKE Module: Parity & Free Tier)** by achieving full platform ingress and storage parity with AWS EKS (Milestone 2.3) and Local KVM (Milestone 1.3):

1. **Kubernetes-Native Layer 7 Ingress (GKE Gateway API):** Enables the GKE-managed Gateway API (`CHANNEL_STANDARD`) directly in `google_container_cluster.primary` and provisions an external global Layer-7 `Gateway` (`gke-l7-global-external-managed`) with namespace-selector route isolation (`platform.enterprise-ha.io/gateway-access: "true"`).
2. **Dynamic Block Storage (GCP Compute Persistent Disk CSI Driver):** Exposes `enable_pd_csi_driver` in the OpenTofu module (enabled by default) and defines a default `pd-balanced-rwo` `StorageClass` (`pd.csi.storage.gke.io`) with `WaitForFirstConsumer` topology-aware binding and online volume expansion.
3. **Unified Deployment Interface:** Extends `make deploy-platform TARGET=gcp` to fetch GKE cluster credentials and apply both the `pd-balanced-rwo` StorageClass and `enterprise-ha-gateway` manifest.

---

## 2. Architecture & File Layout

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                    GCP GKE PLATFORM SERVICES (M3.3)                         │
├─────────────────────────────────────────────────────────────────────────────┤
│ 1. GKE Managed Gateway API (platform/ingress/gke-gateway/gateway.yaml)      │
│    • Cluster addon: gateway_api_config { channel = "CHANNEL_STANDARD" }     │
│    • GatewayClass: gke-l7-global-external-managed (Global External ALB)     │
│    • Route Isolation: Selector (platform.enterprise-ha.io/gateway-access)   │
├─────────────────────────────────────────────────────────────────────────────┤
│ 2. GCP Compute PD CSI Driver (platform/storage/gcp-pd-csi/storageclass.yaml)│
│    • Cluster addon: gce_persistent_disk_csi_driver_config { enabled = true }│
│    • Default StorageClass: pd-balanced-rwo (pd.csi.storage.gke.io)          │
│    • Volume Binding: WaitForFirstConsumer + allowVolumeExpansion: true      │
└─────────────────────────────────────────────────────────────────────────────┘
```

* **Tier 1 OpenTofu (`infra/modules/gcp-gke/` & `infra/environments/gcp/`):**
  * `cluster.tf`: Adds `gateway_api_config { channel = var.gateway_api_channel }` and parameterizes `gce_persistent_disk_csi_driver_config { enabled = var.enable_pd_csi_driver }`.
  * `variables.tf` & `outputs.tf`: Exposes and validates `gateway_api_channel` (`CHANNEL_STANDARD` | `CHANNEL_DISABLED`) and `enable_pd_csi_driver` (`true`), exporting `gateway_api_channel` and `pd_csi_driver_enabled`.
* **Tier 2 Platform Manifests (`platform/`):**
  * [`platform/storage/gcp-pd-csi/storageclass.yaml`](../../platform/storage/gcp-pd-csi/storageclass.yaml): Default `pd-balanced-rwo` StorageClass using `pd.csi.storage.gke.io`.
  * [`platform/ingress/gke-gateway/gateway.yaml`](../../platform/ingress/gke-gateway/gateway.yaml): `gateway.networking.k8s.io/v1` `Gateway` (`enterprise-ha-gateway`) bound to `gke-l7-global-external-managed`.
* **Operations (`Makefile`):**
  * Extended `make deploy-platform TARGET=gcp` to configure `kubeconfig` via `gcloud container clusters get-credentials` and apply both manifests.

---

## 3. Multi-Cloud Parity Matrix (Phase 1–3 Complete)

| Capability | Local KVM (`local-kvm`) | AWS EKS (`aws`) | GCP GKE (`gcp`) |
| :--- | :--- | :--- | :--- |
| **Ingress / Layer 7** | Cilium eBPF + Control Plane VIP | AWS Load Balancer Controller (ALB/NLB) | GKE Managed Gateway API (`gke-l7-global-external-managed`) |
| **Dynamic Block CSI** | Longhorn (`longhorn`, 3x replica) | Amazon EBS CSI (`gp3-encrypted`, KMS) | GCP Compute PD CSI (`pd-balanced-rwo`) |
| **Workload Identity** | Talos mTLS / Isolated Bridge | EKS Pod Identity / IRSA | GKE Workload Identity (`GKE_METADATA`) |
| **Deploy Command** | `make deploy-platform TARGET=local-kvm` | `make deploy-platform TARGET=aws` | `make deploy-platform TARGET=gcp` |

---

## 4. Verification & Validation

1. **OpenTofu Validation:** `tofu fmt -check -recursive infra/`, `tofu init -backend=false`, and `tofu validate` on `infra/environments/gcp` passed with exit code 0.
2. **YAML & Schema Validation:** `yamllint` passed with 0 errors/warnings across `platform/storage/gcp-pd-csi/storageclass.yaml` and `platform/ingress/gke-gateway/gateway.yaml`.
3. **Automated Regression Tests:** Updated `tests/test_sanity.py` to assert all M3.3 directories, manifests, and milestone documentation exist; `make ci` passed all checks and unit tests.
