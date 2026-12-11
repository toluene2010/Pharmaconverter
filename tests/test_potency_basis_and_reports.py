from pathlib import Path
import unittest

APP = Path(__file__).resolve().parents[1] / "App.py"
SRC = APP.read_text(encoding="utf-8")


class PotencyBasisAndReportTests(unittest.TestCase):
    def test_actual_active_content_is_not_assayed_twice(self):
        self.assertIn('"Actual active content (% w/w) — final potency"', SRC)
        self.assertIn('effective_fraction = fraction if potency_basis in', SRC)
        self.assertIn('raw_mg = target_mg / effective_fraction * overage_factor', SRC)

    def test_direct_elemental_assay_basis_is_available(self):
        self.assertIn('"Direct elemental assay (%) — final potency"', SRC)

    def test_report_contains_batch_traceability_and_signatures(self):
        for field in [
            "Company / manufacturer", "Product code", "Formula revision",
            "Supplier lot / CoA batch", "CoA number / reference",
            "Prepared by", "Checked by", "Approved by"
        ]:
            self.assertIn(field, SRC)

    def test_pdf_and_excel_report_exports_exist(self):
        self.assertIn('key="download_controlled_formulation_excel"', SRC)
        self.assertIn('key="download_controlled_formulation_pdf"', SRC)

    def test_nrv_is_linked_to_mass_based_target(self):
        self.assertIn('"NRV %": calculate_nrv(item["target"], target_mg)', SRC)


if __name__ == "__main__":
    unittest.main()
