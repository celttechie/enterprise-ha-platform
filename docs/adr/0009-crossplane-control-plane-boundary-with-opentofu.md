# ADR 0009: Crossplane Control Plane Boundary with OpenTofu

* **Status:** Accepted
* **Date:** 2026-12-17
* **Deciders:** Platform Engineering Team
* **Consulted:** SRE & Application Engineering Stakeholders

---

## 1. Context and Problem Statement

`enterprise-ha-platform` currently provisions foundational infrastructure across three distinct targets—Local KVM (Talos Linux), AWS EKS, and GCP GKE—using **OpenTofu** (`infra/`). As the platform matures toward enterprise self-service, application teams need a standardized, low-friction way to request recurring platform and workload dependencies (such as hardened namespaces with Pod Security Standards, quotas, and network policies, or managed databases and object storage) without authoring OpenTofu HCL, handling cloud IAM credentials, or waiting on central infrastructure PRs.

Introducing **Crossplane** alongside OpenTofu creates a potential overlap in responsibilities. Without an explicit architectural boundary, teams risk dual-ownership of resources, state drift between OpenTofu state files and Crossplane managed resources, and unclear teardown ownership for ephemeral cloud testbeds.

---

## 2. Decision Drivers

* **No Chicken-and-Egg Bootstrap:** Kubernetes clusters, VPCs, KMS keys, and cloud budget guardrails must exist *before* a Kubernetes-hosted control plane can run.
* **Multi-Cloud Self-Service API:** Application teams should submit identical declarative Claims across Local KVM, AWS EKS, and GCP GKE while platform engineers own the underlying guardrails.
* **Continuous Drift Reconciliation:** Workload-tier dependencies should self-heal continuously via Kubernetes controllers rather than waiting for periodic CI `tofu apply` runs.
* **Zero-Cost Local & CI Verification:** Crossplane XRDs and Compositions must be testable offline (`crossplane render` and schema validation) without live cloud spend.
* **Clean Ephemeral Teardown:** `make destroy TARGET=aws|gcp` must remain predictable and avoid orphaned cloud resources.

---

## 3. Considered Options

* **Option A: OpenTofu Only (Monolithic IaC)**
  * Manage both cluster bootstrap and every application team's namespaces, quotas, and backing services in OpenTofu modules.
  * *Drawback:* No continuous drift reconciliation between CI runs; couples application team release cadence to central IaC state files and HCL expertise.
* **Option B: Crossplane Everywhere (Replace OpenTofu)**
  * Use a dedicated management cluster running Crossplane to provision VPCs, EKS/GKE clusters, and all workload dependencies.
  * *Drawback:* Requires maintaining a separate always-on bootstrap/management cluster, adding operational overhead and violating the ephemeral, `$0`-baseline design of `enterprise-ha-platform`.
* **Option C: Layered Hybrid Boundary — OpenTofu for Cluster Bootstrap, Crossplane for Self-Service Claims (Chosen)**
  * **OpenTofu (`infra/`)** owns Tier 1 foundational infrastructure: VPCs, subnets, single shared NAT Gateways (ADR-0008), KMS keys, IAM/Workload Identity, KVM/EKS/GKE clusters, Spot NodePools, and AWS Budget cost guardrails.
  * **Crossplane (`crossplane/`)** owns Tier 2/3 repeatable, self-service platform and workload dependencies exposed through versioned **CompositeResourceDefinitions (XRDs)** and **Pipeline-mode Compositions** (starting with `XPlatformNamespace` / `PlatformNamespace`).

---

## 4. Decision Outcome

* **Chosen Option:** **Option C (Layered Hybrid Boundary)** because it pairs OpenTofu's deterministic, stateless-client bootstrap strength with Crossplane's Kubernetes-native API abstraction and continuous reconciliation loop—while avoiding management-cluster sprawl.

### Responsibility Matrix

| Layer / Resource | Owner | Reconciliation Model | Repository Path |
| :--- | :--- | :--- | :--- |
| VPCs, NAT Gateways, Firewalls, KMS | OpenTofu | On-demand / CI `tofu apply` | `infra/` |
| KVM Talos, AWS EKS, GCP GKE Clusters & Spot Nodes | OpenTofu | On-demand / CI `tofu apply` | `infra/` |
| Cloud Budgets & Teardown Guardrails | OpenTofu / Scripts | Declarative + Scheduled Audit | `infra/`, `scripts/` |
| Hardened Workload Namespaces (`PlatformNamespace`) | Crossplane | Continuous Kubernetes Controller | `crossplane/` |
| Future Self-Service Backing Services (DB / Buckets) | Crossplane | Continuous Kubernetes Controller | `crossplane/` |
| Application Deployments & KEDA `ScaledObject`s | GitOps / Workloads | Continuous Kubernetes Controller | `workloads/` |

### Positive Consequences:
* [+] **Clear Single Ownership:** Every resource has exactly one authoritative controller (either OpenTofu state or Crossplane managed resource), preventing state conflicts.
* [+] **Baked-In Security & FinOps Guardrails:** Developers request a `PlatformNamespace` with `tier: small|medium|large`; the Composition automatically enforces `pod-security.kubernetes.io/enforce: restricted`, `ResourceQuota`, `LimitRange`, and default-deny `NetworkPolicy`.
* [+] **Zero-Spend CI Verification:** Pipeline-mode Compositions using `function-patch-and-transform` can be rendered and asserted locally and in CI via `crossplane render` without provisioning cloud resources.
* [+] **GitOps Synergy:** Crossplane Claims are plain Kubernetes YAML and integrate directly with Argo CD / Flux workflows.

### Negative Consequences / Trade-offs:
* [-] **Two Provisioning Paradigms:** Platform engineers must maintain fluency in both OpenTofu HCL (`infra/`) and Crossplane YAML/Pipeline functions (`crossplane/`).
* [-] **Teardown Ordering:** When destroying an ephemeral cloud cluster that holds Crossplane-managed external cloud resources, Claims must be deleted *before* `tofu destroy` so Crossplane finalizers can clean up external cloud resources cleanly. (In-cluster resources managed via `provider-kubernetes` are naturally destroyed with the cluster.)

---

## 5. Compliance & Verification

* **Offline Schema & Patch Validation:** `make crossplane-validate` (`crossplane/scripts/validate.sh`) verifies XRD OpenAPI schemas, Composition `compositeTypeRef` alignment, `FromCompositeFieldPath` field existence, and example Claim/XR conformance.
* **Pipeline Render Verification:** In CI (and locally when `crossplane` CLI + Docker are installed), `crossplane render` executes `function-patch-and-transform` against `crossplane/examples/platform-namespace-xr.yaml` and asserts all 4 composed resources (`Namespace`, `ResourceQuota`, `LimitRange`, `NetworkPolicy`) render with the expected tier quotas and `restricted` Pod Security labels.
* **Automated Unit & Lint Gates:** `tests/test_crossplane.py`, `yamllint`, and `.github/workflows/ci.yml` enforce structural and schema compliance on every pull request.
