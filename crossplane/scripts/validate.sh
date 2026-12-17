#!/usr/bin/env bash
# ==============================================================================
# Crossplane Local & CI Validation Script
# Validates XRD, Composition, Function, Provider, and Example manifests offline
# and executes `crossplane render` when the Crossplane CLI + Docker are present.
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CROSSPLANE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${CROSSPLANE_DIR}/.." && pwd)"

REQUIRE_RENDER=false
if [[ "${1:-}" == "--require-render" ]]; then
  REQUIRE_RENDER=true
elif [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
  echo "Usage: validate.sh [--require-render]"
  echo ""
  echo "Validates Crossplane XRD, Composition, and example manifests offline,"
  echo "and runs 'crossplane render' if the Crossplane CLI and Docker are available."
  exit 0
fi

PYTHON_BIN="${REPO_ROOT}/.venv/bin/python3"
if [[ ! -x "${PYTHON_BIN}" ]]; then
  PYTHON_BIN="python3"
fi

echo "==> [1/2] Running offline Crossplane schema and patch-path validation..."
"${PYTHON_BIN}" - "${CROSSPLANE_DIR}" <<'PYEOF'
import os
import re
import sys
import yaml

cp_dir = sys.argv[1]


def load_yaml_docs(rel_path):
    path = os.path.join(cp_dir, rel_path)
    with open(path, "r", encoding="utf-8") as fh:
        docs = [d for d in yaml.safe_load_all(fh) if d is not None]
    assert docs, f"No YAML documents found in {rel_path}"
    return docs


# 1. Validate XRD
xrd = load_yaml_docs("apis/platform-namespace/definition.yaml")[0]
assert xrd["apiVersion"] == "apiextensions.crossplane.io/v1"
assert xrd["kind"] == "CompositeResourceDefinition"
group = xrd["spec"]["group"]
plural = xrd["spec"]["names"]["plural"]
expected_name = f"{plural}.{group}"
assert xrd["metadata"]["name"] == expected_name, (
    f"XRD metadata.name must be '{expected_name}', got '{xrd['metadata']['name']}'"
)
assert xrd["spec"]["claimNames"]["kind"] == "PlatformNamespace"

v1alpha1 = next(v for v in xrd["spec"]["versions"] if v["name"] == "v1alpha1")
param_schema = (
    v1alpha1["schema"]["openAPIV3Schema"]["properties"]["spec"]["properties"]["parameters"]
)
allowed_params = set(param_schema["properties"].keys())
required_params = set(param_schema["required"])

# 2. Validate Function definition
fn_doc = load_yaml_docs("functions/functions.yaml")[0]
assert fn_doc["kind"] == "Function"
fn_name = fn_doc["metadata"]["name"]

# 3. Validate Composition
comp = load_yaml_docs("apis/platform-namespace/composition.yaml")[0]
assert comp["apiVersion"] == "apiextensions.crossplane.io/v1"
assert comp["kind"] == "Composition"
assert comp["spec"]["mode"] == "Pipeline"
assert comp["spec"]["compositeTypeRef"]["apiVersion"] == f"{group}/v1alpha1"
assert comp["spec"]["compositeTypeRef"]["kind"] == xrd["spec"]["names"]["kind"]

pipeline = comp["spec"]["pipeline"]
assert len(pipeline) >= 1
step = pipeline[0]
assert step["functionRef"]["name"] == fn_name
resources = step["input"]["resources"]
assert len(resources) == 4, f"Expected 4 composed resources, found {len(resources)}"

for res in resources:
    for patch in res.get("patches", []):
        from_path = patch["fromFieldPath"]
        assert from_path.startswith("spec.parameters."), (
            f"Unexpected patch source '{from_path}' in resource '{res['name']}'"
        )
        field = from_path.split(".", 2)[2]
        assert field in allowed_params, (
            f"Patch references undefined XRD parameter '{field}' in resource '{res['name']}'"
        )

# 4. Validate Examples against XRD schema
for example_rel, expected_kind in [
    ("examples/platform-namespace-claim.yaml", "PlatformNamespace"),
    ("examples/platform-namespace-xr.yaml", "XPlatformNamespace"),
]:
    doc = load_yaml_docs(example_rel)[0]
    assert doc["apiVersion"] == f"{group}/v1alpha1"
    assert doc["kind"] == expected_kind
    params = doc["spec"]["parameters"]
    missing = required_params - set(params.keys())
    assert not missing, f"{example_rel} missing required parameters: {missing}"
    unknown = set(params.keys()) - allowed_params
    assert not unknown, f"{example_rel} has unknown parameters: {unknown}"
    ns_pattern = param_schema["properties"]["namespaceName"]["pattern"]
    assert re.match(ns_pattern, params["namespaceName"]), (
        f"{example_rel} namespaceName '{params['namespaceName']}' violates pattern {ns_pattern}"
    )
    for enum_field in ("tier", "environment", "podSecurityStandard"):
        if enum_field in params:
            allowed = param_schema["properties"][enum_field]["enum"]
            assert params[enum_field] in allowed, (
                f"{example_rel} {enum_field}='{params[enum_field]}' not in {allowed}"
            )

print("✅ Offline Crossplane XRD, Composition, Function, and Example validation passed!")
PYEOF

echo "==> [2/2] Checking local 'crossplane render' verification..."
if command -v crossplane >/dev/null 2>&1; then
  RENDERED="$(crossplane render \
    "${CROSSPLANE_DIR}/examples/platform-namespace-xr.yaml" \
    "${CROSSPLANE_DIR}/apis/platform-namespace/composition.yaml" \
    "${CROSSPLANE_DIR}/functions/functions.yaml")"

  "${PYTHON_BIN}" - "${RENDERED}" <<'PYEOF'
import sys
import yaml

docs = [d for d in yaml.safe_load_all(sys.argv[1]) if d is not None]
# Expect 1 XR + 4 composed Object resources
objects = [d for d in docs if d.get("kind") == "Object"]
assert len(objects) == 4, f"Expected 4 rendered Object resources, got {len(objects)}"

inner_kinds = {obj["spec"]["forProvider"]["manifest"]["kind"] for obj in objects}
expected_kinds = {"Namespace", "ResourceQuota", "LimitRange", "NetworkPolicy"}
assert inner_kinds == expected_kinds, f"Rendered kinds mismatch: {inner_kinds} != {expected_kinds}"

ns_obj = next(
    obj for obj in objects if obj["spec"]["forProvider"]["manifest"]["kind"] == "Namespace"
)
ns_meta = ns_obj["spec"]["forProvider"]["manifest"]["metadata"]
assert ns_meta["name"] == "payments-api"
assert ns_meta["labels"]["pod-security.kubernetes.io/enforce"] == "restricted"
assert ns_meta["labels"]["platform.enterprise-ha.io/team"] == "payments"

rq_obj = next(
    obj for obj in objects if obj["spec"]["forProvider"]["manifest"]["kind"] == "ResourceQuota"
)
rq_hard = rq_obj["spec"]["forProvider"]["manifest"]["spec"]["hard"]
assert rq_hard["requests.cpu"] == "4", f"Expected medium tier requests.cpu=4, got {rq_hard}"
assert rq_hard["limits.memory"] == "16Gi", f"Expected medium tier limits.memory=16Gi, got {rq_hard}"

print("✅ 'crossplane render' verified all 4 composed resources and medium-tier patches!")
PYEOF
else
  if [[ "${REQUIRE_RENDER}" == "true" ]]; then
    echo "❌ 'crossplane' CLI not found and --require-render was specified."
    exit 1
  fi
  echo "ℹ️ 'crossplane' CLI not installed; skipped live 'crossplane render' step."
  echo "   Install via: curl -sL https://raw.githubusercontent.com/crossplane/crossplane/master/install.sh | sh"
fi
