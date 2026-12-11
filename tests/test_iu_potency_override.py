"""Static regression tests for editable IU/g and IU/mg potency inputs."""
import ast
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "App.py"
SRC = APP.read_text(encoding="utf-8")

class IUPotencyOverrideTests(unittest.TestCase):
    def test_app_syntax(self):
        ast.parse(SRC)

    def test_both_potency_units_available(self):
        self.assertIn('["IU/g", "IU/mg"]', SRC)

    def test_user_override_saved_with_requirement(self):
        self.assertIn('"iu_potency": float(iu_potency_input)', SRC)
        self.assertIn('"iu_potency_unit": iu_potency_unit_input', SRC)

    def test_iu_per_g_converted_to_iu_per_mg(self):
        self.assertIn('float(entered_potency) / 1000.0 if entered_unit == "IU/g"', SRC)

    def test_coa_potency_not_assayed_twice(self):
        self.assertIn('raw_mg = (target_amount / iu_per_mg) * overage_factor', SRC)
        self.assertIn('Percentage assay is not applied again', SRC)

if __name__ == "__main__":
    unittest.main()
