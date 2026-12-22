import importlib.util
import math
import unittest
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "skills" / "kelly-criterion" / "scripts" / "kelly_calculator.py"


def load_module():
    spec = importlib.util.spec_from_file_location("kelly_calculator", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class KellyDrawdownTests(unittest.TestCase):
    def test_drawdown_grows_with_fraction_and_matches_skill_guidance(self):
        module = load_module()
        full = module.kelly_fraction(0.55, 1.5)
        tenth, quarter, half, whole = (
            module.approx_max_drawdown(0.55, 1.5, full * a) for a in (0.1, 0.25, 0.5, 1.0)
        )

        self.assertLess(tenth, quarter)
        self.assertLess(quarter, half)
        self.assertLess(half, whole)
        # SKILL.md warns that full Kelly draws down 50-80% or more
        self.assertGreater(whole, 0.5)

    def test_single_trade_is_exact(self):
        module = load_module()

        self.assertTrue(math.isclose(module.approx_max_drawdown(0.01, 1.0, 0.2, num_trades=1), 0.2))
        self.assertEqual(module.approx_max_drawdown(0.55, 1.5, 0.0), 0.0)


if __name__ == "__main__":
    unittest.main()
