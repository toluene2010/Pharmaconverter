"""Offline regression tests for PharmaConverter chemical formula parsing."""
import ast
import re
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "App.py"
TREE = ast.parse(APP.read_text(encoding="utf-8"))
FUNCTIONS = {n.name: n for n in TREE.body if isinstance(n, ast.FunctionDef)}
MODULE = ast.Module(body=[FUNCTIONS[n] for n in ("parse_chemical_formula", "_infer_formula_target_count")], type_ignores=[])

class PeriodicTableStub:
    def __getattr__(self, symbol):
        if re.fullmatch(r"[A-Z][a-z]?", symbol):
            return object()
        return None

NS = {"re": re, "periodictable": PeriodicTableStub()}
exec(compile(MODULE, str(APP), "exec"), NS)
parse = NS["parse_chemical_formula"]
infer = NS["_infer_formula_target_count"]

class FormulaParserTests(unittest.TestCase):
    def test_common_and_nested_formulas(self):
        self.assertEqual(parse("Mg(OH)2"), {"Mg": 1, "O": 2, "H": 2})
        self.assertEqual(parse("Al2(SO4)3"), {"Al": 2, "S": 3, "O": 12})
        self.assertEqual(parse("Mg3(PO4)2"), {"Mg": 3, "P": 2, "O": 8})
        self.assertEqual(parse("Cu3(C6H5O7)2"), {"Cu": 3, "C": 12, "H": 10, "O": 14})

    def test_hydrates(self):
        self.assertEqual(parse("CuSO4.5H2O"), {"Cu": 1, "S": 1, "O": 9, "H": 10})
        self.assertEqual(parse("C6H6MgO7·9H2O"), {"C": 6, "H": 24, "Mg": 1, "O": 16})

    def test_target_count(self):
        self.assertEqual(infer("Mg3(PO4)2", "Mg"), 3.0)
        self.assertEqual(infer("Al2(SO4)3", "S"), 3.0)

    def test_invalid_formula_fails_closed(self):
        for formula in ("", "Mg(OH", "Mg..O", "Mg@O"):
            with self.assertRaises(ValueError):
                parse(formula)
        with self.assertRaises(ValueError):
            infer("CaCO3", "Mg")

if __name__ == "__main__":
    unittest.main()
