"""Regression checks for fixes prompted by Streamlit export."""
import ast, unittest
from pathlib import Path
import pandas as pd
APP=Path(__file__).resolve().parents[1]/"App.py"; SRC=APP.read_text(encoding="utf-8")
class RegressionFixTests(unittest.TestCase):
 def test_salt_base_stoich_initialized(self): self.assertIn("stoich = 1.0  # Salt-to-base conversion",SRC)
 def test_molybdenum_premix_direct_assay(self): self.assertIn("Direct elemental assay",SRC); self.assertIn("no molecular-weight conversion applied",SRC)
 def test_both_molybdenum_basis_explained(self): self.assertIn("Pure sodium molybdate salts remain separately selectable",SRC)
 def test_manganese_hydrate_preference(self):
  d=pd.read_csv(APP.parent/"data/mw_reference.csv"); p=dict(zip(d.Material_Name,d.Preferred_Form)); self.assertEqual(p["Manganese Sulphate Monohydrate"],"YES"); self.assertNotEqual(p["Manganese Sulphate Heptahydrate"],"YES")
 def test_selenite_not_selenate_preferred(self):
  d=pd.read_csv(APP.parent/"data/mw_reference.csv"); p=dict(zip(d.Material_Name,d.Preferred_Form)); self.assertEqual(p["Sodium Selenite Anhydrous"],"YES"); self.assertNotEqual(p["Sodium Selenate Decahydrate"],"YES")
 def test_python_syntax(self): ast.parse(SRC)
if __name__=="__main__": unittest.main()
