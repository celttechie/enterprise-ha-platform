#!/usr/bin/env bash
# ==============================================================================
# Milestone 6.1: Zero-Install k6 Load Test Runner
# Uses local `k6` binary if installed, otherwise falls back to Docker
# (`grafana/k6:0.54.0` with --network=host).
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROFILE="smoke"
TARGET_URL="http://127.0.0.1:18080"
SUMMARY_EXPORT=""

usage() {
  cat <<'EOF'
Usage: run-load-test.sh [--profile <smoke|surge>] [--target <URL>] [--summary-export <path>]

Options:
  --profile <smoke|surge>   Load profile to run (default: smoke)
  --target <URL>            Base URL of demo-app API or Gateway (default: http://127.0.0.1:18080)
  --summary-export <path>   Optional path to write k6 JSON summary report
  -h, --help                Show this help message and exit
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --profile)
      PROFILE="$2"
      shift 2
      ;;
    --target)
      TARGET_URL="$2"
      shift 2
      ;;
    --summary-export)
      SUMMARY_EXPORT="$2"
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

if [[ "${PROFILE}" != "smoke" && "${PROFILE}" != "surge" ]]; then
  echo "❌ Invalid profile '${PROFILE}'. Supported values: smoke, surge"
  exit 1
fi

echo "==> Running k6 load test (profile=${PROFILE}, target=${TARGET_URL})..."

if command -v k6 >/dev/null 2>&1; then
  EXTRA_ARGS=()
  if [[ -n "${SUMMARY_EXPORT}" ]]; then
    mkdir -p "$(dirname "${SUMMARY_EXPORT}")"
    EXTRA_ARGS+=(--summary-export "${SUMMARY_EXPORT}")
  fi
  k6 run \
    -e "TARGET_URL=${TARGET_URL}" \
    -e "LOAD_PROFILE=${PROFILE}" \
    "${EXTRA_ARGS[@]}" \
    "${SCRIPT_DIR}/surge.js"
elif command -v docker >/dev/null 2>&1; then
  DOCKER_NETWORK="${DOCKER_NETWORK:-host}"
  DOCKER_RUN_ARGS=(--rm --network="${DOCKER_NETWORK}")
  if [[ -n "${DOCKER_USER:-}" ]]; then
    DOCKER_RUN_ARGS+=(--user "${DOCKER_USER}")
  fi
  DOCKER_MOUNTS=(-v "${SCRIPT_DIR}:/scripts:ro")
  DOCKER_ARGS=()
  if [[ -n "${SUMMARY_EXPORT}" ]]; then
    SUMMARY_ABS="$(mkdir -p "$(dirname "${SUMMARY_EXPORT}")" && cd "$(dirname "${SUMMARY_EXPORT}")" && pwd)/$(basename "${SUMMARY_EXPORT}")"
    SUMMARY_DIR="$(dirname "${SUMMARY_ABS}")"
    SUMMARY_FILE="$(basename "${SUMMARY_ABS}")"
    DOCKER_MOUNTS+=(-v "${SUMMARY_DIR}:/out")
    DOCKER_ARGS+=(--summary-export "/out/${SUMMARY_FILE}")
  fi
  docker run "${DOCKER_RUN_ARGS[@]}" \
    "${DOCKER_MOUNTS[@]}" \
    grafana/k6:0.54.0 run \
    -e "TARGET_URL=${TARGET_URL}" \
    -e "LOAD_PROFILE=${PROFILE}" \
    "${DOCKER_ARGS[@]}" \
    /scripts/surge.js
else
  echo "❌ Neither 'k6' nor 'docker' is installed."
  exit 1
fi
