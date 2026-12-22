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


class KellyGrowthFractionTests(unittest.TestCase):
    def growth(self, fraction, win_rate=0.55):
        return load_module().kelly_criterion(
            10_000, win_rate, 1.8, 1.5, 1.3, fraction
        )["expected_growth_fraction"]

    def test_share_of_full_kelly_growth(self):
        self.assertAlmostEqual(self.growth(1.0), 1.0)
        self.assertAlmostEqual(self.growth(0.5), 0.75)
        self.assertAlmostEqual(self.growth(0.25), 0.4375)

    def test_no_edge_has_no_growth(self):
        self.assertEqual(self.growth(0.25, win_rate=0.2), 0.0)


if __name__ == "__main__":
    unittest.main()
