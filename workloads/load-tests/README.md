# Synthetic Load Testing (`workloads/load-tests/`)

Implements **Milestone 6.1** using **k6** to validate `workloads/demo-app` behind Envoy Gateway, GKE Managed Gateway, or local port-forwarding.

---

## Load Profiles (`surge.js`)

| Profile | Executor | Scale | Duration | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `smoke` (default in runner) | `constant-vus` | 10 VUs | `10s` | Fast local / `kind` / CI E2E verification |
| `surge` | `ramping-arrival-rate` | 50 → 500 → **2,000 RPS** (up to 600 VUs) | `2m` | Black Friday surge & KEDA autoscaling drill |

### Traffic Mix & SRE Thresholds
* **90%** `POST /ingest` (`{"order_id": "k6-<vu>-<iter>", "source": "k6-<profile>"}`) — asserts HTTP **`202`** and `queued === true`.
* **10%** `GET /healthz` — asserts HTTP **`200`**.
* **Thresholds:** `http_req_failed < 0.1%`, `http_req_duration p(95) < 500ms`, `ingest_2xx_rate > 99.9%`.

---

## Running Load Tests

`run-load-test.sh` automatically uses a local `k6` binary if present, or falls back to `grafana/k6:0.54.0` via Docker (`--network=host`):

```bash
# Fast smoke check against local port-forward
make load-test

# Black Friday surge against Envoy Gateway or GKE Gateway IP
bash workloads/load-tests/run-load-test.sh \
  --profile surge \
  --target http://<GATEWAY_EXTERNAL_IP> \
  --summary-export reports/k6-surge-summary.json
```
