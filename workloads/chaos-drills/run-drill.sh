#!/usr/bin/env bash
# ==============================================================================
# Milestones 6.2 & 6.3: Automated Chaos Drill & Zero-5xx Verification Runner
# Runs the k6 load generator against demo-app while injecting active pod or
# node termination across kind, local-kvm, aws, and gcp targets, then verifies:
#   - 0.00% failed requests (0 HTTP 5xx / dropped connections)
#   - 100.00% HTTP 2xx responses (200 on /healthz, 202 on /ingest)
#   - Full workload self-healing back to desired Ready replicas
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
LOAD_TEST_RUNNER="${REPO_ROOT}/workloads/load-tests/run-load-test.sh"

TARGET="kind"
PROFILE="smoke"
TARGET_URL=""
SUMMARY_EXPORT="/tmp/chaos-drill/summary.json"
NAMESPACE="demo-app"
FAULT_DELAY_SECONDS=3

TEMP_NODEPORT_PATCHED=false
K6_PID=""
K6_ENV=()

usage() {
  cat <<'EOF'
Usage: run-drill.sh [options]

Options:
  --target <kind|local-kvm|aws|gcp>  Target cluster environment (default: kind)
  --profile <smoke|surge>            k6 load profile to execute (default: smoke)
  --target-url <URL>                 Base URL of demo-app API or Gateway
  --summary-export <path>            Path for k6 JSON summary output (default: /tmp/chaos-drill/summary.json)
  --namespace <ns>                   Kubernetes namespace running demo-app (default: demo-app)
  -h, --help                         Show this help message and exit
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target)
      TARGET="$2"
      shift 2
      ;;
    --profile)
      PROFILE="$2"
      shift 2
      ;;
    --target-url)
      TARGET_URL="$2"
      shift 2
      ;;
    --summary-export)
      SUMMARY_EXPORT="$2"
      shift 2
      ;;
    --namespace)
      NAMESPACE="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "❌ Unknown argument: $1"
      usage
      exit 1
      ;;
  esac
done

case "${TARGET}" in
  kind|local-kvm|aws|gcp) ;;
  *)
    echo "❌ Invalid target '${TARGET}'. Supported values: kind, local-kvm, aws, gcp"
    exit 1
    ;;
esac

case "${PROFILE}" in
  smoke|surge) ;;
  *)
    echo "❌ Invalid profile '${PROFILE}'. Supported values: smoke, surge"
    exit 1
    ;;
esac

if [[ ! -x "${LOAD_TEST_RUNNER}" && ! -f "${LOAD_TEST_RUNNER}" ]]; then
  echo "❌ Load test runner not found: ${LOAD_TEST_RUNNER}"
  exit 1
fi

