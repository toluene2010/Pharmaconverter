from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class GoogleSheetsStorageSetupTests(unittest.TestCase):
    def test_streamlit_app_has_google_sheets_bridge(self):
        app = (ROOT / 'App.py').read_text(encoding='utf-8')
        self.assertIn('PHARMANUTRI_SHEETS_WEBAPP_URL', app)
        self.assertIn('PHARMANUTRI_SHEETS_TOKEN', app)
        self.assertIn('google_sheets_request("list", sheet=tab)', app)
        self.assertIn('Initialize empty Google Sheets tabs from GitHub templates', app)
        self.assertIn('RawMaterialLibrary', app)
        self.assertIn('google_sheets_request("replace", sheet="NutrientLibrary", records=records)', app)
        self.assertIn('google_sheets_request("merge", sheets=merge_map)', app)
        self.assertIn('PortfolioFormulaSourceLines', app)
        bridge = (ROOT / 'GoogleSheetsBridge.gs').read_text(encoding='utf-8')
        self.assertIn("if (action === 'merge')", bridge)
        self.assertIn('PortfolioProductMaster', bridge)

    def test_apps_script_and_setup_guide_exist(self):
        self.assertTrue((ROOT / 'GoogleSheetsBridge.gs').exists())
        guide = (ROOT / 'GOOGLE_SHEETS_SETUP.md').read_text(encoding='utf-8')
        self.assertIn('Streamlit Community Cloud', guide)
        self.assertIn('Script Properties', guide)

    def test_no_postgres_dependency_required(self):
        req = (ROOT / 'requirements.txt').read_text(encoding='utf-8').lower()
        self.assertNotIn('psycopg', req)

if __name__ == '__main__':
    unittest.main()
