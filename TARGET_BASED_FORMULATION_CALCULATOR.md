# Pharmaconverter — Target-Based Formulation Calculator addition

This update is based on the exact `Pharmaconverter-main` Streamlit/GitHub project supplied by the user.
It adds a **Target-Based Formulation Calculator** to the existing `App.py`; it does not replace the
existing material conversion workflow, CSV reference files, PDF/Excel/CSV reports, or templates.

## Start
Install the existing requirements and run the same command/workflow used by the current project:
`streamlit run App.py`

## New function
At the bottom of the existing app, open **Target-Based Formulation Calculator**.

You can add multiple ingredient requirements to one calculation. For each line, specify:
- The nutrient/active target and its desired amount per serving.
- The raw material form to supply that target.
- Raw material assay/potency.
- Formulation overage.
- Number of servings/units in the batch.

The app calculates the raw material quantity per serving and total batch quantity, then aggregates
the total requirement by raw material and exports an Excel workbook.

## Supported calculation modes
1. **Elemental mineral** — uses the molecular weight and target element atomic weight from
   `data/mw_reference.csv`. The target atom count is suggested from the molecular formula where
   possible and can be edited.
2. **Salt/base equivalent** — uses `data/base_mw_reference.csv` and matching detection rules.
   Confirm that the target form and stoichiometry represent the intended nutrient equivalent.
3. **IU potency** — reverse calculates from the factor in `data/iu_reference.csv`.
4. **Custom active fraction** — for botanical extracts, standardised materials, premixes or other
   materials without a single useful molecular weight. Enter a verified active/potency percentage.

## Worked example
For a target of **120 µg elemental copper per serving**, using **Copper Sulphate Pentahydrate**
(MW 249.685; one Cu atom per formula unit), 100% assay, 0% overage:
- Copper fraction = 63.546 / 249.685 = 0.25450468
- Raw material per serving = 0.120 mg / 0.25450468 = approximately **0.4715 mg**
- For 1,000 servings = approximately **471.5 mg** total.

The current supplied reference database contains Copper Sulphate Pentahydrate, not an ingredient
named "Copper Decahydrate". Do not select a different hydrate or infer its molecular weight.
Add the exact chemical form and verified molecular weight/formula from the approved specification
or CoA before using it.

## Important technical controls
- Assay must be between >0 and 100%.
- Overage is applied to the desired target amount.
- Batch quantity = per-serving raw material requirement × number of servings.
- For compounds with multiple target atoms (e.g. the supplied Copper Citrate formula
  `C12H10Cu3O14`), the calculator suggests a target count of 3 from the formula.
- For salt/base equivalents, confirm the stoichiometric coefficient. The simple molecular-weight
  ratio is not valid for every salt, complex, chelate, mixture or vitamin derivative.
- For botanical extracts, enzymes, probiotics, oils and proprietary premixes, use a verified
  potency/active fraction or an appropriate specialised conversion reference. Do not use molecular
  weight where the material is a mixture or its potency is variable.
- Check all formula, assay, hydrate state, target definition and supplier CoA data before
  approving a production formula. This calculator is a calculation aid, not a substitute for
  formulation review, quality approval or regulatory assessment.

## Files changed
- `App.py` — additive module appended after the existing application workflow.
- No existing reference CSV or template is removed or overwritten.
- No new Python package is required beyond the project's existing `requirements.txt`.
