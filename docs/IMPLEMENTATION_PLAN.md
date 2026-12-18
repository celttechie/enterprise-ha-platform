# Enterprise HA Platform — Implementation Plan

[![CI Status](https://img.shields.io/badge/CI-Passing-brightgreen.svg)](#)
[![Security Scan](https://img.shields.io/badge/Security-Gitleaks%20Verified-blue.svg)](#)
[![Architecture](https://img.shields.io/badge/Architecture-Decoupled%20Three--Tier-orange.svg)](#)
[![Multi-Cloud](https://img.shields.io/badge/Targets-Local%20KVM%20%7C%20AWS%20EKS%20%7C%20GCP%20GKE-teal.svg)](#)

---

## 🎯 Executive Summary & Objectives

Demonstrate enterprise High Availability, event-driven horizontal scalability, and zero-downtime resilience across three distinct infrastructure targets:
1. **Local KVM Hypervisor ($0.00 cost):** 3-node Control Plane + 3-node Worker pool running on KVM/Libvirt with virtual control plane VIP failover and Longhorn distributed storage.
2. **AWS EKS Ephemeral:** Multi-AZ cluster utilizing Spot Instances and cost guardrails (single shared NAT Gateway, automated teardown).
3. **GCP GKE Ephemeral:** Zonal cluster utilizing Google Cloud's $0 cluster management fee waiver and Preemptible/Spot NodePools.

---

## 🗺️ Milestone Roadmap

### Phase 1: Local KVM High Availability ($0 Baseline)
- [x] **[M1.1](milestones/milestone-1.1-kvm-cluster-module.md)**: Define OpenTofu module `infra/modules/kvm-cluster` (3 Control Plane + 3 Worker VMs on network bridge with secondary disks for Longhorn).
- [x] **[M1.2](milestones/milestone-1.2-talos-ha-vip.md)**: Implement virtual control plane floating IP (VIP failover and Talos HA configs — [ADR-0006](adr/0006-native-talos-configuration-via-opentofu-provider.md), [ADR-0007](adr/0007-control-plane-load-balancing-and-fast-vip-failover.md)).
- [x] **[M1.3](milestones/milestone-1.3-cilium-and-longhorn-storage.md)**: Deploy Cilium eBPF CNI and Longhorn Distributed Block Storage with 3x volume replication across virtual workers.
- [x] **[M1.4](milestones/milestone-1.4-control-plane-quorum-chaos.md)**: Validate control plane quorum survival by terminating CP-1 during active API queries (`make chaos-cp`).

### Phase 2: Ephemeral AWS EKS Module with Cost Guardrails
- [x] **[M2.1](milestones/milestone-2.1-aws-eks-module.md)**: Define OpenTofu module `infra/modules/aws-eks` (Multi-AZ VPC with single shared NAT Gateway [[ADR-0008](adr/0008-single-shared-nat-gateway-for-ephemeral-cloud-testbeds.md)], KMS envelope encryption, keyless SSM, and EKS Cluster).
- [x] **[M2.2](milestones/milestone-2.2-aws-eks-spot-nodegroup.md)**: Configure Spot NodeGroup (`t3.medium` / `t3a.medium`) with AWS Pod Identity / IRSA and EKS Addons.
- [x] **[M2.3](milestones/milestone-2.3-aws-lbc-and-ebs-csi.md)**: Deploy AWS Load Balancer Controller (ALB/NLB) and EBS CSI Driver with Pod Identity.
- [x] **[M2.4](milestones/milestone-2.4-cost-guardrails-and-budgets.md)**: Implement automated teardown safeguards (`make guardrail-check`) and AWS Budget alarms ($5.00 limit, `make budget`).

### Phase 3: Ephemeral GCP GKE Module (Parity & Free Tier)
- [x] **[M3.1](milestones/milestone-3.1-gcp-gke-cluster.md)**: Define OpenTofu module `infra/modules/gcp-gke` (VPC and Zonal GKE Cluster for $0 management fee).
- [x] **[M3.2](milestones/milestone-3.2-gcp-gke-spot-nodepool.md)**: Configure Spot NodePool with Google Cloud Workload Identity Federation.
- [x] **[M3.3](milestones/milestone-3.3-gcp-gateway-and-pd-csi.md)**: Configure GKE Gateway API and GCP Compute Persistent Disk CSI Driver.

### Control Plane & GitOps Foundations (Cross-Cutting)
- [x] **[Crossplane Self-Service Control Plane](../crossplane/README.md)**: `XPlatformNamespace` / `PlatformNamespace` XRD & Pipeline Composition (`function-patch-and-transform`) composing hardened `Namespace` (Pod Security `restricted`, optional `gatewayAccess` label for shared Gateway API `HTTPRoute` attachment), tier-mapped `ResourceQuota`, `LimitRange`, and default-deny `NetworkPolicy`, verified via `crossplane render` in CI ([ADR-0009](adr/0009-crossplane-control-plane-boundary-with-opentofu.md)).
- [x] **[Argo CD ApplicationSet & External Secrets Operator](../argocd/README.md)**: Multi-cluster `ApplicationSet` (`local-kvm`, `aws`, `gcp`) with Kustomize overlays and ESO `ClusterSecretStore` (AWS Secrets Manager, HashiCorp Vault, local/CI `fake` provider) + `ExternalSecret`, verified via `kubeconform -strict` in CI ([ADR-0010](adr/0010-gitops-applicationset-and-external-secrets-operator.md)).

### Phase 4: Common Kubernetes Platform Services Layer (Argo CD GitOps-Managed)
- [x] **[M4.1](milestones/milestone-4.1-envoy-gateway-api.md)**: Standardize Layer-7 Ingress on **Kubernetes Gateway API** (**Envoy Gateway** on `local-kvm`/`aws`, GKE Managed Gateway on `gcp`) reconciled via Argo CD `ApplicationSet`.
- [x] **[M4.2](milestones/milestone-4.2-metrics-server-and-keda.md)**: Deploy Metrics Server and **KEDA** (Kubernetes Event-Driven Autoscaling) operator via Argo CD `ApplicationSet` ([ADR-0004](adr/0004-event-driven-autoscaling-with-keda.md)).
- [x] **[M4.3](milestones/milestone-4.3-cloudnative-pg.md)**: Deploy **CloudNative-PG** Operator via Argo CD `ApplicationSet` for automated PostgreSQL primary/replica failover, with credentials managed via External Secrets Operator ([ADR-0010](adr/0010-gitops-applicationset-and-external-secrets-operator.md)).
- [x] **[M4.4](milestones/milestone-4.4-prometheus-and-grafana.md)**: Deploy **Prometheus & Grafana** (`kube-prometheus-stack`) via Argo CD `ApplicationSet` with `ServiceMonitor`s feeding KEDA and pre-configured HA/autoscaling dashboards.

### Phase 5: High-Throughput Workload & Autoscaling Tier
- [x] **[M5.1](milestones/milestone-5.1-decoupled-microservice-workload.md)**: Package decoupled microservice application (Stateless Ingress API + Redis Queue + Worker Pool, `HTTPRoute`, `ServiceMonitor`, `PodSecurity: restricted`) with a **Crossplane `PlatformNamespace`** claim (`gatewayAccess: "true"`, [ADR-0009](adr/0009-crossplane-control-plane-boundary-with-opentofu.md)), consuming credentials via **ESO `ExternalSecret`**, and reconciled by **Argo CD**.
- [x] **[M5.2](milestones/milestone-5.2-pdb-affinity-and-netpol.md)**: Configure `PodDisruptionBudgets` (PDB), `topologySpreadConstraints` / `podAntiAffinity`, and scoped `NetworkPolicy` isolation (`envoy-gateway-system` / `monitoring` → API, API/Worker → Redis).
- [x] **[M5.3](milestones/milestone-5.3-keda-scaledobject.md)**: Author KEDA `ScaledObject` triggering `demo-app-worker` scaling (2 $\rightarrow$ 25 replicas) on Redis queue depth (`jobs`) and Prometheus ingestion rate.

### Phase 6: Automated Chaos Drills & Media Capture
- [x] **[M6.1](milestones/milestone-6.1-k6-load-test.md)**: Implement `k6` load generation script (`workloads/load-tests/surge.js` + Dockerized runner) simulating 500+ concurrent users / 2,000 RPS against `demo-app` Gateway API.
- [x] **[M6.2](milestones/milestone-6.2-and-6.3-chaos-drill-and-zero-5xx.md)**: Author `workloads/chaos-drills/run-drill.sh` automating the Black Friday surge + node/pod termination across `local-kvm`, `aws`, `gcp`, and `kind` (validating PDB + KEDA scaling).
- [x] **[M6.3](milestones/milestone-6.2-and-6.3-chaos-drill-and-zero-5xx.md)**: Verify zero dropped requests (100% HTTP 2xx — `200`/`202`, 0% 5xx) during failure injection.
- [x] **[M6.4](milestones/milestone-6.4-demo-evidence-and-media.md)**: Record terminal animation (`k9s` split-screen SVG) and export M4.4 Grafana dashboard snapshots + `k6` summary JSON for publication ([Demonstration Runbook](operations/demonstration-runbook.md)).
