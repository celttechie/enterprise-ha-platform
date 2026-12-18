# Demonstration Runbook & Media Recording Guide

Step-by-step procedures for executing live High Availability drills, synthetic load surges, and capturing publication-quality screenshots and videos.

---

## 1. Pre-Flight Preparation

Before recording or presenting:
1. Verify workstation tooling:
   ```bash
   make doctor
   ```
2. Confirm cluster connectivity:
   ```bash
   kubectl get nodes -o wide
   ```
3. Open two terminal windows or configure a split-pane layout (e.g. using `tmux` or multiple terminal panes):
   * **Pane 1 (Left):** `k9s` or `watch -n 1 'kubectl get pods -o wide'`
   * **Pane 2 (Top Right):** Load generation runner (`k6 run workloads/load-tests/surge.js`)
   * **Pane 3 (Bottom Right):** Chaos trigger console

---

## 2. Step-by-Step Demonstration Flow

### Step 1: Baseline Steady State
* Deploy baseline application (2 replicas distributed across different nodes/AZs).
* Confirm anti-affinity rules prevent co-location.

### Step 2: Traffic Surge (Scalability Trigger)
* Launch synthetic traffic ramp via the zero-install runner (uses local `k6` or Docker `grafana/k6:0.54.0`):
  ```bash
  # Fast pre-flight verification
  make load-test LOAD_PROFILE=smoke TARGET_URL=http://<gateway-or-node-ip>

  # Full Black Friday surge (50 -> 500 -> 2,000 RPS)
  make load-test LOAD_PROFILE=surge TARGET_URL=http://<gateway-or-node-ip>
  ```
* **Observation:** In `k9s`, observe KEDA / Metrics-Server detecting load and scaling `demo-app-worker` replicas from 2 $\rightarrow$ 25.
* **Metric Check:** P95 latency remains stable under SLA (`p(95)<500ms`, `http_req_failed<0.1%`).

### Step 3: Failure Injection (High Availability Drill)
Run the automated chaos drill runner (validates PDB headroom, injects active fault mid-load, checks self-healing, and enforces `0%` failed / `100%` HTTP 2xx):
```bash
# Automated multi-target chaos drill (kind | local-kvm | aws | gcp)
./workloads/chaos-drills/run-drill.sh --target kind --profile smoke
make demo

# Automated control plane quorum & VIP failover drill (Local KVM)
make chaos-cp
```
Manual target equivalents (if presenting live in split panes):
* **On Local KVM:** `virsh destroy <target-worker-vm>`
* **On AWS (EKS Spot):** `aws ec2 terminate-instances --instance-ids <target-instance-id>`
* **On GCP (GKE Spot):** `gcloud compute instances delete <target-vm> --zone=<zone> --quiet`
* **Observation:** The target pod/node terminates gracefully (`demo-app-api` drains `SIGTERM` for `1.0s`). Surviving replicas absorb traffic via `kube-proxy` / Gateway API while replacements schedule automatically.
* **Result Verification:** `run-drill.sh` exits `0` with `0.00%` failed requests (`0` 5xx) and `100.00%` HTTP 2xx (`200`/`202`).

### Step 4: Automated Teardown & Cost Guardrail Verification
Immediately after completing a cloud demonstration or recording session, tear down ephemeral cloud infrastructure and verify zero orphaned resources remain:

1. **Delete any active Crossplane Claims first** (if external cloud resources were provisioned via Crossplane, per [ADR-0009](../adr/0009-crossplane-control-plane-boundary-with-opentofu.md)):
   ```bash
   kubectl delete -f crossplane/examples/platform-namespace-claim.yaml --ignore-not-found
   ```
2. **Destroy the ephemeral cloud cluster:**
   ```bash
   # AWS EKS teardown
   make destroy TARGET=aws

   # Or GCP GKE teardown
   make destroy TARGET=gcp
   ```
3. **Verify zero orphaned cloud resources and inspect budget status:**
   ```bash
   make guardrail-check
   make budget
   ```
4. **Restore Local KVM nodes (if running on `local-kvm`):**
   ```bash
   make chaos-restore
   ```

---

## 3. Media Capture & Post-Processing

### Automated Evidence Bundle (`make capture-evidence`):
To regenerate the committed M6.4 evidence bundle (`docs/evidence/k6-chaos-summary.json`, `docs/evidence/enterprise-ha-overview-dashboard.json`, and `docs/evidence/chaos-drill-demo.svg`):
```bash
# Default kind smoke capture (exports M4.4 Grafana ConfigMap JSON)
make capture-evidence TARGET=kind LOAD_PROFILE=smoke

# Optional: export directly from a live Grafana endpoint
./workloads/chaos-drills/capture-demo-evidence.sh \
  --target local-kvm \
  --profile surge \
  --grafana-url http://127.0.0.1:3000 \
  --output-dir docs/evidence
```

### Recording Interactive Terminal Video with `ffmpeg`:
To capture high-resolution MP4/GIFs of the terminal demonstration:
```bash
# Record X11 terminal screen region to MP4
ffmpeg -f x11grab -video_size 1280x720 -i :0.0+100,100 -codec:v libx264 -preset ultrafast recordings/ha-drill.mp4

# Convert MP4 to web-optimized GIF
ffmpeg -i recordings/ha-drill.mp4 -vf "fps=15,scale=960:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse" recordings/ha-drill.gif
```

### Staging Captured Media:
Move all raw screenshots and exported GIFs into the central staging directory:
```bash
cp recordings/*.gif ~/Projects/lab-docs/content-staging/
```
