import copy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

from onboarding.generator import render_bundle
from onboarding.form_generator import generate
from onboarding.manifest import normalize
from onboarding.questions import fill_defaults
from onboarding.rbac import validate_rbac
from onboarding.validator import validate_bundle


ROOT = Path(__file__).resolve().parents[1]


def role(group, resources, verbs, kind="Role"):
    return yaml.safe_dump({
        "kind": kind, "metadata": {"name": "example"},
        "rules": [{"apiGroups": [group], "resources": resources, "verbs": verbs}],
    })


class RBACValidationTests(unittest.TestCase):
    def test_upstream_gate_cases(self):
        cases = [
            ("", ["secrets"], ["get"], "Role", False, False),
            ("", ["secrets"], ["get"], "ClusterRole", False, True),
            ("", ["secrets"], ["get"], "ClusterRole", True, False),
            ("", ["serviceaccounts/token"], ["create"], "ClusterRole", True, True),
            ("", ["serviceaccounts/token"], ["create"], "Role", False, False),
            ("ecosystem.awc.cloudera.com", ["engineinstances"], ["get"], "Role", True, True),
            ("security.awc.cloudera.com", ["authconfigs"], ["create"], "Role", False, False),
            ("security.awc.cloudera.com", ["authconfigs"], ["get"], "ClusterRole", False, True),
            ("authentication.k8s.io", ["tokenreviews"], ["create"], "ClusterRole", False, False),
            ("authentication.k8s.io", ["tokenreviews"], ["get"], "ClusterRole", False, True),
            ("apiextensions.k8s.io", ["customresourcedefinitions"], ["patch"], "ClusterRole", False, False),
            ("apiextensions.k8s.io", ["customresourcedefinitions/status"], ["patch"], "ClusterRole", False, True),
            ("gateway.networking.k8s.io", ["gatewayclasses"], ["delete"], "ClusterRole", False, True),
            ("rbac.authorization.k8s.io", ["clusterroles"], ["*"], "ClusterRole", False, True),
            ("", ["configmaps"], ["*"], "Role", False, False),
            ("", ["*"], ["create"], "Role", False, True),
            ("*", ["pods"], ["get"], "Role", False, True),
            ("custom.example.com", ["widgets"], ["impersonate"], "Role", False, True),
            ("apps", ["deployments/status"], ["get"], "ClusterRole", False, True),
        ]
        for group, resources, verbs, kind, privileged, rejected in cases:
            with self.subTest(group=group, resources=resources, verbs=verbs, kind=kind, privileged=privileged):
                findings, _, _ = validate_rbac(role(group, resources, verbs, kind), privileged=privileged)
                self.assertEqual(bool(findings), rejected, findings)

    def test_malformed_and_empty_input_cannot_pass(self):
        for text in ("kind: Role\nrules: wrong", "kind: RoleBinding\n", "[]", "kind: Role\nrules:\n- verbs: create"):
            with self.subTest(text=text), self.assertRaises((ValueError, yaml.YAMLError)):
                validate_rbac(text)

    def test_cli_mixed_files_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "good.yaml"
            bad = Path(tmp) / "bad.yaml"
            good.write_text(role("", ["secrets"], ["get"]))
            bad.write_text(role("", ["secrets"], ["get"], "ClusterRole"))
            command = [sys.executable, "-m", "onboarding.rbac"]
            result = subprocess.run(command + [str(good), str(bad)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("PASS:", result.stdout)
            self.assertIn('ClusterRole "example" rule[0]', result.stderr)
            result = subprocess.run(command + [str(bad), str(Path(tmp) / "missing")], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)

    def test_all_generated_templates_and_direct_resource_coverage(self):
        for name, template in (("neo4j", "helm-simple"), ("starrocks", "helm-multi-role"),
                               ("dataspark", "native-k8s"), ("neo4j", "helm-operator")):
            with self.subTest(template=template), tempfile.TemporaryDirectory() as tmp:
                answers = fill_defaults(yaml.safe_load((ROOT / f"examples/{name}.input.yaml").read_text()))
                answers["engine"]["template"] = template
                if template == "helm-operator":
                    answers["operator"] = {"group": "example.com", "kind": "Widget",
                                           "resource": "widgets", "chartName": "widget-operator",
                                           "chartId": "widget-operator", "chartVersion": "1.0.0",
                                           "chartRepoUrl": "https://charts.example.com",
                                           "namespace": "operators"}
                answers["dependencies"] = {"entries": [{"name": "db", "engine": "postgres-plugin", "type": "auto"}]}
                manifest = normalize(answers)
                output = Path(tmp)
                render_bundle(manifest, output)
                result = validate_bundle(output, manifest)
                self.assertTrue(result.ok, [f.message for f in result.errors])
                engine = yaml.safe_load((output / "engine.yaml").read_text())
                if template == "helm-operator":
                    operator = yaml.safe_load((output / "operator.yaml").read_text())
                    self.assertEqual(engine["spec"]["operator"], operator["metadata"]["name"])
                if template == "native-k8s":
                    self.assertIn("replicas: {{ .Config.replicas }}", engine["spec"]["template"])
                role_path = output / "role.yaml"
                docs = list(yaml.safe_load_all(role_path.read_text()))
                first = next(doc for doc in docs if doc and doc.get("kind") == "Role")
                if template == "native-k8s":
                    core = next(r for r in first["rules"] if r["apiGroups"] == [""])
                    core["resources"].remove("persistentvolumeclaims")
                elif template == "helm-operator":
                    first["rules"] = [r for r in first["rules"] if r["apiGroups"] != ["example.com"]]
                else:
                    first["rules"] = [r for r in first["rules"] if r["apiGroups"] != ["security.awc.cloudera.com"]]
                role_path.write_text(yaml.safe_dump_all(docs, sort_keys=False))
                result = validate_bundle(output, manifest)
                self.assertTrue(any("Missing unrestricted Role permissions" in f.message for f in result.errors))

    def test_generated_rbac_denial_blocks_bundle(self):
        answers = fill_defaults(yaml.safe_load((ROOT / "examples/neo4j.input.yaml").read_text()))
        manifest = normalize(copy.deepcopy(answers))
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            render_bundle(manifest, output)
            with (output / "role.yaml").open("a") as out:
                out.write("\n---\n" + role("", ["secrets"], ["get"], "ClusterRole"))
            self.assertTrue(any("ClusterRole" in f.message for f in validate_bundle(output, manifest).errors))

    def test_form_scaffold_checks_permissions_before_writing(self):
        form = yaml.safe_load((ROOT / "engine-onboarding/examples/neo4j.input_form.yaml").read_text())
        form["rbac"] = {"preset": "helm-basic"}
        form["features"] = {"authConfig": {"enabled": True}}
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "authconfigs"):
                generate(form, Path(tmp), dry_run=False, force=False)
            self.assertEqual(list(Path(tmp).iterdir()), [])
            form["rbac"]["preset"] = "helm-auth"
            generate(form, Path(tmp), dry_run=False, force=False)
            self.assertTrue((Path(tmp) / "role.yaml").exists())


if __name__ == "__main__":
    unittest.main()
