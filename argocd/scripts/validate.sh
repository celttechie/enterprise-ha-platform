#!/usr/bin/env bash
# ==============================================================================
# GitOps (Argo CD ApplicationSet + External Secrets Operator) Validation Script
# Validates structural consistency, Kustomize overlay rendering, and kubeconform
# CRD schema compliance without requiring a live cluster or cloud credentials.
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ARGOCD_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${ARGOCD_DIR}/.." && pwd)"

REQUIRE_KUBECONFORM=false
if [[ "${1:-}" == "--require-kubeconform" ]]; then
  REQUIRE_KUBECONFORM=true
elif [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
  echo "Usage: validate.sh [--require-kubeconform]"
  echo ""
  echo "Validates Argo CD ApplicationSet, overlays, and ESO manifests offline,"
  echo "renders Kustomize overlays if kubectl is available, and runs kubeconform"
  echo "against Kubernetes + Argo CD + ESO CRD schemas."
  exit 0
fi

PYTHON_BIN="${REPO_ROOT}/.venv/bin/python3"
if [[ ! -x "${PYTHON_BIN}" ]]; then
  PYTHON_BIN="python3"
fi

echo "==> [1/3] Running offline Argo CD ApplicationSet & ESO consistency checks..."
"${PYTHON_BIN}" - "${ARGOCD_DIR}" <<'PYEOF'
import json
import os
import sys
import yaml

argocd_dir = sys.argv[1]


def load_yaml(rel_path):
    with open(os.path.join(argocd_dir, rel_path), "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


# 1. Validate AppProject
project = load_yaml("projects/platform-project.yaml")
assert project["apiVersion"] == "argoproj.io/v1alpha1"
assert project["kind"] == "AppProject"
project_name = project["metadata"]["name"]

# 2. Validate ClusterSecretStores
stores = {}
for fname in (
    "external-secrets/cluster-secret-store-aws.yaml",
    "external-secrets/cluster-secret-store-vault.yaml",
    "external-secrets/cluster-secret-store-fake.yaml",
):
    doc = load_yaml(fname)
    assert doc["apiVersion"] == "external-secrets.io/v1beta1"
    assert doc["kind"] == "ClusterSecretStore"
    stores[doc["metadata"]["name"]] = doc

# 3. Validate ApplicationSet targets all 3 environments and references valid stores
appset = load_yaml("applicationsets/platform-multi-cluster.yaml")
assert appset["apiVersion"] == "argoproj.io/v1alpha1"
assert appset["kind"] == "ApplicationSet"
assert appset["spec"]["template"]["spec"]["project"] == project_name
auto_sync = appset["spec"]["template"]["spec"]["syncPolicy"]["automated"]
assert auto_sync["prune"] is True and auto_sync["selfHeal"] is True

elements = appset["spec"]["generators"][0]["list"]["elements"]
envs = {el["env"]: el for el in elements}
assert set(envs.keys()) == {"local-kvm", "aws", "gcp"}, f"Unexpected envs: {envs.keys()}"

for env, el in envs.items():
    assert el["secretStore"] in stores, (
        f"Environment '{env}' references unknown ClusterSecretStore '{el['secretStore']}'"
    )
    overlay_dir = os.path.join(argocd_dir, "overlays", env)
    assert os.path.isfile(os.path.join(overlay_dir, "kustomization.yaml"))
    values = load_yaml(f"overlays/{env}/values.yaml")
    assert values["environment"] == env
    assert values["secretStoreRef"]["name"] == el["secretStore"]
    assert values["storageClass"] == el["storageClass"]
    assert values["ingressClass"] == el["ingressClass"]

# 4. Validate ExternalSecret keys exist in the local/CI fake ClusterSecretStore
ext_secret = load_yaml("external-secrets/external-secret-demo-app.yaml")
assert ext_secret["apiVersion"] == "external-secrets.io/v1beta1"
assert ext_secret["kind"] == "ExternalSecret"
fake_store = stores["platform-fake-store"]
fake_data = {
    entry["key"]: json.loads(entry["value"])
    for entry in fake_store["spec"]["provider"]["fake"]["data"]
}
for item in ext_secret["spec"]["data"]:
    key = item["remoteRef"]["key"]
    prop = item["remoteRef"]["property"]
    assert key in fake_data, f"ExternalSecret key '{key}' missing from fake store"
    assert prop in fake_data[key], (
        f"ExternalSecret property '{prop}' missing in fake store key '{key}'"
    )

print("✅ Offline Argo CD ApplicationSet, Overlays, and ESO consistency checks passed!")
PYEOF

echo "==> [2/3] Checking Kustomize overlay rendering..."
if command -v kubectl >/dev/null 2>&1; then
  for env in local-kvm aws gcp; do
    RENDERED="$(kubectl kustomize "${ARGOCD_DIR}/overlays/${env}")"
    "${PYTHON_BIN}" - "${env}" "${RENDERED}" <<'PYEOF'
import sys
import yaml

env = sys.argv[1]
docs = [d for d in yaml.safe_load_all(sys.argv[2]) if d is not None]
expected_store = {
    "local-kvm": "platform-fake-store",
    "aws": "platform-aws-secrets-manager",
    "gcp": "platform-vault-store",
}[env]

cm = next(d for d in docs if d["kind"] == "ConfigMap")
es = next(d for d in docs if d["kind"] == "ExternalSecret")
assert cm["metadata"]["namespace"] == f"platform-{env}"
assert cm["data"]["ENVIRONMENT"] == env
assert es["metadata"]["namespace"] == f"platform-{env}"
assert es["spec"]["secretStoreRef"]["name"] == expected_store
PYEOF
    echo "   ✅ Overlay '${env}' rendered and verified via kubectl kustomize"
  done
else
  echo "ℹ️ 'kubectl' not found; skipped Kustomize overlay render check."
fi

echo "==> [3/3] Checking kubeconform CRD schema validation..."
if command -v kubeconform >/dev/null 2>&1; then
  CRD_CATALOG="https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json"
  kubeconform \
    -strict \
    -summary \
    -skip Kustomization \
    -schema-location default \
    -schema-location "${CRD_CATALOG}" \
    "${ARGOCD_DIR}/projects" \
    "${ARGOCD_DIR}/applicationsets" \
    "${ARGOCD_DIR}/external-secrets" \
    "${ARGOCD_DIR}/overlays/base/platform-config.yaml" \
    "${REPO_ROOT}/platform/ingress/envoy-gateway/gatewayclass.yaml" \
    "${REPO_ROOT}/platform/ingress/envoy-gateway/gateway.yaml" \
    "${REPO_ROOT}/platform/ingress/gke-gateway/gateway.yaml" \
    "${REPO_ROOT}/platform/storage/cnpg/cluster-ha.yaml" \
    "${REPO_ROOT}/platform/observability/dashboards/ha-autoscaling-dashboard-cm.yaml" \
    "${REPO_ROOT}/platform/observability/monitors/keda-servicemonitor.yaml"

  if command -v kubectl >/dev/null 2>&1; then
    for env in local-kvm aws gcp; do
      kubectl kustomize "${ARGOCD_DIR}/overlays/${env}" | kubeconform \
        -strict \
        -summary \
        -schema-location default \
        -schema-location "${CRD_CATALOG}"
    done
    kubectl kustomize "${REPO_ROOT}/workloads/demo-app" | kubeconform \
      -strict \
      -summary \
      -schema-location default \
      -schema-location "${CRD_CATALOG}"
  fi
  echo "✅ kubeconform schema validation passed for all Argo CD & ESO manifests!"
else
  if [[ "${REQUIRE_KUBECONFORM}" == "true" ]]; then
    echo "❌ 'kubeconform' CLI not found and --require-kubeconform was specified."
    exit 1
  fi
  echo "ℹ️ 'kubeconform' CLI not installed; skipped kubeconform schema check."
fi
