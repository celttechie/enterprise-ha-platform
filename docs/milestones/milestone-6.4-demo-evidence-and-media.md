# Milestone 6.4: Demo Evidence, Grafana Dashboard Export & Animated Terminal Capture

* **Status:** Complete & Validated (Live `kind` E2E Capture, Published JSON/SVG Evidence Artifacts, Runbook Updated, and `make ci` Verified)
* **Target Environments:** `kind`, `local-kvm`, `aws`, `gcp`
* **Architecture References:** [Milestone 4.4: Prometheus & Grafana](milestone-4.4-prometheus-and-grafana.md), [Milestone 6.1: k6 Load Generation Suite](milestone-6.1-k6-load-test.md), [Milestones 6.2 & 6.3: Automated Chaos Drill & Zero-5xx](milestone-6.2-and-6.3-chaos-drill-and-zero-5xx.md), [Demonstration Runbook](../operations/demonstration-runbook.md)
* **Date:** 2026-12-18

---

## 1. Overview & Objective

**Milestone 6.4** closes **Phase 6** and the full platform roadmap by automating publication-ready evidence capture directly from real chaos drill executions:

![Enterprise HA Chaos Drill Demo](../evidence/chaos-drill-demo.svg)

### Published Evidence Artifacts
* **[`k6-chaos-summary.json`](../evidence/k6-chaos-summary.json):** Pretty-printed, user-owned `grafana/k6:0.54.0` JSON summary from the live `kind` chaos drill (`964` total requests, `878` `POST /ingest` jobs sent, `0` failed requests / `0.00%` 5xx, `100.00%` HTTP 2xx, `p(95)=4.24 ms`).
* **[`enterprise-ha-overview-dashboard.json`](../evidence/enterprise-ha-overview-dashboard.json):** Exported M4.4 **Enterprise HA & Autoscaling Overview** Grafana dashboard (`uid: enterprise-ha-overview`, 4 panels).
* **[`chaos-drill-demo.svg`](../evidence/chaos-drill-demo.svg):** Self-contained animated split-pane SVG (`960×540`, zero external dependencies) pairing a `k9s`-style workload/PDB view with the `run-drill.sh` timeline and verified `k6` metrics.

---

## 2. File Layout

* [`scripts/render_demo_svg.py`](../../scripts/render_demo_svg.py): Zero-dependency Python renderer producing the animated split-pane SVG from any `k6` JSON summary export.
* [`workloads/chaos-drills/capture-demo-evidence.sh`](../../workloads/chaos-drills/capture-demo-evidence.sh): End-to-end wrapper orchestrating `run-drill.sh`, rewriting user-owned `k6` JSON output, exporting the M4.4 Grafana dashboard (live `--grafana-url` API or ConfigMap source), and rendering the demo SVG.
* [`Makefile`](../../Makefile): Added `make capture-evidence` (`TARGET=kind|local-kvm|aws|gcp LOAD_PROFILE=smoke|surge`).
* [`docs/operations/demonstration-runbook.md`](../operations/demonstration-runbook.md): Updated to reference `make load-test`, `make demo`, and `make capture-evidence` alongside the interactive `tmux`/`k9s`/`ffmpeg` workflow.
* [`tests/test_sanity.py`](../../tests/test_sanity.py): Added `docs/evidence` checks, `test_capture_evidence_script_help`, and `test_published_demo_evidence_artifacts`.

---

## 3. Verification & Validation

1. **Live `kind` E2E Capture (`evidence-e2e`):** Ran `bash workloads/chaos-drills/capture-demo-evidence.sh --target kind --profile smoke --output-dir docs/evidence`:
   - **Pre-flight PDBs:** `demo-app-api-pdb` (`disruptionsAllowed=1`), `demo-app-worker-pdb` (`disruptionsAllowed=1`).
   - **Active Fault Injection:** Deleted `demo-app-api-5f546c88b4-ch4sj` and `demo-app-worker-f6cd5c4d7-m6dzq` (`--wait=false`) at `t=3s` (`2026-12-18T22:12:27Z`) under `10` VU load.
   - **Metrics:** `964` total requests (`878` `POST /ingest` → `202`, `86` `GET /healthz` → `200`), **`0` failed (`0.00%` / `0` 5xx)**, **`100.00%` HTTP 2xx** (`1842/1842` checks), **`p(95)=4.24 ms`** (`max=68.90 ms`, `k6` exit `0`).
   - **Recovery:** Both `demo-app-api` and `demo-app-worker` self-healed to `2/2` Ready; `svc/demo-app-api` restored to `ClusterIP`.
2. **Static & Unit Tests (`make ci`):** Verified YAML/Python linting, OpenTofu checks, Crossplane/GitOps validation, and `tests/test_sanity.py` including automated verification of all 3 published evidence artifacts (`27/27` tests passing).
