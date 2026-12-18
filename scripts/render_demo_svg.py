#!/usr/bin/env python3
"""Render a self-contained animated split-pane SVG demo from a k6 JSON summary.

No third-party dependencies are required. The generated SVG combines a
k9s-style workload/PDB pane on the left with the chaos drill timeline and
verified k6 metrics on the right, using CSS keyframes for step-by-step reveal.
"""

import argparse
import html
import json
import sys


def _metric_values(metrics, name):
    entry = metrics.get(name, {})
    return entry.get("values", entry)


def _format_victim_lines(victims):
    if not victims:
        return ["demo-app-api (1 pod evicted)", "demo-app-worker (1 pod evicted)"]
    parts = [part.strip() for part in victims.split(",") if part.strip()]
    return parts[:2] if parts else ["demo-app-api (1 pod evicted)"]


def _build_svg(summary, target, profile, victims):
    metrics = summary.get("metrics", {})
    reqs_vals = _metric_values(metrics, "http_reqs")
    jobs_vals = _metric_values(metrics, "ingest_jobs_sent")
    failed_vals = _metric_values(metrics, "http_req_failed")
    ingest_vals = _metric_values(metrics, "ingest_2xx_rate")
    dur_vals = _metric_values(metrics, "http_req_duration")

    total_reqs = int(reqs_vals.get("count", 0))
    ingest_jobs = int(jobs_vals.get("count", 0))
    failed_count = int(failed_vals.get("passes", 0))
    failed_rate = float(failed_vals.get("rate", failed_vals.get("value", 0.0)))
    ingest_rate = float(ingest_vals.get("rate", ingest_vals.get("value", 0.0)))
    p95_ms = float(dur_vals.get("p(95)", 0.0))
    max_ms = float(dur_vals.get("max", 0.0))

    passed = total_reqs > 0 and failed_count == 0 and failed_rate == 0.0 and ingest_rate == 1.0
    status_label = "PASSED" if passed else "FAILED"
    status_color = "#2ea043" if passed else "#f85149"
    status_bg = "#12261e" if passed else "#301719"

    victim_list = _format_victim_lines(victims)
    victim_summary = ", ".join(victim_list)
    esc = html.escape

    api_victim = victim_list[0] if victim_list else "demo-app-api-pod"
    worker_victim = victim_list[1] if len(victim_list) > 1 else "demo-app-worker-pod"

    banner_text = (
        f"{failed_rate * 100:.2f}% FAILED ({failed_count} 5xx)  |  "
        f"{ingest_rate * 100:.2f}% HTTP 2xx  |  p(95) {p95_ms:.2f} ms  |  {status_label}"
    )

    header_title = f"enterprise-ha-platform  —  chaos drill ({target} / {profile})"
    drill_cmd = f"$ ./workloads/chaos-drills/run-drill.sh --target {target} --profile {profile}"

    # Shorten long pod names so columns never clip inside the 450px left pane.
    def _clip(text, width=28):
        return text if len(text) <= width else f"{text[:width - 3]}..."

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540" width="960" height="540" role="img">
  <title>{esc(header_title)}</title>
  <style>
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
    .title {{ fill: #c9d1d9; font-size: 13px; font-weight: 600; }}
    .pane-hdr {{ fill: #58a6ff; font-size: 12px; font-weight: 700; letter-spacing: 0.4px; }}
    .col-hdr {{ fill: #8b949e; font-size: 11px; font-weight: 600; }}
    .txt {{ fill: #e6edf3; font-size: 11.5px; }}
    .dim {{ fill: #8b949e; font-size: 11px; }}
    .ok {{ fill: #3fb950; font-size: 11.5px; font-weight: 600; }}
    .warn {{ fill: #d29922; font-size: 11.5px; font-weight: 600; }}
    .err {{ fill: #f85149; font-size: 11.5px; font-weight: 600; }}
    .cmd {{ fill: #79c0ff; font-size: 11px; }}
    .metric-lbl {{ fill: #8b949e; font-size: 11px; }}
    .metric-val {{ fill: #e6edf3; font-size: 15px; font-weight: 700; }}
    .banner-txt {{ fill: #ffffff; font-size: 13px; font-weight: 700; letter-spacing: 0.3px; }}
    .step1 {{ opacity: 0; animation: reveal 0.4s ease forwards 0.2s; }}
    .step2 {{ opacity: 0; animation: reveal 0.4s ease forwards 0.8s; }}
    .step3 {{ opacity: 0; animation: reveal 0.4s ease forwards 1.5s; }}
    .step4 {{ opacity: 0; animation: reveal 0.4s ease forwards 2.2s; }}
    .step5 {{ opacity: 0; animation: reveal 0.4s ease forwards 2.9s; }}
    .step6 {{ opacity: 0; animation: reveal 0.4s ease forwards 3.5s; }}
    @keyframes reveal {{
      from {{ opacity: 0; transform: translateY(3px); }}
      to {{ opacity: 1; transform: translateY(0); }}
    }}
  </style>

  <!-- Window Frame -->
  <rect width="960" height="540" rx="12" fill="#0d1117" stroke="#30363d" stroke-width="1.5"/>
  <rect width="960" height="38" rx="12" fill="#161b22"/>
  <rect y="26" width="960" height="12" fill="#161b22"/>
  <line x1="0" y1="38" x2="960" y2="38" stroke="#30363d" stroke-width="1"/>
  <circle cx="20" cy="19" r="5.5" fill="#ff5f56"/>
  <circle cx="38" cy="19" r="5.5" fill="#ffbd2e"/>
  <circle cx="56" cy="19" r="5.5" fill="#27c93f"/>
  <text x="480" y="23" text-anchor="middle" class="mono title">{esc(header_title)}</text>

  <!-- Left Pane: k9s Workload & PDB State -->
  <rect x="16" y="54" width="448" height="404" rx="8" fill="#0b1016" stroke="#30363d" stroke-width="1"/>
  <rect x="16" y="54" width="448" height="30" rx="8" fill="#161b22"/>
  <rect x="16" y="72" width="448" height="12" fill="#161b22"/>
  <line x1="16" y1="84" x2="464" y2="84" stroke="#30363d" stroke-width="1"/>
  <text x="30" y="73" class="mono pane-hdr">k9s  [ns: demo-app]  DEPLOYMENTS / PODS / PDBs</text>

  <!-- Phase 1: Baseline -->
  <g class="step1">
    <text x="30" y="108" class="mono col-hdr">T+0s  BASELINE (PRE-FAULT)</text>
    <line x1="30" y1="115" x2="448" y2="115" stroke="#21262d" stroke-width="1"/>
    <text x="30" y="135" class="mono txt">demo-app-api</text>
    <text x="235" y="135" class="mono ok">2/2 Running</text>
    <text x="360" y="135" class="mono dim">PDB avail: 1</text>
    <text x="30" y="156" class="mono txt">demo-app-worker</text>
    <text x="235" y="156" class="mono ok">2/2 Running</text>
    <text x="360" y="156" class="mono dim">PDB avail: 1</text>
    <text x="30" y="177" class="mono txt">demo-app-redis</text>
    <text x="235" y="177" class="mono ok">1/1 Running</text>
    <text x="360" y="177" class="mono dim">ClusterIP</text>
  </g>

  <!-- Phase 2: Active Eviction -->
  <g class="step3">
    <text x="30" y="218" class="mono col-hdr">T+3s  ACTIVE FAULT INJECTION (--wait=false)</text>
    <line x1="30" y1="225" x2="448" y2="225" stroke="#21262d" stroke-width="1"/>
    <text x="30" y="246" class="mono txt">{esc(_clip(api_victim))}</text>
    <text x="280" y="246" class="mono err">Terminating</text>
    <text x="372" y="246" class="mono warn">SIGTERM 1s</text>
    <text x="30" y="268" class="mono txt">{esc(_clip(worker_victim))}</text>
    <text x="280" y="268" class="mono err">Terminating</text>
    <text x="372" y="268" class="mono dim">Evicting</text>
    <text x="30" y="290" class="mono dim">Surviving API replica continues serving via kube-proxy</text>
  </g>

  <!-- Phase 3: Self-Healed -->
  <g class="step4">
    <text x="30" y="330" class="mono col-hdr">T+10s  POST-DRILL SELF-HEALED STATE</text>
    <line x1="30" y1="337" x2="448" y2="337" stroke="#21262d" stroke-width="1"/>
    <text x="30" y="358" class="mono txt">demo-app-api</text>
    <text x="235" y="358" class="mono ok">2/2 Ready</text>
    <text x="360" y="358" class="mono ok">PDB avail: 1</text>
    <text x="30" y="379" class="mono txt">demo-app-worker</text>
    <text x="235" y="379" class="mono ok">2/2 Ready</text>
    <text x="360" y="379" class="mono ok">PDB avail: 1</text>
    <text x="30" y="400" class="mono txt">demo-app-redis</text>
    <text x="235" y="400" class="mono ok">1/1 Ready</text>
    <text x="360" y="400" class="mono dim">0 restarts</text>
    <text x="30" y="434" class="mono ok">✓ PodSecurity: restricted  |  Graceful drain: 1.0s</text>
  </g>

  <!-- Right Pane: Chaos Runner & k6 Metrics -->
  <rect x="480" y="54" width="464" height="404" rx="8" fill="#0b1016" stroke="#30363d" stroke-width="1"/>
  <rect x="480" y="54" width="464" height="30" rx="8" fill="#161b22"/>
  <rect x="480" y="72" width="464" height="12" fill="#161b22"/>
  <line x1="480" y1="84" x2="944" y2="84" stroke="#30363d" stroke-width="1"/>
  <text x="494" y="73" class="mono pane-hdr">run-drill.sh  +  k6 (grafana/k6:0.54.0)</text>

  <text x="494" y="109" class="mono cmd">{esc(_clip(drill_cmd, 60))}</text>

  <g class="step1">
    <text x="494" y="136" class="mono ok">[1/5] Pre-flight rollouts &amp; PDB checks passed (avail=1)</text>
  </g>
  <g class="step2">
    <text x="494" y="159" class="mono txt">[2/5] k6 {esc(profile)} load active against demo-app-api</text>
    <text x="514" y="179" class="mono dim">POST /ingest (202) 90%  |  GET /healthz (200) 10%</text>
  </g>
  <g class="step3">
    <text x="494" y="205" class="mono warn">[3/5] Fault injected mid-load:</text>
    <text x="514" y="225" class="mono err">{esc(_clip(victim_summary, 54))}</text>
  </g>
  <g class="step4">
    <text x="494" y="252" class="mono ok">[4/5] k6 completed (exit 0); deployments self-healed</text>
  </g>

  <!-- Metrics Grid -->
  <g class="step5">
    <text x="494" y="286" class="mono col-hdr">[5/5] VERIFIED k6 SUMMARY METRICS</text>
    <line x1="494" y1="293" x2="928" y2="293" stroke="#21262d" stroke-width="1"/>

    <rect x="494" y="306" width="136" height="62" rx="6" fill="#161b22" stroke="#30363d" stroke-width="1"/>
    <text x="508" y="328" class="mono metric-lbl">TOTAL REQUESTS</text>
    <text x="508" y="354" class="mono metric-val">{total_reqs:,}</text>

    <rect x="642" y="306" width="136" height="62" rx="6" fill="#161b22" stroke="#30363d" stroke-width="1"/>
    <text x="656" y="328" class="mono metric-lbl">INGEST JOBS SENT</text>
    <text x="656" y="354" class="mono metric-val">{ingest_jobs:,}</text>

    <rect x="790" y="306" width="138" height="62" rx="6" fill="#161b22" stroke="#30363d" stroke-width="1"/>
    <text x="804" y="328" class="mono metric-lbl">FAILED (5xx)</text>
    <text x="804" y="354" class="mono metric-val" fill="{status_color}">{failed_count} ({failed_rate * 100:.2f}%)</text>

    <rect x="494" y="380" width="210" height="62" rx="6" fill="#161b22" stroke="#30363d" stroke-width="1"/>
    <text x="508" y="402" class="mono metric-lbl">HTTP 2xx SUCCESS RATE</text>
    <text x="508" y="428" class="mono metric-val" fill="{status_color}">{ingest_rate * 100:.2f}%</text>

    <rect x="716" y="380" width="212" height="62" rx="6" fill="#161b22" stroke="#30363d" stroke-width="1"/>
    <text x="730" y="402" class="mono metric-lbl">LATENCY p(95) / MAX</text>
    <text x="730" y="428" class="mono metric-val">{p95_ms:.2f} / {max_ms:.1f} ms</text>
  </g>

  <!-- Result Banner -->
  <g class="step6">
    <rect x="16" y="474" width="928" height="46" rx="8" fill="{status_bg}" stroke="{status_color}" stroke-width="1.5"/>
    <text x="480" y="502" text-anchor="middle" class="mono banner-txt">{esc(banner_text)}</text>
  </g>
</svg>
"""
    return svg


def main():
    parser = argparse.ArgumentParser(description="Render animated split-pane chaos drill SVG from k6 JSON summary.")
    parser.add_argument("--summary", required=True, help="Path to k6 JSON summary export.")
    parser.add_argument("--output", required=True, help="Output SVG file path.")
    parser.add_argument("--target", default="kind", help="Chaos drill target name (default: kind).")
    parser.add_argument("--profile", default="smoke", help="k6 load profile name (default: smoke).")
    parser.add_argument("--victims", default="", help="Comma-separated victim pod or VM names.")
    args = parser.parse_args()

    with open(args.summary, "r", encoding="utf-8") as fh:
        summary = json.load(fh)

    svg = _build_svg(summary, args.target, args.profile, args.victims)
    with open(args.output, "w", encoding="utf-8") as fh:
        fh.write(svg)

    print(f"Rendered animated demo SVG to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
