# Milestone 4.3: CloudNative-PG (HA PostgreSQL Operator & Automated Failover via Argo CD)

* **Status:** Complete & Validated (HA Operator Helm Values, 3-Instance PostgreSQL 16 Cluster Manifest, Argo CD ApplicationSet, kubeconform CRD Validation, and Live `kind` Failover E2E Verified)
* **Target Environments:** `local-kvm` (Longhorn CSI), `aws` (EBS `gp3-encrypted` CSI), `gcp` (Compute PD `pd-balanced-rwo` CSI)
* **Architecture References:** [ADR-0002: Decoupled Monorepo Tiering](../adr/0002-decoupled-monorepo-tiering.md), [ADR-0010: GitOps ApplicationSet & External Secrets Operator](../adr/0010-gitops-applicationset-and-external-secrets-operator.md)
* **Date:** 2026-12-18

---

## 1. Overview & Objective

**Milestone 4.3** delivers a production-grade, Kubernetes-native High Availability relational database tier across all three clouds using **CloudNative-PG (`v0.23.2`)** reconciled via **Argo CD**:

1. **HA Operator Control Plane:** Deploys `cloudnative-pg/cloudnative-pg` (`0.23.2`) in High Availability mode (2 replicas with hostname pod anti-affinity) across `local-kvm`, `aws`, and `gcp` via `ApplicationSet/platform-cnpg`.
2. **3-Instance PostgreSQL 16 Cluster (`enterprise-ha-postgres`):** Runs 1 primary + 2 synchronous/streaming replicas with `primaryUpdateStrategy: unsupervised`, pod anti-affinity across worker nodes, and automatic primary promotion on primary pod/node failure.
3. **Zero Plaintext Credentials in Git:** Bootstraps database owner credentials from an **External Secrets Operator** managed Kubernetes Secret (`demo-app-db-credentials`), leveraging each cluster's default CSI `StorageClass` (`longhorn`, `gp3-encrypted`, `pd-balanced-rwo`).

---

## 2. File Layout

* **Platform Layer (`platform/storage/cnpg/`):**
  * [`platform/storage/cnpg/values.yaml`](../../platform/storage/cnpg/values.yaml): HA CloudNative-PG operator Helm values (`v0.23.2`).
  * [`platform/storage/cnpg/cluster-ha.yaml`](../../platform/storage/cnpg/cluster-ha.yaml): 3-instance PostgreSQL 16 `Cluster` (`postgresql.cnpg.io/v1`) with unsupervised failover and ESO bootstrap secret reference.
* **GitOps Layer (`argocd/`):**
  * [`argocd/applicationsets/platform-cnpg.yaml`](../../argocd/applicationsets/platform-cnpg.yaml): Multi-source Argo CD `ApplicationSet` deploying CloudNative-PG to `cnpg-system` across `local-kvm`, `aws`, and `gcp`.
  * [`argocd/projects/platform-project.yaml`](../../argocd/projects/platform-project.yaml): Scoped `AppProject` permitting `https://cloudnative-pg.github.io/charts` and `cnpg-system`.

---

## 3. Verification & Validation

1. **Schema & Lint Validation (`make ci` + `kubeconform -strict`):** Validated `Cluster/enterprise-ha-postgres` (`postgresql.cnpg.io/v1`) and `ApplicationSet/platform-cnpg` against Datree's CRD catalog and `pytest`.
2. **Live `kind` Primary Failover E2E Test (`cnpg-e2e`):**
   - Installed CloudNative-PG operator `v0.23.2` using unmodified `platform/storage/cnpg/values.yaml` (2/2 operator replicas Ready).
   - Provisioned `Cluster/enterprise-ha-postgres` (PostgreSQL 16.6, 3/3 instances Ready: 1 primary + 2 streaming replicas).
   - Wrote a test record to the primary, force-deleted the primary pod (`kubectl delete pod --force --grace-period=0`), and verified CloudNative-PG automatically promoted a replica to the new primary with zero data loss.
