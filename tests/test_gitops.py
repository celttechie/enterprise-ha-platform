#!/usr/bin/env python3
"""Unit tests for Argo CD ApplicationSet, Kustomize overlays, and ESO manifests."""

import json
import os
import subprocess
import unittest
import yaml

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ARGOCD_DIR = os.path.join(REPO_ROOT, "argocd")


def load_yaml(rel_path):
    """Load a YAML file relative to argocd/."""
    full_path = os.path.join(ARGOCD_DIR, rel_path)
    with open(full_path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


class TestGitOpsManifests(unittest.TestCase):
    """Validate Argo CD AppProject, ApplicationSet, Overlays, and ESO resources."""

    def setUp(self):
        self.project = load_yaml("projects/platform-project.yaml")
        self.appset = load_yaml("applicationsets/platform-multi-cluster.yaml")
        self.ext_secret = load_yaml("external-secrets/external-secret-demo-app.yaml")
        self.stores = {
            doc["metadata"]["name"]: doc
            for doc in (
                load_yaml("external-secrets/cluster-secret-store-aws.yaml"),
                load_yaml("external-secrets/cluster-secret-store-vault.yaml"),
                load_yaml("external-secrets/cluster-secret-store-fake.yaml"),
            )
        }

    def test_appproject_and_applicationset_structure(self):
        self.assertEqual(self.project["apiVersion"], "argoproj.io/v1alpha1")
        self.assertEqual(self.project["kind"], "AppProject")
        self.assertEqual(self.appset["apiVersion"], "argoproj.io/v1alpha1")
        self.assertEqual(self.appset["kind"], "ApplicationSet")
        self.assertEqual(
            self.appset["spec"]["template"]["spec"]["project"],
            self.project["metadata"]["name"],
        )
        sync_auto = self.appset["spec"]["template"]["spec"]["syncPolicy"]["automated"]
        self.assertTrue(sync_auto["prune"])
        self.assertTrue(sync_auto["selfHeal"])

    def test_applicationset_covers_all_three_targets(self):
        elements = self.appset["spec"]["generators"][0]["list"]["elements"]
        envs = {el["env"]: el for el in elements}
        self.assertEqual(set(envs.keys()), {"local-kvm", "aws", "gcp"})

        for env, el in envs.items():
            self.assertIn(el["secretStore"], self.stores)
            values = load_yaml(f"overlays/{env}/values.yaml")
            self.assertEqual(values["environment"], env)
            self.assertEqual(values["secretStoreRef"]["name"], el["secretStore"])
            self.assertEqual(values["storageClass"], el["storageClass"])
            self.assertEqual(values["ingressClass"], el["ingressClass"])

    def test_eso_external_secret_matches_fake_provider(self):
        self.assertEqual(self.ext_secret["apiVersion"], "external-secrets.io/v1beta1")
        self.assertEqual(self.ext_secret["kind"], "ExternalSecret")
        fake_store = self.stores["platform-fake-store"]
        fake_data = {
            entry["key"]: json.loads(entry["value"])
            for entry in fake_store["spec"]["provider"]["fake"]["data"]
        }
        for item in self.ext_secret["spec"]["data"]:
            key = item["remoteRef"]["key"]
            prop = item["remoteRef"]["property"]
            self.assertIn(key, fake_data)
            self.assertIn(prop, fake_data[key])

    def test_envoy_gateway_applicationset_and_gateway_parity(self):
        eg_appset = load_yaml("applicationsets/platform-envoy-gateway.yaml")
        self.assertEqual(eg_appset["kind"], "ApplicationSet")
        self.assertEqual(
            eg_appset["spec"]["template"]["spec"]["project"],
            self.project["metadata"]["name"],
        )
        envs = {
            el["env"]
            for el in eg_appset["spec"]["generators"][0]["list"]["elements"]
        }
        self.assertEqual(envs, {"local-kvm", "aws"})

        with open(
            os.path.join(REPO_ROOT, "platform/ingress/envoy-gateway/gateway.yaml"),
            "r",
            encoding="utf-8",
        ) as fh:
            envoy_gw = yaml.safe_load(fh)
        with open(
            os.path.join(REPO_ROOT, "platform/ingress/gke-gateway/gateway.yaml"),
            "r",
            encoding="utf-8",
        ) as fh:
            gke_gw = yaml.safe_load(fh)

        self.assertEqual(envoy_gw["metadata"]["name"], gke_gw["metadata"]["name"])
        self.assertEqual(envoy_gw["spec"]["listeners"], gke_gw["spec"]["listeners"])

    def test_autoscaling_applicationsets_and_keda_ha_values(self):
        ms_appset = load_yaml("applicationsets/platform-metrics-server.yaml")
        keda_appset = load_yaml("applicationsets/platform-keda.yaml")
        self.assertEqual(
            {el["env"] for el in ms_appset["spec"]["generators"][0]["list"]["elements"]},
            {"local-kvm", "aws"},
        )
        self.assertEqual(
            {el["env"] for el in keda_appset["spec"]["generators"][0]["list"]["elements"]},
            {"local-kvm", "aws", "gcp"},
        )
        with open(
            os.path.join(REPO_ROOT, "platform/autoscaling/keda/values.yaml"),
            "r",
            encoding="utf-8",
        ) as fh:
            keda_vals = yaml.safe_load(fh)
        self.assertGreaterEqual(keda_vals["operator"]["replicaCount"], 2)
        self.assertGreaterEqual(keda_vals["metricsServer"]["replicaCount"], 2)
        self.assertTrue(keda_vals["prometheus"]["operator"]["enabled"])
        self.assertTrue(keda_vals["prometheus"]["metricServer"]["enabled"])

    def test_cnpg_applicationset_and_ha_cluster_config(self):
        cnpg_appset = load_yaml("applicationsets/platform-cnpg.yaml")
        self.assertEqual(
            {el["env"] for el in cnpg_appset["spec"]["generators"][0]["list"]["elements"]},
            {"local-kvm", "aws", "gcp"},
        )
        with open(
            os.path.join(REPO_ROOT, "platform/storage/cnpg/cluster-ha.yaml"),
            "r",
            encoding="utf-8",
        ) as fh:
            cluster = yaml.safe_load(fh)
        self.assertEqual(cluster["apiVersion"], "postgresql.cnpg.io/v1")
        self.assertEqual(cluster["kind"], "Cluster")
        self.assertGreaterEqual(cluster["spec"]["instances"], 3)
        self.assertEqual(cluster["spec"]["primaryUpdateStrategy"], "unsupervised")
        self.assertTrue(cluster["spec"]["affinity"]["enablePodAntiAffinity"])

    def test_observability_applicationset_and_dashboard_json(self):
        obs_appset = load_yaml("applicationsets/platform-observability.yaml")
        self.assertEqual(
            {el["env"] for el in obs_appset["spec"]["generators"][0]["list"]["elements"]},
            {"local-kvm", "aws", "gcp"},
        )
        with open(
            os.path.join(REPO_ROOT, "platform/observability/kube-prometheus-stack/values.yaml"),
            "r",
            encoding="utf-8",
        ) as fh:
            obs_vals = yaml.safe_load(fh)
        self.assertEqual(
            obs_vals["grafana"]["admin"]["existingSecret"],
            "grafana-admin-credentials",
        )
        self.assertFalse(
            obs_vals["prometheus"]["prometheusSpec"]["serviceMonitorSelectorNilUsesHelmValues"]
        )
        with open(
            os.path.join(
                REPO_ROOT,
                "platform/observability/dashboards/ha-autoscaling-dashboard-cm.yaml",
            ),
            "r",
            encoding="utf-8",
        ) as fh:
            dashboard_cm = yaml.safe_load(fh)
        dashboard = json.loads(dashboard_cm["data"]["enterprise-ha-overview.json"])
        self.assertEqual(dashboard["title"], "Enterprise HA & Autoscaling Overview")
        self.assertEqual(len(dashboard["panels"]), 4)

    def test_demo_app_workload_restricted_security_and_applicationset(self):
        demo_appset = load_yaml("applicationsets/workloads-demo-app.yaml")
        self.assertEqual(
            {el["env"] for el in demo_appset["spec"]["generators"][0]["list"]["elements"]},
            {"local-kvm", "aws", "gcp"},
        )
        for dep_file in ("redis.yaml", "api.yaml", "worker.yaml"):
            with open(
                os.path.join(REPO_ROOT, "workloads/demo-app/manifests", dep_file),
                "r",
                encoding="utf-8",
            ) as fh:
                docs = [d for d in yaml.safe_load_all(fh) if d is not None]
            dep = next(d for d in docs if d["kind"] == "Deployment")
            container = dep["spec"]["template"]["spec"]["containers"][0]
            sc = container["securityContext"]
            self.assertTrue(sc["runAsNonRoot"], f"{dep_file} must set runAsNonRoot=True")
            self.assertTrue(sc["readOnlyRootFilesystem"], f"{dep_file} must set readOnlyRootFilesystem=True")
            self.assertFalse(sc["allowPrivilegeEscalation"], f"{dep_file} must set allowPrivilegeEscalation=False")
            self.assertEqual(sc["capabilities"]["drop"], ["ALL"])

        with open(
            os.path.join(REPO_ROOT, "workloads/demo-app/manifests/httproute.yaml"),
            "r",
            encoding="utf-8",
        ) as fh:
            route = yaml.safe_load(fh)
        self.assertEqual(route["metadata"]["name"], "demo-app-route")
        self.assertEqual(route["spec"]["parentRefs"][0]["name"], "enterprise-ha-gateway")

    def test_demo_app_resilience_pdbs_spread_and_netpol(self):
        with open(
            os.path.join(REPO_ROOT, "workloads/demo-app/manifests/pdb.yaml"),
            "r",
            encoding="utf-8",
        ) as fh:
            pdbs = [d for d in yaml.safe_load_all(fh) if d is not None]
        pdb_names = {p["metadata"]["name"] for p in pdbs}
        self.assertEqual(pdb_names, {"demo-app-api-pdb", "demo-app-worker-pdb"})
        for pdb in pdbs:
            self.assertEqual(pdb["apiVersion"], "policy/v1")
            self.assertGreaterEqual(pdb["spec"]["minAvailable"], 1)

        for dep_file in ("api.yaml", "worker.yaml"):
            with open(
                os.path.join(REPO_ROOT, "workloads/demo-app/manifests", dep_file),
                "r",
                encoding="utf-8",
            ) as fh:
                docs = [d for d in yaml.safe_load_all(fh) if d is not None]
            dep = next(d for d in docs if d["kind"] == "Deployment")
            pod_spec = dep["spec"]["template"]["spec"]
            keys = {c["topologyKey"] for c in pod_spec["topologySpreadConstraints"]}
            self.assertEqual(
                keys, {"topology.kubernetes.io/zone", "kubernetes.io/hostname"}
            )
            self.assertIn("podAntiAffinity", pod_spec["affinity"])

        with open(
            os.path.join(REPO_ROOT, "workloads/demo-app/manifests/networkpolicy.yaml"),
            "r",
            encoding="utf-8",
        ) as fh:
            netpols = [d for d in yaml.safe_load_all(fh) if d is not None]
        np_names = {n["metadata"]["name"] for n in netpols}
        self.assertEqual(
            np_names,
            {
                "demo-app-default-deny-ingress",
                "demo-app-allow-gateway-and-monitoring",
                "demo-app-redis-isolation",
            },
        )

    def test_demo_app_keda_scaledobject_triggers_and_bounds(self):
        with open(
            os.path.join(REPO_ROOT, "workloads/demo-app/manifests/scaledobject.yaml"),
            "r",
            encoding="utf-8",
        ) as fh:
            so = yaml.safe_load(fh)
        self.assertEqual(so["apiVersion"], "keda.sh/v1alpha1")
        self.assertEqual(so["kind"], "ScaledObject")
        self.assertEqual(so["spec"]["scaleTargetRef"]["name"], "demo-app-worker")
        self.assertEqual(so["spec"]["minReplicaCount"], 2)
        self.assertEqual(so["spec"]["maxReplicaCount"], 25)
        trigger_types = {t["type"] for t in so["spec"]["triggers"]}
        self.assertEqual(trigger_types, {"redis", "prometheus"})

        with open(
            os.path.join(REPO_ROOT, "workloads/demo-app/manifests/networkpolicy.yaml"),
            "r",
            encoding="utf-8",
        ) as fh:
            netpols = [d for d in yaml.safe_load_all(fh) if d is not None]
        redis_np = next(
            n for n in netpols if n["metadata"]["name"] == "demo-app-redis-isolation"
        )
        ns_selectors = [
            f["namespaceSelector"]["matchLabels"]["kubernetes.io/metadata.name"]
            for f in redis_np["spec"]["ingress"][0]["from"]
            if "namespaceSelector" in f
        ]
        self.assertIn("keda", ns_selectors)

    def test_validate_script_execution(self):
        script_path = os.path.join(ARGOCD_DIR, "scripts", "validate.sh")
        res = subprocess.run([script_path], capture_output=True, text=True)
        self.assertEqual(
            res.returncode,
            0,
            f"argocd/scripts/validate.sh failed:\n{res.stdout}\n{res.stderr}",
        )
        self.assertIn(
            "Offline Argo CD ApplicationSet, Overlays, and ESO consistency checks passed!",
            res.stdout,
        )


if __name__ == "__main__":
    unittest.main()
