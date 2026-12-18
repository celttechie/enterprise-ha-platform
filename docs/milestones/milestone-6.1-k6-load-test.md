# Milestone 6.1: `k6` Load Generation Suite (`surge.js`)

* **Status:** Complete & Validated (`surge.js` Dual-Profile Scenarios, Zero-Install Docker Runner, `make load-test`, and Live `kind` + `grafana/k6:0.54.0` Smoke E2E Verified)
* **Target Environments:** `local-kvm` (Envoy Gateway), `aws` (Envoy Gateway), `gcp` (GKE Managed Gateway), `kind` (port-forward)
* **Architecture References:** [ADR-0004: Event-Driven Autoscaling with KEDA](../adr/0004-event-driven-autoscaling-with-keda.md), [Milestone 5.1: Decoupled Microservice Workload](milestone-5.1-decoupled-microservice-workload.md), [Milestone 5.3: KEDA ScaledObject](milestone-5.3-keda-scaledobject.md), [Demonstration Runbook](../operations/demonstration-runbook.md)
* **Date:** 2026-12-18

---

## 1. Overview & Objective

**Milestone 6.1** opens **Phase 6 (Automated Chaos Drills & Media Capture)** with a production-ready **k6** load generator aligned directly to `workloads/demo-app` and Gateway API:

1. **Dual Load Profiles ([`surge.js`](../../workloads/load-tests/surge.js)):**
   - `surge` (Black Friday profile): `ramping-arrival-rate` scaling `50 → 500 → 2,000 RPS` (`preAllocatedVUs: 100`, `maxVUs: 600`) over `2m`.
   - `smoke` (fast verification profile): `constant-vus` (`10` VUs, `10s`) for `kind` and local pre-flight runs.
2. **Workload Contract Alignment:** Mixes `90%` `POST /ingest` (asserting HTTP **`202`** and `queued === true`) with `10%` `GET /healthz` (asserting HTTP **`200`**), enforcing `http_req_failed < 0.1%`, `p(95) < 500ms`, and `ingest_2xx_rate > 99.9%`.
3. **Zero-Install Runner ([`run-load-test.sh`](../../workloads/load-tests/run-load-test.sh)):** Uses a local `k6` binary if installed, otherwise seamlessly runs `grafana/k6:0.54.0` via Docker with `--network=host` and optional `--summary-export` JSON output for M6.4 reporting.

---

## 2. File Layout

* [`workloads/load-tests/surge.js`](../../workloads/load-tests/surge.js): Parameterized k6 script (`TARGET_URL`, `LOAD_PROFILE`) with custom `ingest_jobs_sent` and `ingest_2xx_rate` metrics.
* [`workloads/load-tests/run-load-test.sh`](../../workloads/load-tests/run-load-test.sh): CLI wrapper supporting `--profile`, `--target`, and `--summary-export` with automatic Docker fallback.
* [`workloads/load-tests/README.md`](../../workloads/load-tests/README.md): Usage guide for local, Envoy Gateway, and GKE Gateway targeting.
* [`Makefile`](../../Makefile): Added `make load-test` target.

---

## 3. Verification & Validation

1. **Static & Unit Tests (`make ci`):** Verified `run-load-test.sh --help` exits 0 and prints usage via `tests/test_sanity.py` (`test_load_test_script_help`).
2. **Live `kind` + Docker `k6` E2E Test (`k6-e2e`):** Ran `run-load-test.sh --profile smoke --target http://127.0.0.1:18080` against live `demo-app` pods under `PodSecurity: restricted` using `grafana/k6:0.54.0`—all SRE thresholds passed (`0.00%` failed requests, `100%` HTTP `200`/`202`).
