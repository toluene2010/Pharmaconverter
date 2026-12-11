import ast
import pathlib
import types
import unittest

APP = pathlib.Path(__file__).resolve().parents[1] / "App.py"

class ElementNameResolutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree = ast.parse(APP.read_text(encoding="utf-8"))
        fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "get_element_data")
        module = ast.Module(body=[fn], type_ignores=[])
        namespace = {"periodictable": types.SimpleNamespace()}
        exec(compile(module, str(APP), "exec"), namespace)
        cls.get_element_data = staticmethod(namespace["get_element_data"])

    def test_full_element_names_resolve(self):
        expected = {
            "Magnesium": (24.305, "Magnesium"),
            "Copper": (63.546, "Copper"),
            "Manganese": (54.938044, "Manganese"),
            "Chromium": (51.9961, "Chromium"),
            "Selenium": (78.971, "Selenium"),
            "Zinc": (65.38, "Zinc"),
        }
        for name, result in expected.items():
            with self.subTest(name=name):
                self.assertEqual(self.get_element_data(name), result)

    def test_symbols_also_resolve(self):
        for symbol, name in [("Mg", "Magnesium"), ("Cu", "Copper"), ("Mn", "Manganese"),
                             ("Cr", "Chromium"), ("Se", "Selenium"), ("Zn", "Zinc")]:
            with self.subTest(symbol=symbol):
                self.assertEqual(self.get_element_data(symbol)[1], name)

    def test_unknown_element_returns_none(self):
        self.assertEqual(self.get_element_data("NotAnElement"), (None, None))

if __name__ == "__main__":
    unittest.main()
