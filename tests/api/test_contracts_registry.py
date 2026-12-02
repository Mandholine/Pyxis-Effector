"""Contract registry coverage and consistency tests for src/api/contracts.py and API_CONTRACT_REGISTRY.md."""

import re
import unittest

from api import contracts
from tests.api.test_facade_parity import EXPECTED_78_PUBLIC_METHODS
from tests.helpers import MIGRATION_ROOT, WEB_DIR


_CLIENT_METHOD_DEF_RE = re.compile(
    r"""var\s+(system|config|session|graph|templates|themes|preview|telemetry|docs|assets|diagnostics|shell)\s*=\s*\{(.*?)\};""",
    re.DOTALL,
)
_MEMBER_FN_RE = re.compile(r"""^\s*([a-zA-Z0-9_]+)\s*:\s*function\b""", re.MULTILINE)


class ContractRegistryTests(unittest.TestCase):
    """Verify 100% alignment across PyxisAPI, web/api_client.js, contracts.py, and API_CONTRACT_REGISTRY.md."""

    def test_100_percent_facade_method_coverage(self):
        coverage = contracts.validate_contract_coverage(EXPECTED_78_PUBLIC_METHODS)
        self.assertEqual(
            coverage["missing_facade_methods"],
            [],
            msg=f"Facade methods missing from contracts.py: {coverage['missing_facade_methods']}",
        )

    def test_100_percent_api_client_domain_method_coverage(self):
        api_client_source = (WEB_DIR / "api_client.js").read_text(encoding="utf-8")
        client_methods = []
        for ns_match in _CLIENT_METHOD_DEF_RE.finditer(api_client_source):
            namespace = ns_match.group(1)
            body = ns_match.group(2)
            for fn_match in _MEMBER_FN_RE.finditer(body):
                client_methods.append(f"{namespace}.{fn_match.group(1)}")

        self.assertGreaterEqual(len(client_methods), 60)
        coverage = contracts.validate_contract_coverage(
            EXPECTED_78_PUBLIC_METHODS,
            api_client_methods=client_methods,
        )
        self.assertEqual(
            coverage["missing_api_client_methods"],
            [],
            msg=f"PyxisApiClient methods missing from contracts.py: {coverage['missing_api_client_methods']}",
        )

    def test_transport_policy_and_security_flags(self):
        policy = contracts.TRANSPORT_POLICY
        self.assertEqual(policy.bind_host, "127.0.0.1")
        self.assertEqual(policy.daemon_port, 28723)
        self.assertEqual(policy.auth_header, "X-Pyxis-Client-Auth")
        self.assertTrue(policy.loopback_only)

        for endpoint in contracts.REST_ENDPOINTS:
            self.assertTrue(endpoint.auth_required, f"Endpoint missing auth_required: {endpoint.path}")
            self.assertTrue(endpoint.loopback_only, f"Endpoint missing loopback_only: {endpoint.path}")
            self.assertTrue(endpoint.path.startswith("/api/v1/"), f"Unexpected prefix: {endpoint.path}")

        for daemon_ep in contracts.DAEMON_ENDPOINTS:
            self.assertTrue(daemon_ep.auth_required, f"Daemon route missing auth_required: {daemon_ep.path}")
            self.assertTrue(daemon_ep.loopback_only, f"Daemon route missing loopback_only: {daemon_ep.path}")

        self.assertEqual(len(contracts.PUSH_EVENT_CONTRACTS), 7)
        self.assertGreaterEqual(len(contracts.DIALOG_CONTRACTS), 8)
        self.assertGreaterEqual(len(contracts.DAEMON_ENDPOINTS), 5)

    def test_contract_registry_markdown_documents_every_contract(self):
        registry_text = (MIGRATION_ROOT / "API_CONTRACT_REGISTRY.md").read_text(encoding="utf-8")

        missing_routes = [ep.path for ep in contracts.REST_ENDPOINTS if ep.path not in registry_text]
        self.assertEqual(missing_routes, [], msg=f"REST routes missing from API_CONTRACT_REGISTRY.md: {missing_routes}")

        missing_events = sorted(
            {ev.event_name for ev in contracts.PUSH_EVENT_CONTRACTS if ev.event_name not in registry_text}
        )
        self.assertEqual(missing_events, [], msg=f"Push events missing from API_CONTRACT_REGISTRY.md: {missing_events}")

        missing_daemon = [dep.path for dep in contracts.DAEMON_ENDPOINTS if dep.path not in registry_text]
        self.assertEqual(missing_daemon, [], msg=f"Daemon routes missing from API_CONTRACT_REGISTRY.md: {missing_daemon}")


if __name__ == "__main__":
    unittest.main()
