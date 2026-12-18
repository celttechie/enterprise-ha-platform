# Milestone 5.2: Workload Resilience (PDBs, Topology Spread, PodAntiAffinity & Scoped NetworkPolicies)

* **Status:** Complete & Validated (PDBs, Zone/Hostname Topology Spread, PodAntiAffinity, Zero-Trust NetworkPolicies, `kubeconform -strict`, and Live `kind` E2E Verified)
* **Target Environments:** `local-kvm` (Talos KVM / Cilium eBPF), `aws` (AWS EKS Multi-AZ), `gcp` (GCP GKE)
* **Architecture References:** [ADR-0002: Decoupled Monorepo Tiering](../adr/0002-decoupled-monorepo-tiering.md), [Milestone 5.1: Decoupled Microservice Workload](milestone-5.1-decoupled-microservice-workload.md), [Security Architecture Model](../security/security-model.md)
* **Date:** 2026-12-18

---

## 1. Overview & Objective

**Milestone 5.2** hardens `workloads/demo-app` against voluntary disruptions (node drains, Spot reclamations, rolling upgrades) and lateral network movement across all three cloud targets:

1. **PodDisruptionBudgets (`manifests/pdb.yaml`):** Protects `demo-app-api` (`minAvailable: 1`) and `demo-app-worker` (`minAvailable: 1`) so maintenance operations or Spot eviction drains never take down all replicas simultaneously.
2. **Multi-Zone & Multi-Node Distribution (`manifests/api.yaml`, `manifests/worker.yaml`):** Adds `topologySpreadConstraints` across both `topology.kubernetes.io/zone` and `kubernetes.io/hostname` (`maxSkew: 1`, `whenUnsatisfiable: ScheduleAnyway`) plus preferred hostname `podAntiAffinity` (`weight: 100`), balancing replicas across failure domains while remaining schedulable on compact clusters (`kind`).
3. **Scoped Zero-Trust `NetworkPolicy` Isolation (`manifests/networkpolicy.yaml`):**
   - `demo-app-default-deny-ingress`: Baseline namespace isolation allowing intra-namespace pod traffic only.
   - `demo-app-allow-gateway-and-monitoring`: Allows TCP `8080` ingress to `demo-app-api` strictly from `envoy-gateway-system` and `monitoring` namespaces.
   - `demo-app-redis-isolation`: Restricts TCP `6379` ingress on `demo-app-redis` strictly to `demo-app-api` and `demo-app-worker` pods.

---

## 2. File Layout

* [`workloads/demo-app/manifests/pdb.yaml`](../../workloads/demo-app/manifests/pdb.yaml): `demo-app-api-pdb` and `demo-app-worker-pdb` (`policy/v1`).
* [`workloads/demo-app/manifests/networkpolicy.yaml`](../../workloads/demo-app/manifests/networkpolicy.yaml): Three scoped `networking.k8s.io/v1` ingress policies.
* [`workloads/demo-app/manifests/api.yaml`](../../workloads/demo-app/manifests/api.yaml) & [`worker.yaml`](../../workloads/demo-app/manifests/worker.yaml): `topologySpreadConstraints` + `podAntiAffinity`.
* [`workloads/demo-app/kustomization.yaml`](../../workloads/demo-app/kustomization.yaml): Includes `pdb.yaml` and `networkpolicy.yaml` in the Argo CD-reconciled bundle.

---

## 3. Verification & Validation

1. **Schema, Lint & Unit Tests (`make ci` + `kubeconform -strict`):** Validated all rendered `workloads/demo-app` manifests (14 resources including PDBs and NetworkPolicies) with 0 errors and passed `pytest`.
2. **Live `kind` E2E Test (`demo-resilience-e2e`):** Confirmed all pods rolled out cleanly under `PodSecurity: restricted`, both PDBs reported `CURRENT HEALTHY=2` / `ALLOWED DISRUPTIONS=1`, and all three `NetworkPolicy` objects registered without errors.
