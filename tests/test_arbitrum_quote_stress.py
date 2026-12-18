"""Offline tests for Arbitrum ETH to USDC quote analysis."""

import importlib.util
import json
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1] / "skills" / "arbitrum-quote-stress"
SPEC = importlib.util.spec_from_file_location("quote_stress", SKILL / "scripts" / "stress.py")
assert SPEC is not None and SPEC.loader is not None
app = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(app)


class QuoteStressTests(unittest.TestCase):
    """Verify unit conversion, per-route comparisons and rejected inputs."""

    def setUp(self) -> None:
        self.quote = json.loads((SKILL / "assets" / "quote.json").read_text(encoding="utf-8"))

    def test_historical_sample(self) -> None:
        result = app.report(self.quote)
        self.assertIn("0.01 ETH to USDC", result)
        self.assertIn("49 bps", result)
        self.assertEqual(app.stress(14692401, 14618939, 25), (14655669, 36730))
        self.assertEqual(app.stress(14692401, 14618939, 50), (14618938, -1))
        self.assertEqual(app.stress(14692401, 14618939, 75), (14582207, -36732))
        self.assertIn("-0.000001", result)

    def test_separate_minimum_per_route(self) -> None:
        self.quote["routes"].append({"venue": "Second", "quotedOut": "10000", "minimum": "9950"})
        result = app.report(self.quote, [50])
        self.assertIn("below", result)
        self.assertIn("equal", result)
        self.assertIn("50 bps", result)

    def test_no_drop_and_total_loss(self) -> None:
        self.assertEqual(app.stress(1, 1, 0), (1, 0))
        self.assertEqual(app.stress(1, 1, 10000), (0, -1))

    def test_large_amount_stays_exact(self) -> None:
        amount = 10**30 + 1
        self.assertEqual(app.stress(amount, 1, 5000)[0], 5 * 10**29)
        self.assertEqual(app.display(amount), "1000000000000000000000000.000001")

    def test_wrong_chain_or_token(self) -> None:
        for field, value in (("network", "base"), ("inputToken", "WETH"),
                             ("outputToken", "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                app.report({**self.quote, field: value})

    def test_invalid_units(self) -> None:
        for value in ("0", "-1", "1.5", "1e6", str(2**256), 1.0, True, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                app.report({**self.quote, "inputAmount": value})

    def test_bad_routes(self) -> None:
        for routes in ([], None, [None], [{}], [{"venue": "Bad", "quotedOut": "1"}],
                       [{"venue": "Bad", "quotedOut": "1", "minimum": "2"}]):
            with self.subTest(routes=routes), self.assertRaises(ValueError):
                app.report({**self.quote, "routes": routes})

    def test_invalid_shocks(self) -> None:
        for drops in ([], [-1], [10001], [0.5], [True]):
            with self.subTest(drops=drops), self.assertRaises(ValueError):
                app.report(self.quote, drops)


if __name__ == "__main__":
    unittest.main()
