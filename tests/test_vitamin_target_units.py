import ast
import pathlib
import unittest

APP = pathlib.Path(__file__).resolve().parents[1] / "App.py"
TREE = ast.parse(APP.read_text(encoding="utf-8"))
NODE = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == "_convert_vitamin_mass_target_to_iu")
MODULE = ast.Module(body=[NODE], type_ignores=[])
ns = {}
exec(compile(MODULE, str(APP), "exec"), ns)
convert = ns["_convert_vitamin_mass_target_to_iu"]

class VitaminTargetUnitTests(unittest.TestCase):
    def test_iu_target_unchanged(self):
        self.assertEqual(convert(400, "IU", 40), 400)

    def test_microgram_target_converts_to_iu(self):
        self.assertAlmostEqual(convert(10, "µg", 40), 0.4)

    def test_milligram_target_converts_to_iu(self):
        self.assertAlmostEqual(convert(1, "mg", 40), 40)

    def test_missing_conversion_rejected(self):
        with self.assertRaises(ValueError):
            convert(10, "µg", None)

    def test_invalid_unit_rejected(self):
        with self.assertRaises(ValueError):
            convert(1, "g", 40)

if __name__ == "__main__":
    unittest.main()
