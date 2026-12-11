# PharmaConverter regression test report

## Passed in this environment
- Python AST parse and `py_compile` of `App.py`.
- Four offline chemical formula parser regression tests.
- Nested groups: `Mg(OH)2`, `Al2(SO4)3`, `Mg3(PO4)2`, `Cu3(C6H5O7)2`.
- Hydrate notation: `CuSO4.5H2O`, `C6H6MgO7·9H2O`.
- Explicit failure for malformed formulas and target elements absent from a formula.
- All 127 non-empty/non-variable formula entries in `data/mw_reference.csv` parsed successfully.

## Not verified here
- Streamlit interactive launch, because Streamlit and other project dependencies are not installed and package installation is unavailable in this offline environment.
- Browser workflows, Excel/PDF downloads, uploaded workbook handling, and full end-to-end formulation workflows.
- Scientific correctness of every molecular weight, assay, IU conversion, alpha-tocopherol equivalent, and regulatory reference. Parsing a formula does not independently validate the reference molecular weight or supplier specification.

Run local tests with:

```bash
python -m unittest discover -s tests -v
python -m py_compile App.py
pip install -r requirements.txt
streamlit run App.py
```
