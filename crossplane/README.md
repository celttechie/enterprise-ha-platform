# Crossplane Self-Service Control Plane (`crossplane/`)

Declarative, Kubernetes-native self-service infrastructure APIs built on **Crossplane** (`apiextensions.crossplane.io/v1`) using Pipeline-mode Compositions and `function-patch-and-transform`.

For the architectural boundary between OpenTofu (`infra/`) and Crossplane (`crossplane/`), see [ADR-0009](../docs/adr/0009-crossplane-control-plane-boundary-with-opentofu.md).

---

## Directory Layout

```text
crossplane/
├── apis/
│   └── platform-namespace/
│       ├── definition.yaml      # XRD: XPlatformNamespace + Claim: PlatformNamespace
│       └── composition.yaml     # Pipeline Composition -> Namespace, Quota, LimitRange, NetworkPolicy
├── functions/
│   └── functions.yaml           # function-patch-and-transform package
├── providers/
│   └── provider-kubernetes.yaml # provider-kubernetes + default ProviderConfig
├── examples/
│   ├── platform-namespace-claim.yaml # Developer self-service Claim
│   └── platform-namespace-xr.yaml    # Composite Resource (XR) for crossplane render
└── scripts/
    └── validate.sh              # Offline schema validation + crossplane render check
```

---

## Offered Self-Service API: `PlatformNamespace`

Application teams request a hardened, multi-cloud-consistent workload namespace by applying a single `PlatformNamespace` Claim (`platform.enterprise-ha.io/v1alpha1`):

| Parameter | Required | Allowed Values / Default | Effect |
| :--- | :---: | :--- | :--- |
| `namespaceName` | Yes | DNS-1123 label (`^[a-z0-9]([-a-z0-9]*[a-z0-9])?$`) | Target Kubernetes `Namespace` name |
| `team` | Yes | String (2–63 chars) | `platform.enterprise-ha.io/team` label |
| `tier` | Yes | `small` \| `medium` \| `large` (default: `small`) | Maps to `ResourceQuota` CPU/Memory/Pod limits |
| `environment` | Yes | `local-kvm` \| `aws` \| `gcp` | `platform.enterprise-ha.io/environment` label |
| `costCenter` | No | String (default: `platform-shared`) | FinOps attribution label |
| `podSecurityStandard` | No | `restricted` \| `baseline` (default: `restricted`) | Pod Security Admission enforce/audit/warn labels |
| `providerConfigName` | No | String (default: `default`) | Target `provider-kubernetes` `ProviderConfig` |
| `gatewayAccess` | No | `"true"` \| `"false"` (default: `"false"`) | Sets `platform.enterprise-ha.io/gateway-access` label for shared Gateway API `HTTPRoute` attachment |

### Composed Resources

Each `PlatformNamespace` claim continuously reconciles 4 resources:
1. **`Namespace`** — Labeled with Pod Security Admission (`restricted` by default), team, tier, environment, and cost center.
2. **`ResourceQuota`** — Tier-mapped CPU, memory, and pod ceilings (`small`: 2c/4Gi, `medium`: 4c/8Gi, `large`: 8c/16Gi requests).
3. **`LimitRange`** — Default container requests (`100m`/`128Mi`), limits (`500m`/`512Mi`), and max bounds (`4`/`4Gi`).
4. **`NetworkPolicy`** — Default-deny ingress policy permitting intra-namespace pod traffic only until explicit ingress rules are added.

---

## Local Verification (Zero Cloud Spend)

Run the built-in validation script (also wired into `make crossplane-validate` and GitHub Actions):

```bash
make crossplane-validate
```

If the `crossplane` CLI and Docker are installed locally, `validate.sh` also executes `crossplane render` to verify the full Pipeline composition end-to-end without a Kubernetes cluster or cloud credentials:

```bash
crossplane render \
  crossplane/examples/platform-namespace-xr.yaml \
  crossplane/apis/platform-namespace/composition.yaml \
  crossplane/functions/functions.yaml
```

To require `crossplane render` to run (e.g., in CI):

```bash
bash crossplane/scripts/validate.sh --require-render
```

---

## Deploying to a Live Cluster (Local KVM, AWS EKS, or GCP GKE)

```bash
# 1. Install Crossplane v1.x via Helm (pinned version)
helm repo add crossplane-stable https://charts.crossplane.io/stable
helm repo update
helm upgrade --install crossplane crossplane-stable/crossplane \
  --version 1.20.15 \
  --namespace crossplane-system --create-namespace --wait

# 2. Install Composition Function and provider-kubernetes (wait for CRDs to register)
kubectl apply -f crossplane/functions/functions.yaml
kubectl apply -f crossplane/providers/provider-kubernetes.yaml || true
kubectl wait --for=condition=Healthy function/function-patch-and-transform --timeout=120s
kubectl wait --for=condition=Healthy provider/provider-kubernetes --timeout=120s
kubectl apply -f crossplane/providers/provider-kubernetes.yaml

# 3. Grant least-privilege RBAC to provider-kubernetes for namespace guardrails
SA=$(kubectl -n crossplane-system get sa -o name | grep provider-kubernetes | head -n 1 | cut -d/ -f2)
kubectl create clusterrole provider-kubernetes-namespace-guardrails \
  --verb=get,list,watch,create,update,patch,delete \
  --resource=namespaces,resourcequotas,limitranges,networkpolicies.networking.k8s.io
kubectl create clusterrolebinding provider-kubernetes-namespace-guardrails \
  --clusterrole=provider-kubernetes-namespace-guardrails \
  --serviceaccount="crossplane-system:${SA}"

# 4. Install the XRD and Composition
kubectl apply -f crossplane/apis/platform-namespace/definition.yaml
kubectl wait --for=condition=Established xrd/xplatformnamespaces.platform.enterprise-ha.io --timeout=60s
kubectl apply -f crossplane/apis/platform-namespace/composition.yaml

# 5. Submit a self-service Claim
kubectl apply -f crossplane/examples/platform-namespace-claim.yaml
kubectl get platformnamespaces,xplatformnamespaces
```
