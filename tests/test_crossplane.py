#!/usr/bin/env python3
"""Unit tests for Crossplane XRD, Composition, Function, and Claim manifests."""

import os
import re
import subprocess
import unittest
import yaml

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CROSSPLANE_DIR = os.path.join(REPO_ROOT, "crossplane")


def load_yaml_documents(rel_path):
    """Load all non-empty YAML documents from a path relative to crossplane/."""
    full_path = os.path.join(CROSSPLANE_DIR, rel_path)
    with open(full_path, "r", encoding="utf-8") as fh:
        docs = [doc for doc in yaml.safe_load_all(fh) if doc is not None]
    return docs


class TestCrossplaneManifests(unittest.TestCase):
    """Validate Crossplane XRD schema, Composition patches, and examples."""

    def setUp(self):
        self.xrd = load_yaml_documents("apis/platform-namespace/definition.yaml")[0]
        self.comp = load_yaml_documents("apis/platform-namespace/composition.yaml")[0]
        self.fn = load_yaml_documents("functions/functions.yaml")[0]
        self.claim = load_yaml_documents("examples/platform-namespace-claim.yaml")[0]
        self.xr = load_yaml_documents("examples/platform-namespace-xr.yaml")[0]

    def test_xrd_metadata_and_names(self):
        self.assertEqual(self.xrd["apiVersion"], "apiextensions.crossplane.io/v1")
        self.assertEqual(self.xrd["kind"], "CompositeResourceDefinition")
        group = self.xrd["spec"]["group"]
        plural = self.xrd["spec"]["names"]["plural"]
        self.assertEqual(self.xrd["metadata"]["name"], f"{plural}.{group}")
        self.assertEqual(self.xrd["spec"]["names"]["kind"], "XPlatformNamespace")
        self.assertEqual(self.xrd["spec"]["claimNames"]["kind"], "PlatformNamespace")
        self.assertEqual(
            self.xrd["spec"]["defaultCompositionRef"]["name"],
            self.comp["metadata"]["name"],
        )

    def test_composition_pipeline_and_resources(self):
        self.assertEqual(self.comp["apiVersion"], "apiextensions.crossplane.io/v1")
        self.assertEqual(self.comp["kind"], "Composition")
        self.assertEqual(self.comp["spec"]["mode"], "Pipeline")

        ref = self.comp["spec"]["compositeTypeRef"]
        self.assertEqual(ref["apiVersion"], f"{self.xrd['spec']['group']}/v1alpha1")
        self.assertEqual(ref["kind"], self.xrd["spec"]["names"]["kind"])

        pipeline = self.comp["spec"]["pipeline"]
        self.assertGreaterEqual(len(pipeline), 1)
        step = pipeline[0]
        self.assertEqual(step["functionRef"]["name"], self.fn["metadata"]["name"])

        resources = step["input"]["resources"]
        self.assertEqual(len(resources), 4)
        composed_kinds = {
            r["base"]["spec"]["forProvider"]["manifest"]["kind"] for r in resources
        }
        self.assertEqual(
            composed_kinds,
            {"Namespace", "ResourceQuota", "LimitRange", "NetworkPolicy"},
        )

    def test_composition_patches_match_xrd_schema(self):
        v1alpha1 = next(
            v for v in self.xrd["spec"]["versions"] if v["name"] == "v1alpha1"
        )
        params_schema = (
            v1alpha1["schema"]["openAPIV3Schema"]["properties"]["spec"]["properties"][
                "parameters"
            ]
        )
        allowed_fields = set(params_schema["properties"].keys())

        resources = self.comp["spec"]["pipeline"][0]["input"]["resources"]
        for res in resources:
            for patch in res.get("patches", []):
                from_path = patch["fromFieldPath"]
                self.assertTrue(
                    from_path.startswith("spec.parameters."),
                    f"Unexpected patch source '{from_path}' in '{res['name']}'",
                )
                field_name = from_path.split(".", 2)[2]
                self.assertIn(
                    field_name,
                    allowed_fields,
                    f"Patch field '{field_name}' not defined in XRD schema",
                )

    def test_examples_conform_to_xrd_schema(self):
        v1alpha1 = next(
            v for v in self.xrd["spec"]["versions"] if v["name"] == "v1alpha1"
        )
        params_schema = (
            v1alpha1["schema"]["openAPIV3Schema"]["properties"]["spec"]["properties"][
                "parameters"
            ]
        )
        required = set(params_schema["required"])
        allowed = set(params_schema["properties"].keys())
        ns_pattern = params_schema["properties"]["namespaceName"]["pattern"]

        with open(
            os.path.join(REPO_ROOT, "workloads/demo-app/crossplane-namespace-claim.yaml"),
            "r",
            encoding="utf-8",
        ) as fh:
            demo_claim = yaml.safe_load(fh)

        for example, expected_kind in [
            (self.claim, "PlatformNamespace"),
            (self.xr, "XPlatformNamespace"),
            (demo_claim, "PlatformNamespace"),
        ]:
            self.assertEqual(example["kind"], expected_kind)
            self.assertEqual(
                example["apiVersion"], f"{self.xrd['spec']['group']}/v1alpha1"
            )
            params = example["spec"]["parameters"]
            self.assertTrue(required.issubset(params.keys()))
            self.assertTrue(set(params.keys()).issubset(allowed))
            self.assertIsNotNone(re.match(ns_pattern, params["namespaceName"]))
            for field in ("tier", "environment", "podSecurityStandard", "gatewayAccess"):
                if field in params:
                    self.assertIn(
                        params[field], params_schema["properties"][field]["enum"]
                    )
        self.assertEqual(demo_claim["spec"]["parameters"]["gatewayAccess"], "true")

    def test_validate_script_execution(self):
        script_path = os.path.join(CROSSPLANE_DIR, "scripts", "validate.sh")
        res = subprocess.run([script_path], capture_output=True, text=True)
        self.assertEqual(
            res.returncode,
            0,
            f"validate.sh failed:\n{res.stdout}\n{res.stderr}",
        )
        self.assertIn("Offline Crossplane XRD, Composition, Function, and Example validation passed!", res.stdout)


if __name__ == "__main__":
    unittest.main()
