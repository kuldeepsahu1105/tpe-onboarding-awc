from pathlib import Path
import unittest
from unittest.mock import patch

import yaml

from onboarding import marketplace
from web.app import prepare_blueprint, run_blueprint


ROOT = Path(__file__).resolve().parents[1]


class MarketplaceTests(unittest.TestCase):
    def test_import_only_engine_instances_and_reuse(self):
        source = """kind: Blueprint
spec:
  instances:
    - {name: data, engine: data-plugin, minimumVersion: "1.2.0", reuseOnly: false}
    - {name: auth, engine: auth-plugin, minimumVersion: "2.0", reuseOnly: true}
  hardwareTiers: [{name: ignored}]
"""
        choices = marketplace.blueprint_engines(source)
        self.assertEqual(choices, [
            {"instance": "data", "engine": "data-plugin", "minimumVersion": "1.2.0", "reuseOnly": False},
            {"instance": "auth", "engine": "auth-plugin", "minimumVersion": "2.0", "reuseOnly": True},
        ])
        with self.assertRaisesRegex(ValueError, "minimumVersion"):
            marketplace.blueprint_engines("kind: Blueprint\nspec:\n  instances: [{name: x, engine: y}]")

    @patch("onboarding.marketplace._json_request")
    def test_console_endpoints_and_basic_auth_contract(self, request):
        request.return_value = {"data": [], "pagination": {"total": 0}}
        marketplace.list_blueprints("https://awc.example/gateway", "token", 100)
        call = request.call_args.args[0]
        self.assertEqual(call.full_url, "https://awc.example/gateway/api/v1/console/blueprints?limit=100&offset=100")
        self.assertEqual(call.get_header("Authorization"), "Bearer token")
        request.return_value = {"engines": []}
        marketplace.blueprint_version("https://awc.example", "token", 3, 5)
        self.assertEqual(request.call_args.args[0].full_url, "https://awc.example/api/v1/console/blueprints/3/versions/5")
        request.return_value = {"access_token": "short-lived", "token_type": "Bearer", "expires_in": 60}
        self.assertEqual(marketplace.exchange_access_key("https://auth.example", "id", "secret")["access_token"], "short-lived")
        call = request.call_args.args[0]
        self.assertEqual(call.full_url, "https://auth.example/api/v1/auth/access-keys/token")
        self.assertEqual(call.get_header("Authorization"), "Basic aWQ6c2VjcmV0")
        self.assertEqual(call.data, b"grant_type=client_credentials")
        with self.assertRaises(ValueError):
            marketplace.list_blueprints("http://awc.example", "token")

    def test_creator_preserves_reuse_and_explicit_hardware(self):
        source = yaml.safe_load((ROOT / "examples/polaris-udf.blueprint.input.yaml").read_text())
        tiers = [{"name": "default", "cluster": {"nodeGroups": source["blueprint"]["nodeGroups"]}}]
        data = {
            "blueprint": {"name": "creator", "owner": "Example", "displayName": "Creator",
                          "description": "Example", "outcome": "Example", "version": "1.0.0"},
            "choices": [
                {"instance": "udf", "engine": "udf-plugin", "minimumVersion": "1.6.0", "reuseOnly": True},
                {"instance": "polaris", "engine": "polaris-plugin", "minimumVersion": "2.0.0", "reuseOnly": False},
            ],
            "hardwareTiers": yaml.safe_dump(tiers), "engines": {},
        }
        prepared = prepare_blueprint(data)
        result = run_blueprint(prepared["blueprint"], {})
        self.assertTrue(result["ok"], result)
        bp = yaml.safe_load(result["files"]["blueprint.yaml"])
        self.assertEqual([x["reuseOnly"] for x in bp["spec"]["instances"]], [True, False])
        self.assertEqual(bp["spec"]["hardwareTiers"], tiers)
        data["choices"][0]["engine"] = 'bad"; command'
        with self.assertRaises(ValueError):
            prepare_blueprint(data)


if __name__ == "__main__":
    unittest.main()
