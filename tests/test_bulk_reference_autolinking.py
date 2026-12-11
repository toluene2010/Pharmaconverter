import pathlib
import unittest

APP = pathlib.Path(__file__).resolve().parents[1] / "App.py"

class BulkReferenceAutolinkingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = APP.read_text(encoding="utf-8")

    def test_uploaded_inventory_to_reference_map_present(self):
        expected = [
            '"Vitamin A Palmitate Powder": ("Vitamin A Palmitate", "IU potency", "Vitamin A")',
            '"Beta-Carotene Powder": ("Beta Carotene", "IU potency", "Beta Carotene")',
            '"Copper Sulfate Pentahydrate (5H2O)": ("Copper Sulphate Pentahydrate", "Elemental mineral", "Copper")',
            '"Manganese Sulfate Monohydtrate": ("Manganese Sulphate Monohydrate", "Elemental mineral", "Manganese")',
            '"Chromium trichloride": ("Chromium Trichloride Anhydrous", "Elemental mineral", "Chromium")',
            '"Sodium Selenite": ("Sodium Selenite Anhydrous", "Elemental mineral", "Selenium")',
        ]
        for item in expected:
            with self.subTest(item=item):
                self.assertIn(item, self.source)

    def test_automatic_match_review_warning_present(self):
        self.assertIn("Automatic database matches", self.source)
        self.assertIn("confirm the supplier COA/specification", self.source)

if __name__ == "__main__":
    unittest.main()
