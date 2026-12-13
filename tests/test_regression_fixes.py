"""Regression checks for source-driven chemical form and potency controls."""
import ast, unittest
from pathlib import Path
import pandas as pd
APP=Path(__file__).resolve().parents[1]/"App.py"
ROOT=APP.parent
SRC=APP.read_text(encoding="utf-8")
class RegressionFixTests(unittest.TestCase):
 def test_salt_base_stoich_initialized(self): self.assertIn("stoich = 1.0  # Salt-to-base conversion",SRC)
 def test_molybdenum_premix_is_blocked(self):
  self.assertIn("BLOCKED: sodium molybdate form and strength basis are unresolved",SRC)
  self.assertIn("HOLD — calculation blocked pending supplier confirmation",(ROOT/"data/raw_material_library.csv").read_text(encoding="utf-8-sig"))
 def test_pure_sodium_molybdate_salts_are_separate_from_premix(self): self.assertIn("Pure sodium molybdate salts remain separately selectable",SRC)
 def test_manganese_hydrate_preference(self):
  d=pd.read_csv(ROOT/"data/mw_reference.csv"); p=dict(zip(d.Material_Name,d.Preferred_Form)); self.assertEqual(p["Manganese Sulphate Monohydrate"],"YES"); self.assertNotEqual(p["Manganese Sulphate Heptahydrate"],"YES")
 def test_selenite_not_selenate_preferred(self):
  d=pd.read_csv(ROOT/"data/mw_reference.csv"); p=dict(zip(d.Material_Name,d.Preferred_Form)); self.assertEqual(p["Sodium Selenite Anhydrous"],"YES"); self.assertNotEqual(p["Sodium Selenate Decahydrate"],"YES")
 def test_chromium_uses_premix_fraction_not_pure_salt(self):
  d=pd.read_csv(ROOT/"data/raw_material_library.csv"); r=d[d.Material_Name.str.contains("Chromium trichloride",case=False)].iloc[0]
  self.assertIn("1% w/w CrCl3 compound in carrier",r.Declared_Strength_Basis); self.assertIn("0.3284%",r.Theoretical_Active_Fraction)
  self.assertIn('"Chromium trichloride": ("Chromium trichloride 1% premix", "Custom active fraction", "Chromium"',SRC)
 def test_synthetic_vitamin_e_50_percent_carrier_basis(self):
  d=pd.read_csv(ROOT/"data/raw_material_library.csv"); r=d[d.Material_Name.str.contains("Vitamine E Acetate",case=False)].iloc[0]
  self.assertIn("synthetic dl-alpha-tocopheryl acetate",r.Chemical_Form.lower()); self.assertIn("50% w/w",r.Declared_Strength_Basis)
  self.assertIn("0.225 mg α-TE per mg premix",r.Theoretical_Active_Fraction)
  self.assertIn('replace("vitamine e", "vitamin e")',SRC)
 def test_portfolio_tables_present(self):
  p=pd.read_csv(ROOT/"data/portfolio_product_master.csv"); f=pd.read_csv(ROOT/"data/portfolio_formula_source_lines.csv")
  self.assertEqual(len(p),42); self.assertEqual(len(f),1284)
  self.assertTrue(f.Database_Status.eq("Unvalidated source extraction").all())
 def test_python_syntax(self): ast.parse(SRC)
if __name__=="__main__": unittest.main()
