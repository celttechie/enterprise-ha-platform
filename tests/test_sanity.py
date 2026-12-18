#!/usr/bin/env python3
"""Sanity and baseline structure verification tests for enterprise-ha-platform."""

import json
import os
import shutil
import subprocess
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class TestPlatformTemplateSanity(unittest.TestCase):
    """Validate repository layout, core template compliance, and IaC."""

    def test_required_directories_exist(self):
        required_dirs = [
            "infra",
            "infra/modules",
            "infra/modules/kvm-cluster",
            "infra/modules/aws-eks",
            "infra/environments/local-kvm",
            "infra/environments/aws",
            "infra/environments/gcp",
            "platform",
            "platform/cni",
            "platform/cni/cilium",
            "platform/ingress",
            "platform/ingress/envoy-gateway",
            "platform/ingress/gke-gateway",
            "platform/autoscaling",
            "platform/autoscaling/metrics-server",
            "platform/autoscaling/keda",
            "platform/storage",
            "platform/storage/longhorn",
            "platform/storage/gcp-pd-csi",
            "platform/storage/cnpg",
            "platform/observability",
            "platform/observability/kube-prometheus-stack",
            "platform/observability/dashboards",
            "platform/observability/monitors",
            "crossplane",
            "crossplane/apis",
            "crossplane/apis/platform-namespace",
            "crossplane/functions",
            "crossplane/providers",
            "crossplane/examples",
            "crossplane/scripts",
            "argocd",
            "argocd/projects",
            "argocd/applicationsets",
            "argocd/overlays",
            "argocd/overlays/base",
            "argocd/overlays/local-kvm",
            "argocd/overlays/aws",
            "argocd/overlays/gcp",
            "argocd/external-secrets",
            "argocd/scripts",
            "workloads",
            "workloads/demo-app",
            "workloads/demo-app/src",
            "workloads/demo-app/manifests",
            "workloads/load-tests",
            "workloads/chaos-drills",
            "docs",
            "docs/adr",
            "docs/evidence",
            "docs/milestones",
            "docs/security",
            "docs/operations",
            "scripts",
            ".github",
            ".github/workflows",
        ]
        for d in required_dirs:
            full_path = os.path.join(REPO_ROOT, d)
            self.assertTrue(os.path.isdir(full_path), f"Required directory missing: {d}")

    def test_required_core_files_exist(self):
        required_files = [
            "Makefile",
            "README.md",
            "pyproject.toml",
            ".gitignore",
            ".pre-commit-config.yaml",
            ".github/PULL_REQUEST_TEMPLATE.md",
            ".github/workflows/ci.yml",
            "scripts/doctor.py",
            "scripts/render_demo_svg.py",
            "docs/IMPLEMENTATION_PLAN.md",
            "docs/adr/0001-record-architecture-decisions.md",
            "docs/adr/0002-decoupled-monorepo-tiering.md",
            "docs/adr/0003-multi-cloud-abstraction-and-spot-cost-guardrails.md",
            "docs/adr/0004-event-driven-autoscaling-with-keda.md",
            "docs/adr/0005-environment-neutrality-and-variable-driven-infrastructure.md",
            "docs/milestones/milestone-1.1-kvm-cluster-module.md",
            "docs/milestones/milestone-1.2-talos-ha-vip.md",
            "docs/milestones/milestone-1.3-cilium-and-longhorn-storage.md",
            "docs/milestones/milestone-1.4-control-plane-quorum-chaos.md",
            "docs/adr/0006-native-talos-configuration-via-opentofu-provider.md",
            "docs/adr/0007-control-plane-load-balancing-and-fast-vip-failover.md",
            "docs/adr/0008-single-shared-nat-gateway-for-ephemeral-cloud-testbeds.md",
            "docs/adr/0009-crossplane-control-plane-boundary-with-opentofu.md",
            "docs/adr/0010-gitops-applicationset-and-external-secrets-operator.md",
            "crossplane/README.md",
            "crossplane/apis/platform-namespace/definition.yaml",
            "crossplane/apis/platform-namespace/composition.yaml",
            "crossplane/functions/functions.yaml",
            "crossplane/providers/provider-kubernetes.yaml",
            "crossplane/examples/platform-namespace-claim.yaml",
            "crossplane/examples/platform-namespace-xr.yaml",
            "crossplane/scripts/validate.sh",
            "argocd/README.md",
            "argocd/projects/platform-project.yaml",
            "argocd/applicationsets/platform-multi-cluster.yaml",
            "argocd/applicationsets/platform-envoy-gateway.yaml",
            "argocd/applicationsets/platform-metrics-server.yaml",
            "argocd/applicationsets/platform-keda.yaml",
            "argocd/applicationsets/platform-cnpg.yaml",
            "argocd/applicationsets/platform-observability.yaml",
            "argocd/applicationsets/workloads-demo-app.yaml",
            "argocd/overlays/base/kustomization.yaml",
            "argocd/overlays/base/platform-config.yaml",
            "argocd/overlays/local-kvm/kustomization.yaml",
            "argocd/overlays/local-kvm/values.yaml",
            "argocd/overlays/aws/kustomization.yaml",
            "argocd/overlays/aws/values.yaml",
            "argocd/overlays/gcp/kustomization.yaml",
            "argocd/overlays/gcp/values.yaml",
            "argocd/external-secrets/kustomization.yaml",
            "argocd/external-secrets/cluster-secret-store-aws.yaml",
            "argocd/external-secrets/cluster-secret-store-vault.yaml",
            "argocd/external-secrets/cluster-secret-store-fake.yaml",
            "argocd/external-secrets/external-secret-demo-app.yaml",
            "argocd/scripts/validate.sh",
            "docs/milestones/milestone-2.1-aws-eks-module.md",
            "docs/milestones/milestone-2.2-aws-eks-spot-nodegroup.md",
            "docs/milestones/milestone-2.3-aws-lbc-and-ebs-csi.md",
            "docs/milestones/milestone-2.4-cost-guardrails-and-budgets.md",
            "docs/milestones/milestone-3.1-gcp-gke-cluster.md",
            "docs/milestones/milestone-3.2-gcp-gke-spot-nodepool.md",
            "docs/milestones/milestone-3.3-gcp-gateway-and-pd-csi.md",
            "docs/milestones/milestone-4.1-envoy-gateway-api.md",
            "docs/milestones/milestone-4.2-metrics-server-and-keda.md",
            "docs/milestones/milestone-4.3-cloudnative-pg.md",
            "docs/milestones/milestone-4.4-prometheus-and-grafana.md",
            "docs/milestones/milestone-5.1-decoupled-microservice-workload.md",
            "docs/milestones/milestone-5.2-pdb-affinity-and-netpol.md",
            "docs/milestones/milestone-5.3-keda-scaledobject.md",
            "docs/milestones/milestone-6.1-k6-load-test.md",
            "docs/milestones/milestone-6.2-and-6.3-chaos-drill-and-zero-5xx.md",
            "docs/milestones/milestone-6.4-demo-evidence-and-media.md",
            "docs/evidence/k6-chaos-summary.json",
            "docs/evidence/enterprise-ha-overview-dashboard.json",
            "docs/evidence/chaos-drill-demo.svg",
            "docs/security/security-model.md",
            "docs/operations/demonstration-runbook.md",
            "scripts/cloud-guardrails/auto-teardown.sh",
            "infra/modules/kvm-cluster/main.tf",
            "infra/modules/kvm-cluster/variables.tf",
            "infra/modules/kvm-cluster/outputs.tf",
            "infra/modules/aws-eks/variables.tf",
            "infra/modules/aws-eks/vpc.tf",
            "infra/modules/aws-eks/kms.tf",
            "infra/modules/aws-eks/iam.tf",
            "infra/modules/aws-eks/security_groups.tf",
            "infra/modules/aws-eks/eks.tf",
            "infra/modules/aws-eks/nodegroup.tf",
            "infra/modules/aws-eks/addons.tf",
            "infra/modules/aws-eks/ebs_csi.tf",
            "infra/modules/aws-eks/lbc_iam.tf",
            "infra/modules/aws-eks/budget.tf",
            "infra/modules/aws-eks/outputs.tf",
            "infra/modules/gcp-gke/variables.tf",
            "infra/modules/gcp-gke/vpc.tf",
            "infra/modules/gcp-gke/cluster.tf",
            "infra/modules/gcp-gke/iam.tf",
            "infra/modules/gcp-gke/nodepool.tf",
            "infra/modules/gcp-gke/outputs.tf",
            "infra/environments/local-kvm/main.tf",
            "infra/environments/local-kvm/talos.tf",
            "infra/environments/local-kvm/variables.tf",
            "infra/environments/local-kvm/outputs.tf",
            "infra/environments/local-kvm/terraform.tfvars.example",
            "infra/environments/local-kvm/talos/.gitignore",
            "infra/environments/aws/main.tf",
            "infra/environments/aws/variables.tf",
            "infra/environments/aws/outputs.tf",
            "infra/environments/aws/terraform.tfvars.example",
            "infra/environments/gcp/main.tf",
            "infra/environments/gcp/variables.tf",
            "infra/environments/gcp/outputs.tf",
            "infra/environments/gcp/terraform.tfvars.example",
            "platform/cni/cilium/values.yaml",
            "platform/storage/longhorn/namespace.yaml",
            "platform/storage/longhorn/values.yaml",
            "platform/storage/ebs-csi/storageclass.yaml",
            "platform/storage/gcp-pd-csi/storageclass.yaml",
            "platform/storage/cnpg/values.yaml",
            "platform/storage/cnpg/cluster-ha.yaml",
            "platform/ingress/aws-lbc/values.yaml",
            "platform/ingress/envoy-gateway/values.yaml",
            "platform/ingress/envoy-gateway/gatewayclass.yaml",
            "platform/ingress/envoy-gateway/gateway.yaml",
            "platform/ingress/envoy-gateway/kustomization.yaml",
            "platform/ingress/gke-gateway/gateway.yaml",
            "platform/autoscaling/metrics-server/values.yaml",
            "platform/autoscaling/keda/values.yaml",
            "platform/observability/kube-prometheus-stack/values.yaml",
            "platform/observability/dashboards/ha-autoscaling-dashboard-cm.yaml",
            "platform/observability/monitors/keda-servicemonitor.yaml",
            "platform/observability/kustomization.yaml",
            "workloads/demo-app/README.md",
            "workloads/demo-app/Dockerfile",
            "workloads/demo-app/kustomization.yaml",
            "workloads/demo-app/crossplane-namespace-claim.yaml",
            "workloads/demo-app/src/api.py",
            "workloads/demo-app/src/worker.py",
            "workloads/demo-app/manifests/namespace.yaml",
            "workloads/demo-app/manifests/pdb.yaml",
            "workloads/demo-app/manifests/networkpolicy.yaml",
            "workloads/demo-app/manifests/redis.yaml",
            "workloads/demo-app/manifests/api.yaml",
            "workloads/demo-app/manifests/worker.yaml",
            "workloads/demo-app/manifests/httproute.yaml",
            "workloads/demo-app/manifests/servicemonitor.yaml",
            "workloads/demo-app/manifests/scaledobject.yaml",
            "workloads/load-tests/surge.js",
            "workloads/load-tests/run-load-test.sh",
            "workloads/load-tests/README.md",
            "workloads/chaos-drills/validate-cp-quorum-chaos.sh",
            "workloads/chaos-drills/run-drill.sh",
            "workloads/chaos-drills/capture-demo-evidence.sh",
        ]
        for f in required_files:
            full_path = os.path.join(REPO_ROOT, f)
            self.assertTrue(os.path.isfile(full_path), f"Required file missing: {f}")
            self.assertGreater(os.path.getsize(full_path), 0, f"File is empty: {f}")

    def test_doctor_script_execution(self):
        doctor_path = os.path.join(REPO_ROOT, "scripts", "doctor.py")
        res = subprocess.run([doctor_path], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"doctor.py failed with output:\n{res.stdout}\n{res.stderr}")
        self.assertIn("PLATFORM REPOSITORY PRE-FLIGHT AUDITOR", res.stdout)

    def test_auto_teardown_script_execution(self):
        teardown_path = os.path.join(REPO_ROOT, "scripts", "cloud-guardrails", "auto-teardown.sh")
        res = subprocess.run([teardown_path, "--help"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"auto-teardown.sh --help failed:\n{res.stdout}\n{res.stderr}")
        self.assertIn("Usage: auto-teardown.sh", res.stdout)

    def test_load_test_script_help(self):
        script_path = os.path.join(REPO_ROOT, "workloads", "load-tests", "run-load-test.sh")
        res = subprocess.run([script_path, "--help"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"run-load-test.sh --help failed:\n{res.stdout}\n{res.stderr}")
        self.assertIn("Usage: run-load-test.sh", res.stdout)

    def test_chaos_drill_script_help(self):
        script_path = os.path.join(REPO_ROOT, "workloads", "chaos-drills", "run-drill.sh")
        res = subprocess.run([script_path, "--help"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"run-drill.sh --help failed:\n{res.stdout}\n{res.stderr}")
        self.assertIn("Usage: run-drill.sh", res.stdout)

    def test_capture_evidence_script_help(self):
        script_path = os.path.join(REPO_ROOT, "workloads", "chaos-drills", "capture-demo-evidence.sh")
        res = subprocess.run([script_path, "--help"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"capture-demo-evidence.sh --help failed:\n{res.stdout}\n{res.stderr}")
        self.assertIn("Usage: capture-demo-evidence.sh", res.stdout)

    def test_published_demo_evidence_artifacts(self):
        k6_path = os.path.join(REPO_ROOT, "docs", "evidence", "k6-chaos-summary.json")
        with open(k6_path, "r", encoding="utf-8") as fh:
            k6_data = json.load(fh)
        metrics = k6_data.get("metrics", {})
        self.assertEqual(metrics["http_req_failed"]["passes"], 0)
        self.assertEqual(metrics["ingest_2xx_rate"]["value"], 1)

        dashboard_path = os.path.join(REPO_ROOT, "docs", "evidence", "enterprise-ha-overview-dashboard.json")
        with open(dashboard_path, "r", encoding="utf-8") as fh:
            dashboard = json.load(fh)
        self.assertEqual(dashboard["uid"], "enterprise-ha-overview")
        self.assertEqual(len(dashboard["panels"]), 4)

        svg_path = os.path.join(REPO_ROOT, "docs", "evidence", "chaos-drill-demo.svg")
        with open(svg_path, "r", encoding="utf-8") as fh:
            svg_text = fh.read()
        self.assertTrue(svg_text.startswith("<svg "), "chaos-drill-demo.svg must start with <svg ")
        self.assertIn("</svg>", svg_text)

    def test_local_kvm_opentofu_validation(self):
        if not shutil.which("tofu") and not shutil.which("terraform"):
            self.skipTest("Neither tofu nor terraform is installed")
        cmd = "tofu" if shutil.which("tofu") else "terraform"
        env_dir = os.path.join(REPO_ROOT, "infra", "environments", "local-kvm")
        init_res = subprocess.run([cmd, "init", "-backend=false"], cwd=env_dir, capture_output=True, text=True)
        self.assertEqual(init_res.returncode, 0, f"{cmd} init failed:\n{init_res.stderr}\n{init_res.stdout}")
        val_res = subprocess.run([cmd, "validate"], cwd=env_dir, capture_output=True, text=True)
        self.assertEqual(val_res.returncode, 0, f"{cmd} validate failed:\n{val_res.stderr}\n{val_res.stdout}")

    def test_aws_eks_opentofu_validation(self):
        if not shutil.which("tofu") and not shutil.which("terraform"):
            self.skipTest("Neither tofu nor terraform is installed")
        cmd = "tofu" if shutil.which("tofu") else "terraform"
        env_dir = os.path.join(REPO_ROOT, "infra", "environments", "aws")
        init_res = subprocess.run([cmd, "init", "-backend=false"], cwd=env_dir, capture_output=True, text=True)
        self.assertEqual(init_res.returncode, 0, f"{cmd} init failed:\n{init_res.stderr}\n{init_res.stdout}")
        val_res = subprocess.run([cmd, "validate"], cwd=env_dir, capture_output=True, text=True)
        self.assertEqual(val_res.returncode, 0, f"{cmd} validate failed:\n{val_res.stderr}\n{val_res.stdout}")

    def test_gcp_gke_opentofu_validation(self):
        if not shutil.which("tofu") and not shutil.which("terraform"):
            self.skipTest("Neither tofu nor terraform is installed")
        cmd = "tofu" if shutil.which("tofu") else "terraform"
        env_dir = os.path.join(REPO_ROOT, "infra", "environments", "gcp")
        init_res = subprocess.run([cmd, "init", "-backend=false"], cwd=env_dir, capture_output=True, text=True)
        self.assertEqual(init_res.returncode, 0, f"{cmd} init failed:\n{init_res.stderr}\n{init_res.stdout}")
        val_res = subprocess.run([cmd, "validate"], cwd=env_dir, capture_output=True, text=True)
        self.assertEqual(val_res.returncode, 0, f"{cmd} validate failed:\n{val_res.stderr}\n{val_res.stdout}")


if __name__ == "__main__":
    unittest.main()
