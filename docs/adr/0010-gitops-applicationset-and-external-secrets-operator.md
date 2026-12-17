# ADR 0010: Multi-Cluster GitOps Delivery with Argo CD ApplicationSet & External Secrets Operator

* **Status:** Accepted
* **Date:** 2026-12-17
* **Deciders:** Platform Engineering Team
* **Consulted:** SRE & Security Engineering Stakeholders

---

## 1. Context and Problem Statement

`enterprise-ha-platform` spans three heterogeneous Kubernetes targets: **Local KVM (Talos Linux)**, **AWS EKS**, and **GCP GKE**. Delivering platform configuration and workload manifests imperatively via `kubectl apply` or ad-hoc CI push scripts introduces configuration drift between clusters, requires granting CI runners broad kubeconfig credentials, and creates a risk of accidentally committing plaintext Kubernetes `Secret` manifests to Git.

We need a standardized, pull-based GitOps reconciliation model for multi-cluster delivery paired with a zero-secret-in-Git secret management architecture that still supports offline and zero-cost CI validation.

---

## 2. Decision Drivers

* **Multi-Cluster Parity with Environment Overrides:** A single declarative source of truth must fan out to `local-kvm`, `aws`, and `gcp` while cleanly overriding storage classes, ingress classes, and secret backends per cluster.
* **Zero Plaintext Secrets in Git:** Strict enforcement of the repository's zero-secret-leakage posture (`gitleaks` + workload identity federation).
* **Automated Secret Rotation:** Application credentials must refresh automatically on a predictable interval without manual secret edits.
* **Zero-Cost Local & CI Validation:** Manifests must be schema-validated (`kubeconform`, `kubectl kustomize`, `yamllint`) and testable locally via ESO's `fake` provider without cloud spend.

---

## 3. Considered Options

* **Option A: CI Push Pipelines + Sealed Secrets / SOPS**
  * GitHub Actions pushes Helm/Kustomize manifests to each cluster; secrets are encrypted at rest in Git.
  * *Drawback:* Still stores encrypted secret blobs in Git (requiring key rotation and re-encryption on secret updates), lacks continuous drift self-healing, and requires pushing cluster credentials into CI.
* **Option B: Argo CD `ApplicationSet` + External Secrets Operator (ESO) (Chosen)**
  * **Argo CD `ApplicationSet`** (`argocd/applicationsets/platform-multi-cluster.yaml`) fans out one `Application` per environment (`local-kvm`, `aws`, `gcp`) using Kustomize overlays (`argocd/overlays/<env>`), with `prune: true`, `selfHeal: true`, and a scoped `AppProject`.
  * **External Secrets Operator** (`argocd/external-secrets/`) syncs secrets dynamically from AWS Secrets Manager (via Pod Identity / IRSA JWT), HashiCorp Vault (via Kubernetes auth), or the built-in `fake` provider (for local KVM & CI E2E testing) using `ClusterSecretStore` and `ExternalSecret` resources.

---

## 4. Decision Outcome

* **Chosen Option:** **Option B (Argo CD `ApplicationSet` + External Secrets Operator)** because it delivers continuous pull-based drift recovery across all three clouds while keeping secrets strictly externalized and automatically rotated.

### Secret Backend & Overlay Matrix

| Environment | Overlay Path | `ClusterSecretStore` Backend | Auth Mechanism | Refresh Interval |
| :--- | :--- | :--- | :--- | :--- |
| `local-kvm` | `argocd/overlays/local-kvm` | `platform-fake-store` | In-cluster ESO `fake` provider | `5m` |
| `aws` | `argocd/overlays/aws` | `platform-aws-secrets-manager` | EKS Pod Identity / IRSA JWT | `1h` |
| `gcp` | `argocd/overlays/gcp` | `platform-vault-store` | HashiCorp Vault Kubernetes Auth | `1h` |

### Positive Consequences:
* [+] **Continuous Drift Self-Healing:** Argo CD automatically reverts out-of-band manual cluster changes back to Git state.
* [+] **Zero Secrets in Git:** Only `ExternalSecret` pointers (`remoteRef.key` + `property`) are stored in version control.
* [+] **Seamless Secret Rotation:** Updating a secret in AWS Secrets Manager or Vault propagates automatically to the target Kubernetes `Secret` within `refreshInterval`.
* [+] **Zero-Spend Verification:** Kustomize overlays, `kubeconform` CRD schema checks, and live ESO sync tests (via `platform-fake-store`) run with `$0` cloud spend.

### Negative Consequences / Trade-offs:
* [-] **In-Cluster Operator Overhead:** Requires running Argo CD and External Secrets Operator controllers in target/management clusters.
* [-] **Pod Restart on Rotation:** ESO updates the Kubernetes `Secret` in place; workloads mounting secrets as environment variables require a rollout controller (e.g., Stakater Reloader) or volume-mounted secret reloading to pick up rotated values automatically.

---

## 5. Compliance & Verification

* **Offline Consistency & Overlay Rendering:** `make gitops-validate` (`argocd/scripts/validate.sh`) verifies `AppProject`, `ApplicationSet` environment coverage, `ClusterSecretStore` references, `fake` store key alignment, and `kubectl kustomize` overlay rendering for all three environments.
* **CRD Schema Validation in CI:** `.github/workflows/ci.yml` (`gitops-validate` job) runs `kubeconform -strict` against Kubernetes core schemas and Datree's CRDs-catalog for Argo CD (`argoproj.io/v1alpha1`) and ESO (`external-secrets.io/v1beta1`).
* **Unit Tests:** `tests/test_gitops.py` validates manifest integrity and script execution on every commit.
