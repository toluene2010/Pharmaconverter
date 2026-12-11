from pathlib import Path
import unittest

APP = Path(__file__).resolve().parents[1] / "App.py"

class SingleProductBatchQuantityTests(unittest.TestCase):
    def test_upload_template_has_no_repeated_number_of_units_column(self):
        source = APP.read_text(encoding="utf-8")
        start = source.index("bulk_template_columns = [")
        end = source.index("bulk_template = pd.DataFrame", start)
        template_columns = source[start:end]
        self.assertNotIn('"Number of Units"', template_columns)

    def test_legacy_repeated_column_is_ignored(self):
        source = APP.read_text(encoding="utf-8")
        self.assertIn('if "Number of Units" in _bulk_df.columns:', source)
        self.assertIn('_bulk_df = _bulk_df.drop(columns=["Number of Units"])', source)

    def test_import_uses_single_product_level_quantity(self):
        source = APP.read_text(encoding="utf-8")
        self.assertIn('"batch_units": float(production_units_input)', source)
        self.assertIn('key="target_calc_batch_units"', source)

if __name__ == "__main__":
    unittest.main()
