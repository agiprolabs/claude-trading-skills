import importlib.util
import io
import json
import unittest
import urllib.error
from pathlib import Path
from unittest import mock


SCRIPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "nullclear-presign-guard"
    / "scripts"
    / "nullclear_guard.py"
)


def load_module():
    spec = importlib.util.spec_from_file_location("nullclear_guard", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class _FakeResponse:
    def __init__(self, payload: dict):
        self._bytes = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._bytes

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class NullClearGuardTests(unittest.TestCase):
    def test_exit_codes_match_recommended_actions(self):
        mod = load_module()
        self.assertEqual(mod.action_exit_code({"recommendedAgentAction": "EXECUTE_SAFE"}), 0)
        self.assertEqual(mod.action_exit_code({"recommendedAgentAction": "CAUTION_HIGH_RISK"}), 1)
        self.assertEqual(mod.action_exit_code({"recommendedAgentAction": "ABORT_DRAINER_APPROVAL"}), 2)
        self.assertEqual(mod.action_exit_code({"recommendedAgentAction": "ABORT_CRITICAL_TRAP"}), 2)
        self.assertEqual(mod.action_exit_code({"recommendedAgentAction": "ABORT_WILL_REVERT"}), 2)
        self.assertEqual(
            mod.action_exit_code({"sample_preview": True, "sample": {"recommendedAgentAction": "ABORT_DRAINER_APPROVAL"}}),
            0,
        )

    def test_guard_returns_exit_2_on_drainer_and_sends_body(self):
        mod = load_module()
        captured = {}

        def fake_urlopen(req, timeout):
            captured["url"] = req.full_url
            captured["method"] = req.get_method()
            captured["body"] = json.loads(req.data.decode("utf-8"))
            captured["auth"] = req.get_header("Authorization")
            return _FakeResponse(
                {
                    "recommendedAgentAction": "ABORT_DRAINER_APPROVAL",
                    "warnings": ["UNLIMITED_APPROVAL_DETECTED"],
                }
            )

        with mock.patch.object(mod.urllib.request, "urlopen", side_effect=fake_urlopen):
            stdout = io.StringIO()
            with mock.patch("sys.stdout", stdout):
                code = mod.run_cli(
                    [
                        "--base-url",
                        "https://api.nullclear.dev/",
                        "guard",
                        "--chain",
                        "base",
                        "--to",
                        "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
                        "--data",
                        "0x095ea7b3",
                        "--value",
                        "0x0",
                    ]
                )

        self.assertEqual(code, 2)
        self.assertEqual(captured["url"], "https://api.nullclear.dev/v1/guard")
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(captured["body"]["chain"], "base")
        self.assertIsNone(captured["auth"])
        self.assertEqual(json.loads(stdout.getvalue())["recommendedAgentAction"], "ABORT_DRAINER_APPROVAL")

    def test_scan_forwards_api_key_and_handles_402(self):
        mod = load_module()
        captured = {}

        def fake_urlopen(req, timeout):
            captured["auth"] = req.get_header("Authorization")
            raise urllib.error.HTTPError(
                req.full_url,
                402,
                "Payment Required",
                hdrs=None,
                fp=io.BytesIO(json.dumps({"error": "limit reached"}).encode("utf-8")),
            )

        with mock.patch.object(mod.urllib.request, "urlopen", side_effect=fake_urlopen):
            stderr = io.StringIO()
            with mock.patch("sys.stderr", stderr):
                code = mod.run_cli(
                    [
                        "--api-key",
                        "nc_live_example",
                        "scan",
                        "--chain",
                        "base",
                        "--address",
                        "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
                    ]
                )

        self.assertEqual(code, 3)
        self.assertEqual(captured["auth"], "Bearer nc_live_example")
        self.assertIn("HTTP 402", stderr.getvalue())
        self.assertIn("NULLCLEAR_API_KEY", stderr.getvalue())

    def test_guard_rejects_missing_target_payload(self):
        mod = load_module()
        stderr = io.StringIO()
        with mock.patch("sys.stderr", stderr):
            code = mod.run_cli(["guard", "--chain", "base"])

        self.assertEqual(code, 3)
        self.assertIn("--to", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
