# Milestones 6.2 & 6.3: Automated Chaos Drill & Zero-5xx Verification

* **Status:** Complete & Validated (Graceful `SIGTERM` Drain, Multi-Target `run-drill.sh`, `make ci`, and Live `kind` Chaos E2E Verified)
* **Target Environments:** `kind` (pod eviction), `local-kvm` (Talos worker VM destruction), `aws` (Spot EC2 termination), `gcp` (Spot GCE VM deletion)
* **Architecture References:** [ADR-0004: Event-Driven Autoscaling with KEDA](../adr/0004-event-driven-autoscaling-with-keda.md), [Milestone 5.2: PDBs, Anti-Affinity & NetworkPolicies](milestone-5.2-pdb-affinity-and-netpol.md), [Milestone 6.1: k6 Load Generation Suite](milestone-6.1-k6-load-test.md), [Demonstration Runbook](../operations/demonstration-runbook.md)
* **Date:** 2026-12-18

---

## 1. Overview & Objective

**Milestones 6.2 & 6.3** deliver automated active failure injection coupled with `k6` load generation and strict SLA enforcement:

1. **Graceful Connection Drain ([`workloads/demo-app/src/api.py`](../../workloads/demo-app/src/api.py)):** Handles `SIGTERM`/`SIGINT` by waiting `SHUTDOWN_DRAIN_SECONDS` (default `1.0s`) in a background daemon thread before calling `server.shutdown()`, giving `kube-proxy` and Gateway API controllers time to remove the terminating pod from Service `Endpoints`/`EndpointSlice` without deadlocking `ThreadingHTTPServer`.
2. **Multi-Target Chaos Runner ([`workloads/chaos-drills/run-drill.sh`](../../workloads/chaos-drills/run-drill.sh)):** Supports `--target <kind|local-kvm|aws|gcp>`, `--profile <smoke|surge>`, `--target-url <URL>`, `--summary-export <path>`, and `--namespace <ns>`:
   - Verifies pre-flight rollout health (`demo-app-redis`, `demo-app-api`, `demo-app-worker`) and `PodDisruptionBudget` headroom (`disruptionsAllowed >= 1`).
   - Launches `workloads/load-tests/run-load-test.sh` in the background (auto-exposing `svc/demo-app-api` temporarily as `NodePort` on `kind` when `--target-url` is omitted, restoring `ClusterIP` on exit).
   - Injects active failure mid-load (`kubectl delete pod --wait=false` for 1 API + 1 worker pod on `kind`, `virsh destroy` for a worker VM on `local-kvm`, `aws ec2 terminate-instances` for a Spot instance on `aws`, or `gcloud compute instances delete` for a Spot VM on `gcp`).
   - Waits for `k6` completion and confirms `demo-app-api` and `demo-app-worker` self-heal back to desired `Ready` replicas.
3. **Zero-5xx / 100% HTTP 2xx Gate (M6.3):** Parses the `k6` JSON summary export and fails unless `http_req_failed` reports `0` failed requests (`0.00%`), `ingest_2xx_rate` equals `100.00%` (`200` on `/healthz`, `202` on `/ingest`), and `k6` exits `0`.

---

## 2. File Layout

* [`workloads/demo-app/src/api.py`](../../workloads/demo-app/src/api.py): Added `_install_signal_handlers` for non-blocking graceful `SIGTERM`/`SIGINT` drain and clean `server.server_close()`.
* [`workloads/load-tests/run-load-test.sh`](../../workloads/load-tests/run-load-test.sh): Added optional `DOCKER_NETWORK` (default `host`) and `DOCKER_USER` overrides for seamless container-network targeting on `kind`.
* [`workloads/chaos-drills/run-drill.sh`](../../workloads/chaos-drills/run-drill.sh): Executable multi-target chaos orchestration and JSON summary verifier (invoked directly or via `make demo`), routing Docker `k6` through the `kind` node network namespace when `k6` is not installed locally.
* [`tests/test_sanity.py`](../../tests/test_sanity.py): Added file checks and `test_chaos_drill_script_help`.

---

## 3. Verification & Validation

1. **Static & Unit Tests (`make ci`):** Verified YAML/Python linting, OpenTofu formatting/validation, Crossplane rendering, GitOps schema validation, and `tests/test_sanity.py` (`25/25` tests passing).
2. **Live `kind` E2E Chaos Drill (`chaos-e2e`):** Ran `bash workloads/chaos-drills/run-drill.sh --target kind --profile smoke --summary-export /tmp/chaos-drill/e2e-summary.json` against live `demo-app` pods under `PodSecurity: restricted` (auto-routed via `container:chaos-e2e-control-plane` to `NodePort` `127.0.0.1:30080`):
   - **Pre-flight PDBs:** `demo-app-api-pdb` (`disruptionsAllowed=1`), `demo-app-worker-pdb` (`disruptionsAllowed=1`).
   - **Active Fault Injection:** Deleted `demo-app-api-5f546c88b4-rxnhh` and `demo-app-worker-f6cd5c4d7-n74rb` (`--wait=false`) at `t=3s` (`2026-12-18T22:04:49Z`) under active `10` VU load.
   - **Metrics:** `937` total requests (`856` `POST /ingest` jobs sent, `81` `GET /healthz`), **`0` failed requests (`0.00%` / `0` 5xx)**, **`100.00%` HTTP 2xx** (`1793/1793` checks), **`p(95)=4.07 ms`** (`max=98.20 ms`, `k6` exit `0`).
   - **Recovery:** Both `demo-app-api` and `demo-app-worker` self-healed back to `2/2` Ready (`demo-app-redis` `1/1` Ready) with `disruptionsAllowed=1` restored.
