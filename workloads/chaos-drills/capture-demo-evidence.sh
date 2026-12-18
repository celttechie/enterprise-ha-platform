#!/usr/bin/env bash
# ==============================================================================
# Milestone 6.4: Automated Demo Evidence Capture
# Runs the chaos drill against the selected target and writes publication-ready
# evidence artifacts into --output-dir (default: docs/evidence):
#   1. k6-chaos-summary.json                 (user-owned pretty k6 JSON report)
#   2. enterprise-ha-overview-dashboard.json (exported M4.4 Grafana dashboard)
#   3. chaos-drill-demo.svg                  (animated split-pane demo SVG)
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
DRILL_RUNNER="${REPO_ROOT}/workloads/chaos-drills/run-drill.sh"
SVG_RENDERER="${REPO_ROOT}/scripts/render_demo_svg.py"
DASHBOARD_CM="${REPO_ROOT}/platform/observability/dashboards/ha-autoscaling-dashboard-cm.yaml"

TARGET="kind"
PROFILE="smoke"
OUTPUT_DIR="${REPO_ROOT}/docs/evidence"
GRAFANA_URL=""
TARGET_URL=""

usage() {
  cat <<'EOF'
Usage: capture-demo-evidence.sh [options]

Options:
  --target <kind|local-kvm|aws|gcp>  Target cluster environment (default: kind)
  --profile <smoke|surge>            k6 load profile to execute (default: smoke)
  --output-dir <dir>                 Output directory for evidence artifacts (default: docs/evidence)
  --grafana-url <URL>                Optional live Grafana base URL for dashboard export
  --target-url <URL>                 Optional base URL passed through to run-drill.sh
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
    --output-dir)
      OUTPUT_DIR="$2"
      shift 2
      ;;
    --grafana-url)
      GRAFANA_URL="$2"
      shift 2
      ;;
    --target-url)
      TARGET_URL="$2"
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

PYTHON_BIN="python3"
if [[ -x "${REPO_ROOT}/.venv/bin/python3" ]]; then
  PYTHON_BIN="${REPO_ROOT}/.venv/bin/python3"
fi

mkdir -p "${OUTPUT_DIR}"
WORK_TMP="$(mktemp -d /tmp/capture-evidence.XXXXXX)"
RAW_SUMMARY="${WORK_TMP}/k6-raw-summary.json"
DRILL_LOG="${WORK_TMP}/drill.log"
SUMMARY_OUT="${OUTPUT_DIR}/k6-chaos-summary.json"
DASHBOARD_OUT="${OUTPUT_DIR}/enterprise-ha-overview-dashboard.json"
SVG_OUT="${OUTPUT_DIR}/chaos-drill-demo.svg"

cleanup() {
  rm -rf "${WORK_TMP}" 2>/dev/null || {
    if command -v docker >/dev/null 2>&1; then
      docker run --rm --user 0:0 -v "${WORK_TMP}:/work" --entrypoint /bin/sh grafana/k6:0.54.0 \
        -c 'rm -rf /work/*' >/dev/null 2>&1 || true
      rm -rf "${WORK_TMP}" >/dev/null 2>&1 || true
    fi
  }
}
trap cleanup EXIT

echo "=============================================================================="
echo "  MILESTONE 6.4: DEMO EVIDENCE CAPTURE"
echo "=============================================================================="
echo "  Target      : ${TARGET}"
echo "  Profile     : ${PROFILE}"
echo "  Output Dir  : ${OUTPUT_DIR}"
echo "=============================================================================="

# 1. Execute chaos drill and capture raw k6 JSON summary
DRILL_ARGS=(
  --target "${TARGET}"
  --profile "${PROFILE}"
  --summary-export "${RAW_SUMMARY}"
)
if [[ -n "${TARGET_URL}" ]]; then
  DRILL_ARGS+=(--target-url "${TARGET_URL}")
fi

echo ""
echo "[1/3] Running chaos drill and capturing k6 summary..."
bash "${DRILL_RUNNER}" "${DRILL_ARGS[@]}" 2>&1 | tee "${DRILL_LOG}"

# Rewrite k6 JSON summary as a user-owned, readable, pretty-printed file.
"${PYTHON_BIN}" - "${RAW_SUMMARY}" "${SUMMARY_OUT}" <<'PY'
import json
import sys

with open(sys.argv[1], "r", encoding="utf-8") as src:
    data = json.load(src)
with open(sys.argv[2], "w", encoding="utf-8") as dst:
    json.dump(data, dst, indent=2, sort_keys=True)
    dst.write("\n")
PY
echo "  ✅ Wrote ${SUMMARY_OUT}"

# Extract victim pod or VM names from the drill log for the demo SVG.
VICTIMS="$("${PYTHON_BIN}" - "${DRILL_LOG}" <<'PY'
import re
import sys

text = open(sys.argv[1], "r", encoding="utf-8", errors="replace").read()
patterns = [
    r"Deleting active pods:\s*(.+?)\s*\(--wait=false\)",
    r"Terminating KVM worker VM:\s*(\S+)",
    r"Terminating AWS Spot worker instance:\s*(\S+)",
    r"Deleting GCP Spot worker VM:\s*(\S+)",
]
for pat in patterns:
    match = re.search(pat, text)
    if match:
        print(match.group(1).strip())
        break
PY
)"

# 2. Export M4.4 Grafana dashboard JSON (live API if provided, else ConfigMap source)
echo ""
echo "[2/3] Exporting M4.4 Grafana dashboard JSON..."
if [[ -n "${GRAFANA_URL}" ]]; then
  API_URL="${GRAFANA_URL%/}/api/dashboards/uid/enterprise-ha-overview"
  echo "  Fetching live dashboard from ${API_URL}..."
  curl -fsSL "${API_URL}" | "${PYTHON_BIN}" - "${DASHBOARD_OUT}" <<'PY'
import json
import sys

payload = json.load(sys.stdin)
dashboard = payload.get("dashboard", payload)
with open(sys.argv[1], "w", encoding="utf-8") as dst:
    json.dump(dashboard, dst, indent=2)
    dst.write("\n")
PY
else
  "${PYTHON_BIN}" - "${DASHBOARD_CM}" "${DASHBOARD_OUT}" <<'PY'
import json
import sys
import yaml

with open(sys.argv[1], "r", encoding="utf-8") as src:
    cm = yaml.safe_load(src)
dashboard = json.loads(cm["data"]["enterprise-ha-overview.json"])
with open(sys.argv[2], "w", encoding="utf-8") as dst:
    json.dump(dashboard, dst, indent=2)
    dst.write("\n")
PY
fi
echo "  ✅ Wrote ${DASHBOARD_OUT}"

# 3. Render animated split-pane terminal SVG
echo ""
echo "[3/3] Rendering animated split-pane SVG..."
"${PYTHON_BIN}" "${SVG_RENDERER}" \
  --summary "${SUMMARY_OUT}" \
  --output "${SVG_OUT}" \
  --target "${TARGET}" \
  --profile "${PROFILE}" \
  --victims "${VICTIMS}"

echo ""
echo "=============================================================================="
echo "✅ MILESTONE 6.4 EVIDENCE CAPTURE COMPLETE"
echo "   - ${SUMMARY_OUT}"
echo "   - ${DASHBOARD_OUT}"
echo "   - ${SVG_OUT}"
echo "=============================================================================="
