# GitOps Multi-Cluster Delivery & Secret Management (`argocd/`)

Standardizes multi-cluster GitOps delivery across **Local KVM**, **AWS EKS**, and **GCP GKE** using **Argo CD `ApplicationSet`** and **External Secrets Operator (ESO)** with zero plaintext secrets in Git.

For the architectural rationale and trade-offs, see [ADR-0010](../docs/adr/0010-gitops-applicationset-and-external-secrets-operator.md).

---

## Directory Layout

```text
argocd/
├── projects/
│   └── platform-project.yaml          # Scoped Argo CD AppProject
├── applicationsets/
│   └── platform-multi-cluster.yaml    # ApplicationSet targeting local-kvm, aws, gcp
├── overlays/
│   ├── base/                          # Shared ConfigMap + ExternalSecret base
│   ├── local-kvm/                     # Talos KVM overlay (Longhorn, Cilium, fake store)
│   ├── aws/                           # AWS EKS overlay (gp3, ALB, AWS Secrets Manager)
│   └── gcp/                           # GCP GKE overlay (standard-rwo, Vault store)
├── external-secrets/
│   ├── cluster-secret-store-aws.yaml  # AWS Secrets Manager (Pod Identity / IRSA JWT)
│   ├── cluster-secret-store-vault.yaml# HashiCorp Vault (Kubernetes auth)
│   ├── cluster-secret-store-fake.yaml # Local/CI zero-spend fake provider
│   └── external-secret-demo-app.yaml  # Reference ExternalSecret syncing app credentials
└── scripts/
    └── validate.sh                    # Offline consistency, kustomize, & kubeconform checks
```

---

## GitOps Reconciliation Workflow

1. **Declarative Multi-Cluster Fan-Out:** `ApplicationSet/enterprise-ha-platform-clusters` uses a `list` generator to render one Argo CD `Application` per environment (`platform-local-kvm`, `platform-aws`, `platform-gcp`), each pointing to `argocd/overlays/<env>`.
2. **Automated Drift Self-Healing:** Every generated `Application` enforces `syncPolicy.automated.prune: true`, `selfHeal: true`, and `ServerSideApply=true`. Manual out-of-band edits in any cluster are automatically reconciled back to Git state.
3. **Scoped Blast Radius:** `AppProject/enterprise-ha-platform` restricts allowed source repositories, destination namespaces, and cluster-scoped resource kinds.

---

## Secret Management & Rotation Workflow (ESO)

1. **Zero Secrets in Git:** Only `ExternalSecret` references (`remoteRef.key` + `property`) are committed to Git—never raw Kubernetes `Secret` manifests or static cloud keys.
2. **Workload Identity Authentication:**
   - **AWS EKS (`platform-aws-secrets-manager`):** Authenticates via EKS Pod Identity / IRSA JWT (`serviceAccountRef`).
   - **GCP GKE / Enterprise (`platform-vault-store`):** Authenticates to HashiCorp Vault KV v2 using Kubernetes ServiceAccount tokens.
   - **Local KVM / CI (`platform-fake-store`):** Uses ESO's built-in `fake` provider so the full `ExternalSecret` → Kubernetes `Secret` sync loop can be verified locally with `$0` cloud spend.
3. **Automated Rotation:** ESO polls the external secret backend on `spec.refreshInterval` (`5m` on `local-kvm`, `1h` on `aws`/`gcp`) and updates the target `Secret/demo-app-runtime-secret` in place. Pairing with a rollout trigger (e.g., Reloader or pod annotation hash) rolls workload pods automatically without manual intervention.

---

## Local & CI Verification (Zero Cloud Spend)

```bash
make gitops-validate
```

To require `kubeconform` schema validation against Kubernetes + Argo CD + ESO CRDs (enforced in CI):

```bash
bash argocd/scripts/validate.sh --require-kubeconform
```

---

## Live Cluster Quickstart (Local KVM or `kind`)

```bash
# 1. Install External Secrets Operator (pinned Helm chart)
helm repo add external-secrets https://charts.external-secrets.io --force-update
helm upgrade --install external-secrets external-secrets/external-secrets \
  --version 0.14.4 \
  --namespace external-secrets --create-namespace --wait

# 2. Apply the local fake ClusterSecretStore and render the local-kvm overlay
kubectl apply -f argocd/external-secrets/cluster-secret-store-fake.yaml
kubectl create namespace platform-local-kvm --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -k argocd/overlays/local-kvm

# 3. Verify ESO synced the Kubernetes Secret
kubectl get externalsecret,secret -n platform-local-kvm
```