cleanup() {
  if [[ -n "${K6_PID}" ]] && kill -0 "${K6_PID}" 2>/dev/null; then
    kill "${K6_PID}" 2>/dev/null || true
    wait "${K6_PID}" 2>/dev/null || true
  fi
  if [[ "${TEMP_NODEPORT_PATCHED}" == "true" ]]; then
    echo "🧹 Restoring svc/demo-app-api back to ClusterIP..."
    kubectl patch svc demo-app-api -n "${NAMESPACE}" --type=json \
      -p='[{"op":"replace","path":"/spec/type","value":"ClusterIP"},{"op":"remove","path":"/spec/ports/0/nodePort"}]' \
      >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

echo "=============================================================================="
echo "  MILESTONES 6.2 & 6.3: AUTOMATED CHAOS DRILL & ZERO-5XX VERIFICATION"
echo "=============================================================================="
echo "  Target          : ${TARGET}"
echo "  Load Profile    : ${PROFILE}"
echo "  Namespace       : ${NAMESPACE}"
echo "  Summary Export  : ${SUMMARY_EXPORT}"
echo "=============================================================================="

# ------------------------------------------------------------------------------
# 1. Pre-flight health & PDB verification
# ------------------------------------------------------------------------------
echo ""
echo "[1/5] Running pre-flight health & PodDisruptionBudget checks..."
for deploy in demo-app-redis demo-app-api demo-app-worker; do
  kubectl rollout status "deployment/${deploy}" -n "${NAMESPACE}" --timeout=120s
done

for pdb in demo-app-api-pdb demo-app-worker-pdb; do
  ALLOWED="$(kubectl get pdb "${pdb}" -n "${NAMESPACE}" -o jsonpath='{.status.disruptionsAllowed}')"
  if [[ -z "${ALLOWED}" || "${ALLOWED}" -lt 1 ]]; then
    echo "❌ PDB ${pdb} reports disruptionsAllowed=${ALLOWED:-unknown} (expected >= 1)."
    exit 1
  fi
  echo "  ✅ PDB ${pdb}: disruptionsAllowed=${ALLOWED}"
done

# ------------------------------------------------------------------------------
# 2. Resolve target URL & launch background k6 load generator
# ------------------------------------------------------------------------------
if [[ -z "${TARGET_URL}" ]]; then
  if [[ "${TARGET}" == "kind" ]]; then
    SVC_TYPE="$(kubectl get svc demo-app-api -n "${NAMESPACE}" -o jsonpath='{.spec.type}')"
    if [[ "${SVC_TYPE}" != "NodePort" ]]; then
      echo "  ℹ️ Exposing svc/demo-app-api temporarily as NodePort for kind chaos drill..."
      kubectl patch svc demo-app-api -n "${NAMESPACE}" -p '{"spec":{"type":"NodePort"}}' >/dev/null
      TEMP_NODEPORT_PATCHED=true
    fi
    NODE_PORT="$(kubectl get svc demo-app-api -n "${NAMESPACE}" -o jsonpath='{.spec.ports[0].nodePort}')"
    KIND_NODE="$(kubectl get nodes -o jsonpath='{.items[0].metadata.name}')"
    if [[ -z "${NODE_PORT}" ]]; then
      echo "❌ Failed to auto-resolve kind NodePort for svc/demo-app-api."
      exit 1
    fi
    if ! command -v k6 >/dev/null 2>&1 && [[ -n "${KIND_NODE}" ]] && docker inspect "${KIND_NODE}" >/dev/null 2>&1; then
      echo "  ℹ️ Routing Docker k6 via kind node netns (container:${KIND_NODE}) -> 127.0.0.1:${NODE_PORT}"
      TARGET_URL="http://127.0.0.1:${NODE_PORT}"
      K6_ENV=(DOCKER_NETWORK="container:${KIND_NODE}" DOCKER_USER="0:0")
    else
      NODE_IP="$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')"
      if [[ -z "${NODE_IP}" ]]; then
        echo "❌ Failed to auto-resolve kind node InternalIP."
        exit 1
      fi
      TARGET_URL="http://${NODE_IP}:${NODE_PORT}"
    fi
  else
    TARGET_URL="http://127.0.0.1:18080"
  fi
fi

echo ""
echo "[2/5] Starting k6 load test against ${TARGET_URL} (profile=${PROFILE})..."
rm -f "${SUMMARY_EXPORT}"
mkdir -p "$(dirname "${SUMMARY_EXPORT}")"
if [[ ${#K6_ENV[@]} -gt 0 ]]; then
  env "${K6_ENV[@]}" bash "${LOAD_TEST_RUNNER}" \
    --profile "${PROFILE}" \
    --target "${TARGET_URL}" \
    --summary-export "${SUMMARY_EXPORT}" &
else
  bash "${LOAD_TEST_RUNNER}" \
    --profile "${PROFILE}" \
    --target "${TARGET_URL}" \
    --summary-export "${SUMMARY_EXPORT}" &
fi
K6_PID=$!

# ------------------------------------------------------------------------------
# 3. Inject active failure mid-load
# ------------------------------------------------------------------------------
echo ""
echo "[3/5] Waiting ${FAULT_DELAY_SECONDS}s for traffic to ramp before injecting fault..."
sleep "${FAULT_DELAY_SECONDS}"
FAULT_TIME="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"

case "${TARGET}" in
  kind)
    API_POD="$(kubectl get pods -n "${NAMESPACE}" -l app=demo-app-api --field-selector=status.phase=Running -o jsonpath='{.items[0].metadata.name}')"
    WORKER_POD="$(kubectl get pods -n "${NAMESPACE}" -l app=demo-app-worker --field-selector=status.phase=Running -o jsonpath='{.items[0].metadata.name}')"
    if [[ -z "${API_POD}" || -z "${WORKER_POD}" ]]; then
      echo "❌ Could not find running victim pods (api='${API_POD}', worker='${WORKER_POD}')."
      exit 1
    fi
    echo "  ⚡ [${FAULT_TIME}] Deleting active pods: ${API_POD}, ${WORKER_POD} (--wait=false)"
    kubectl delete pod -n "${NAMESPACE}" "${API_POD}" "${WORKER_POD}" --wait=false
    ;;

  local-kvm)
    TFVARS_FILE="${REPO_ROOT}/infra/environments/local-kvm/terraform.tfvars"
    LIBVIRT_URI="${LIBVIRT_DEFAULT_URI:-qemu:///system}"
    CLUSTER_NAME="enterprise-ha"
    if [[ -f "${TFVARS_FILE}" ]]; then
      PARSED_URI="$(grep -E '^libvirt_uri\s*=' "${TFVARS_FILE}" | sed -E 's/.*=\s*"([^"]+)".*/\1/' || true)"
      PARSED_CLUSTER="$(grep -E '^cluster_name\s*=' "${TFVARS_FILE}" | sed -E 's/.*=\s*"([^"]+)".*/\1/' || true)"
      [[ -n "${PARSED_URI}" ]] && LIBVIRT_URI="${PARSED_URI}"
      [[ -n "${PARSED_CLUSTER}" ]] && CLUSTER_NAME="${PARSED_CLUSTER}"
    fi
    WORKER_VM="$(virsh -c "${LIBVIRT_URI}" list --state-running --name | grep -E "^${CLUSTER_NAME}-worker-" | head -n 1 || true)"
    if [[ -z "${WORKER_VM}" ]]; then
      echo "❌ No running worker VM matching '${CLUSTER_NAME}-worker-*' found on ${LIBVIRT_URI}."
      exit 1
    fi
    echo "  ⚡ [${FAULT_TIME}] Terminating KVM worker VM: ${WORKER_VM} (virsh destroy)"
    virsh -c "${LIBVIRT_URI}" destroy "${WORKER_VM}"
    echo "  ℹ️ Reminder: run 'make chaos-restore' after this drill to restart ${WORKER_VM} and verify 6/6 Ready."
    ;;

  aws)
    INSTANCE_ID="$(aws ec2 describe-instances \
      --filters "Name=instance-state-name,Values=running" "Name=instance-lifecycle,Values=spot" \
      --query "Reservations[].Instances[0].InstanceId" \
      --output text | awk '{print $1}')"
    if [[ -z "${INSTANCE_ID}" || "${INSTANCE_ID}" == "None" ]]; then
      echo "❌ No running AWS Spot worker instance found to terminate."
      exit 1
    fi
    echo "  ⚡ [${FAULT_TIME}] Terminating AWS Spot worker instance: ${INSTANCE_ID}"
    aws ec2 terminate-instances --instance-ids "${INSTANCE_ID}" >/dev/null
    echo "  ℹ️ Spot NodeGroup/ASG will automatically replace ${INSTANCE_ID}."
    ;;

  gcp)
    VM_ENTRY="$(gcloud compute instances list \
      --filter="status=RUNNING AND scheduling.provisioningModel=SPOT" \
      --format="value(name,zone)" | head -n 1 || true)"
    if [[ -z "${VM_ENTRY}" ]]; then
      echo "❌ No running GCP Spot worker VM found to delete."
      exit 1
    fi
    VM_NAME="$(awk '{print $1}' <<< "${VM_ENTRY}")"
    VM_ZONE="$(awk '{print $2}' <<< "${VM_ENTRY}")"
    echo "  ⚡ [${FAULT_TIME}] Deleting GCP Spot worker VM: ${VM_NAME} (zone=${VM_ZONE})"
    gcloud compute instances delete "${VM_NAME}" --zone="${VM_ZONE}" --quiet
    echo "  ℹ️ GKE Managed Instance Group will automatically recreate a replacement Spot VM."
    ;;
esac

# ------------------------------------------------------------------------------
# 4. Wait for load test completion & verify self-healing
# ------------------------------------------------------------------------------
echo ""
echo "[4/5] Waiting for k6 load test (PID=${K6_PID}) to finish..."
K6_EXIT=0
wait "${K6_PID}" || K6_EXIT=$?
K6_PID=""
echo "  k6 exited with status: ${K6_EXIT}"

echo "  Verifying demo-app deployments self-healed to Ready..."
for deploy in demo-app-api demo-app-worker; do
  kubectl rollout status "deployment/${deploy}" -n "${NAMESPACE}" --timeout=180s
done
kubectl get deployments -n "${NAMESPACE}" -l app.kubernetes.io/part-of=enterprise-ha-platform
kubectl get pdb -n "${NAMESPACE}"

# ------------------------------------------------------------------------------
# 5. Parse k6 JSON summary and enforce zero-5xx / 100% HTTP 2xx SLA
# ------------------------------------------------------------------------------
echo ""
echo "[5/5] Verifying zero dropped requests (0% failed / 0 5xx) and 100% HTTP 2xx..."
if [[ ! -s "${SUMMARY_EXPORT}" ]]; then
  echo "❌ Missing or empty k6 summary export: ${SUMMARY_EXPORT}"
  exit 1
fi

PYTHON_BIN="python3"
if [[ -x "${REPO_ROOT}/.venv/bin/python3" ]]; then
  PYTHON_BIN="${REPO_ROOT}/.venv/bin/python3"
fi

"${PYTHON_BIN}" - "${SUMMARY_EXPORT}" "${K6_EXIT}" <<'PY'
import json
import sys

summary_path = sys.argv[1]
k6_exit = int(sys.argv[2])

with open(summary_path, "r", encoding="utf-8") as fh:
    data = json.load(fh)

metrics = data.get("metrics", {})


def metric_values(name):
    entry = metrics.get(name, {})
    return entry.get("values", entry)


failed_vals = metric_values("http_req_failed")
ingest_vals = metric_values("ingest_2xx_rate")
reqs_vals = metric_values("http_reqs")
dur_vals = metric_values("http_req_duration")
jobs_vals = metric_values("ingest_jobs_sent")

total_reqs = int(reqs_vals.get("count", 0))
failed_passes = int(failed_vals.get("passes", -1))
failed_rate = float(failed_vals.get("rate", failed_vals.get("value", -1.0)))
ingest_rate = float(ingest_vals.get("rate", ingest_vals.get("value", -1.0)))
ingest_jobs = int(jobs_vals.get("count", 0))
p95_ms = float(dur_vals.get("p(95)", -1.0))

print("==============================================================================")
print("  CHAOS DRILL METRICS SUMMARY")
print("==============================================================================")
print(f"  Total Requests    : {total_reqs}")
print(f"  Ingest Jobs Sent  : {ingest_jobs}")
print(f"  Failed Requests   : {failed_passes} (rate={failed_rate * 100:.2f}%)")
print(f"  HTTP 2xx Rate     : {ingest_rate * 100:.2f}%")
print(f"  Latency p(95)     : {p95_ms:.2f} ms")
print(f"  k6 Exit Code      : {k6_exit}")
print("==============================================================================")

errors = []
if total_reqs <= 0:
    errors.append("No HTTP requests recorded in k6 summary")
if failed_passes != 0:
    errors.append(f"Expected 0 failed requests (0 5xx), got {failed_passes} (details={failed_vals})")
if failed_rate != 0.0:
    errors.append(f"Expected 0.00% http_req_failed rate, got {failed_rate * 100:.4f}%")
if ingest_rate != 1.0:
    errors.append(f"Expected 100.00% ingest_2xx_rate, got {ingest_rate * 100:.4f}% (details={ingest_vals})")
if k6_exit != 0:
    errors.append(f"k6 exited non-zero ({k6_exit})")

if errors:
    print("❌ CHAOS DRILL FAILED:")
    for err in errors:
        print(f"   - {err}")
    sys.exit(1)

print("✅ MILESTONES 6.2 & 6.3 PASSED: 0.00% failed (0 5xx), 100.00% HTTP 2xx, self-healed!")
PY
