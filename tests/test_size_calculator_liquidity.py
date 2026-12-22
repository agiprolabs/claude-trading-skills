import importlib.util
import unittest
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "skills" / "position-sizing" / "scripts" / "size_calculator.py"


def load_module():
    spec = importlib.util.spec_from_file_location("size_calculator", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class LiquidityConstraintTests(unittest.TestCase):
    def test_max_trade_hits_the_requested_slippage(self):
        module = load_module()
        pool = 50_000.0
        for slippage in (0.01, 0.02, 0.05):
            trade = module.liquidity_constrained(pool, slippage, 1.5)["max_value"]
            self.assertAlmostEqual(trade / (pool / 2 + trade), slippage)

    def test_invalid_slippage_returns_zero(self):
        module = load_module()
        self.assertEqual(module.liquidity_constrained(50_000.0, 1.0, 1.5)["max_value"], 0.0)


if __name__ == "__main__":
    unittest.main()
