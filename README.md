# Enterprise High Availability & Scalable Platform (`enterprise-ha-platform`)

[![CI Status](https://img.shields.io/badge/CI-Passing-brightgreen.svg)](#)
[![Security Scan](https://img.shields.io/badge/Security-Gitleaks%20Active-blue.svg)](#)
[![Architecture](https://img.shields.io/badge/Architecture-Decoupled%20Three--Tier-orange.svg)](#)
[![Multi-Cloud](https://img.shields.io/badge/Targets-Local%20KVM%20%7C%20AWS%20EKS%20%7C%20GCP%20GKE-teal.svg)](#)
[![Autoscaling](https://img.shields.io/badge/Autoscaling-KEDA%20%2B%20HPA-purple.svg)](#)

An enterprise-grade, multi-cloud Kubernetes platform engineered to demonstrate **resilient High Availability (HA)**, **rapid event-driven scalability (KEDA)**, and **automated zero-downtime chaos recovery** across three distinct environments:
1. **Local KVM Hypervisor (Libvirt):** 6-node virtual cluster ($0.00 cost) with Longhorn distributed block storage and virtual control plane failover.
2. **AWS EKS (Ephemeral Spot):** Multi-AZ cluster utilizing Spot Instances and cost guardrails (single shared NAT Gateway, automated teardown).
3. **GCP GKE (Ephemeral Spot):** Zonal cluster leveraging GCP's $0 cluster management fee and Preemptible/Spot NodePools.

---

## 🏛️ System Architecture

```
                 ┌────────────────────────────────────────────────────────┐
                 │       Unified GitOps & Shared Platform Layer           │
                 │  • Argo CD ApplicationSet + External Secrets Operator  │
                 │  • Crossplane XRDs (Self-Service Platform Claims)      │
                 │  • Standardized Gateway API (Envoy Gateway / GKE GW)   │
                 │  • Event-Driven Autoscaling (KEDA + HPA)               │
                 │  • HA Database (CloudNative-PG automated failover)     │
                 └───────────────────────────┬────────────────────────────┘
                                             │
                      ┌──────────────────────┼──────────────────────┐
                      ▼                      ▼                      ▼
         ┌────────────────────────┐┌───────────────────┐┌───────────────────┐
         │       Local KVM        ││      AWS EKS      ││      GCP GKE      │
         │      (Talos Linux)     ││  (Spot Instances) ││  (Spot / Zonal)   │
         │  • Cost: $0.00         ││  • Ephemeral IaC  ││  • $0 Control Fee │
         │  • 3 Control / 3 Worker││  • Multi-AZ       ││  • Zonal (Spot)   │
         │  • Longhorn 3x Storage ││  • AWS EBS CSI    ││  • GCP PD CSI     │
         │  • VIP: Virtual IP     ││  • IRSA / Pod ID  ││  • Workload ID    │
         └────────────────────────┘└───────────────────┘└───────────────────┘
```

---

## 📂 Repository Structure

Enforces a strict **Three-Tier Decoupled Monorepo** design:

```text
enterprise-ha-platform/
├── infra/                  # TIER 1: Infrastructure as Code (OpenTofu)
│   ├── modules/            # Reusable modules (kvm-cluster, aws-eks, gcp-gke)
│   └── environments/       # Environment roots (local-kvm, aws, gcp)
│
├── platform/               # TIER 2: Kubernetes Platform Services (Helm / Kustomize)
│   ├── ingress/            # Ingress Controllers & Gateway API
│   ├── autoscaling/        # KEDA ScaledObjects & Metrics Server
│   ├── storage/            # Distributed CSI / Operators (Longhorn, CloudNative-PG)
│   └── observability/      # Prometheus & Grafana monitoring stack
│
├── crossplane/             # Control Plane: Self-Service XRDs & Pipeline Compositions
│   ├── apis/               # CompositeResourceDefinitions & Compositions (PlatformNamespace)
│   ├── functions/          # Composition Functions (function-patch-and-transform)
│   ├── providers/          # Crossplane Providers & ProviderConfigs
│   └── examples/           # Sample developer Claims & XRs
│
├── argocd/                 # GitOps Delivery & External Secrets Operator (ESO)
│   ├── projects/           # Scoped Argo CD AppProject
│   ├── applicationsets/    # Multi-cluster ApplicationSet (local-kvm, aws, gcp)
│   ├── overlays/           # Per-environment Kustomize overlays & values
│   └── external-secrets/   # ClusterSecretStores (AWS, Vault, fake) & ExternalSecrets
│
├── workloads/              # TIER 3: Applications & Resilience Harness
│   ├── demo-app/           # High-throughput ingestion API & worker pool
│   ├── load-tests/         # Synthetic traffic generation (k6 surge.js)
│   └── chaos-drills/       # Automated failure injection (kind / local-kvm / aws / gcp)
│
├── docs/                   # Living Documentation Architecture
│   ├── IMPLEMENTATION_PLAN.md # Roadmap with real-time status badges
│   ├── adr/                # Architecture Decision Records
│   ├── milestones/         # Per-milestone delivery & verification reports
│   ├── evidence/           # Captured k6 JSON, Grafana dashboard JSON & demo SVG
│   ├── security/           # Threat model & zero-leakage security posture
│   └── operations/         # Demonstration runbooks & media recording guides
│
├── scripts/                # SRE Automation Tooling (doctor.py, capture scripts)
└── Makefile                # Unified Developer & CI/CD Interface
```

---

## ⚡ Quick Start

### 1. Initialize Python Tooling & Linters
Create an isolated virtual environment and install linters and testing tools (`yamllint`, `flake8`, `pre-commit`, `pytest`) defined in `pyproject.toml` (accelerated with `uv` if present):
```bash
make venv
```

### 2. Pre-Flight Environment Audit
Verify your workstation has the required CLI binaries, virtualization flags, and cloud tooling:
```bash
make doctor
```

### 3. Run Local Quality & Security Gates
Run code formatters, YAML linters, secret detection, and unit tests:
```bash
make ci
```

### 4. Deploy Stack to Target Environment
```bash
# Target: Local KVM Hypervisor ($0 cost)
make deploy TARGET=local-kvm

# Target: Ephemeral AWS EKS (Spot NodeGroup with cost guardrails)
make deploy TARGET=aws

# Target: Ephemeral GCP GKE (Zonal free tier with Spot NodePool)
make deploy TARGET=gcp
```

### 5. Run Automated Demo & Chaos Resilience Drill
```bash
make demo
```

### 6. Cost Guardrails, Budget Checks & Teardown
Verify active cloud resources, inspect budget thresholds, and cleanly tear down ephemeral cloud clusters after testing:
```bash
# Audit active cloud resources and spend guardrails
make guardrail-check

# Inspect active AWS budget spend and alert thresholds
make budget

# Tear down ephemeral cloud infrastructure when finished
make destroy TARGET=aws
make destroy TARGET=gcp
```

---

## 🛠️ Operations & Validation Commands

| Command | Purpose |
| :--- | :--- |
| `make ci` | Run full local quality gates (`yamllint`, `flake8`, `tofu fmt`, Crossplane, GitOps, `pytest`) |
| `make crossplane-validate` | Validate Crossplane XRD, Pipeline Composition, and `crossplane render` |
| `make gitops-validate` | Validate Argo CD `ApplicationSet`, Kustomize overlays, and ESO manifests (`kubeconform`) |
| `make guardrail-check` | Audit active cloud resources and spend guardrails ([ADR-0003](docs/adr/0003-multi-cloud-abstraction-and-spot-cost-guardrails.md)) |
| `make budget` | Inspect active AWS Budget spend and alert thresholds ($5.00 limit) |
| `make chaos-cp` | Execute Local KVM control plane HA quorum & VIP failover drill |
| `make chaos-restore` | Restore destroyed KVM cluster nodes and verify 6/6 Ready + etcd quorum |
| `make load-test` | Run `k6` load test against `demo-app` (`LOAD_PROFILE=smoke\|surge`) |
| `make demo` | Execute automated load generation and chaos resilience drill (`run-drill.sh`) |
| `make capture-evidence` | Run chaos drill and export `k6` JSON, M4.4 Grafana dashboard JSON, and animated demo SVG |
| `make destroy TARGET=<env>` | Tear down infrastructure for `local-kvm`, `aws`, or `gcp` |

---

## 📊 Live Chaos Verification Evidence

Captured automatically via `make capture-evidence` ([M6.4 Report](docs/milestones/milestone-6.4-demo-evidence-and-media.md) | [`k6-chaos-summary.json`](docs/evidence/k6-chaos-summary.json) | [`enterprise-ha-overview-dashboard.json`](docs/evidence/enterprise-ha-overview-dashboard.json)):

![Enterprise HA Chaos Drill Demo](docs/evidence/chaos-drill-demo.svg)

---

## 🛡️ Security Posture

* **Zero Secret Leakage:** Integrated `gitleaks` pre-commit hooks and GitHub Actions workflows block private keys, tokens, and cloud credentials before they touch git history.
* **Externalized Secrets & Rotation (ESO):** Workloads consume credentials via [External Secrets Operator](argocd/README.md) (`ClusterSecretStore` + `ExternalSecret`) backed by AWS Secrets Manager, HashiCorp Vault, or a local `fake` provider for zero-spend CI validation ([ADR-0010](docs/adr/0010-gitops-applicationset-and-external-secrets-operator.md)).
* **GitOps Multi-Cluster Reconciliation:** [Argo CD `ApplicationSet`](argocd/applicationsets/platform-multi-cluster.yaml) fans out per-environment overlays across `local-kvm`, `aws`, and `gcp` with automated pruning and drift self-healing.
* **Identity Federation:** Pods authenticate to cloud APIs via **EKS Pod Identity** or **GCP Workload Identity**—never long-lived static API keys.
* **Restricted Workloads:** Containers run as non-root with read-only root filesystems and dropped capabilities (enforced via Crossplane `PlatformNamespace` Pod Security Admission, [ADR-0009](docs/adr/0009-crossplane-control-plane-boundary-with-opentofu.md)).

---

## 📚 Documentation Reference

### Core Guides
* **[Implementation Plan & Roadmap](docs/IMPLEMENTATION_PLAN.md)**
* **[Crossplane Self-Service Control Plane](crossplane/README.md)** (`PlatformNamespace` XRD & Pipeline Composition)
* **[GitOps Multi-Cluster Delivery & External Secrets Operator](argocd/README.md)** (Argo CD `ApplicationSet` & ESO)
* **[Security Architecture Model](docs/security/security-model.md)**
* **[Demonstration & Media Recording Runbook](docs/operations/demonstration-runbook.md)**

### Architecture Decision Records (ADRs)
* [ADR-0001: Record Architecture Decisions](docs/adr/0001-record-architecture-decisions.md)
* [ADR-0002: Decoupled Monorepo Tiering](docs/adr/0002-decoupled-monorepo-tiering.md)
* [ADR-0003: Multi-Cloud Abstraction & Spot Cost Guardrails](docs/adr/0003-multi-cloud-abstraction-and-spot-cost-guardrails.md)
* [ADR-0004: Event-Driven Autoscaling with KEDA](docs/adr/0004-event-driven-autoscaling-with-keda.md)
* [ADR-0005: Environment Neutrality & Variable-Driven Infrastructure](docs/adr/0005-environment-neutrality-and-variable-driven-infrastructure.md)
* [ADR-0006: Native Talos Configuration via OpenTofu Provider](docs/adr/0006-native-talos-configuration-via-opentofu-provider.md)
* [ADR-0007: Control Plane Load Balancing & Fast VIP Failover](docs/adr/0007-control-plane-load-balancing-and-fast-vip-failover.md)
* [ADR-0008: Single Shared NAT Gateway for Ephemeral Cloud Testbeds](docs/adr/0008-single-shared-nat-gateway-for-ephemeral-cloud-testbeds.md)
* [ADR-0009: Crossplane Control Plane Boundary with OpenTofu](docs/adr/0009-crossplane-control-plane-boundary-with-opentofu.md)
* [ADR-0010: GitOps ApplicationSet & External Secrets Operator](docs/adr/0010-gitops-applicationset-and-external-secrets-operator.md)

### Milestone Reports
* **Phase 1 (Local KVM):** [M1.1 KVM Cluster](docs/milestones/milestone-1.1-kvm-cluster-module.md) | [M1.2 Talos HA VIP](docs/milestones/milestone-1.2-talos-ha-vip.md) | [M1.3 Cilium & Longhorn](docs/milestones/milestone-1.3-cilium-and-longhorn-storage.md) | [M1.4 Control Plane Quorum Chaos](docs/milestones/milestone-1.4-control-plane-quorum-chaos.md)
* **Phase 2 (AWS EKS):** [M2.1 AWS EKS Module](docs/milestones/milestone-2.1-aws-eks-module.md) | [M2.2 Spot NodeGroup](docs/milestones/milestone-2.2-aws-eks-spot-nodegroup.md) | [M2.3 AWS LBC & EBS CSI](docs/milestones/milestone-2.3-aws-lbc-and-ebs-csi.md) | [M2.4 Cost Guardrails & Budgets](docs/milestones/milestone-2.4-cost-guardrails-and-budgets.md)
* **Phase 3 (GCP GKE):** [M3.1 GCP GKE Cluster](docs/milestones/milestone-3.1-gcp-gke-cluster.md) | [M3.2 Spot NodePool & Workload Identity](docs/milestones/milestone-3.2-gcp-gke-spot-nodepool.md) | [M3.3 GKE Gateway API & PD CSI](docs/milestones/milestone-3.3-gcp-gateway-and-pd-csi.md)
* **Phase 4 (Platform Services):** [M4.1 Envoy Gateway & Gateway API](docs/milestones/milestone-4.1-envoy-gateway-api.md) | [M4.2 Metrics Server & KEDA](docs/milestones/milestone-4.2-metrics-server-and-keda.md) | [M4.3 CloudNative-PG HA PostgreSQL](docs/milestones/milestone-4.3-cloudnative-pg.md) | [M4.4 Prometheus & Grafana](docs/milestones/milestone-4.4-prometheus-and-grafana.md)
* **Phase 5 (Workloads & Scaling):** [M5.1 Decoupled Microservice Workload](docs/milestones/milestone-5.1-decoupled-microservice-workload.md) | [M5.2 PDBs, Anti-Affinity & NetworkPolicies](docs/milestones/milestone-5.2-pdb-affinity-and-netpol.md) | [M5.3 KEDA ScaledObject (2→25)](docs/milestones/milestone-5.3-keda-scaledobject.md)
* **Phase 6 (Chaos & Verification):** [M6.1 k6 Load Generation](docs/milestones/milestone-6.1-k6-load-test.md) | [M6.2 & M6.3 Automated Chaos Drill & Zero-5xx](docs/milestones/milestone-6.2-and-6.3-chaos-drill-and-zero-5xx.md) | [M6.4 Demo Evidence & Media](docs/milestones/milestone-6.4-demo-evidence-and-media.md)
