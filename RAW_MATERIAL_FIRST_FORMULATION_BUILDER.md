# PharmaNutri — raw-material-first formulation entry

## New workflow
- Product formula imports from the legacy portfolio workbook are disabled.
- The extracted 42-product formula CSVs and normalized portfolio workbook are excluded from this release.
- Users create a formulation by entering a product name, dosage form and batch unit count, then selecting each raw material from the raw-material catalogue and entering its quantity per unit.
- Batch quantity is calculated as quantity per unit × batch units, retaining the entered unit.
- Raw materials on HOLD cannot be added.
- The current builder is a draft entry and Excel export workflow. It does not yet persist formulation drafts to Google Sheets, and it does not infer active nutrient delivery or NRV from the raw material quantity. Those calculations require verified material potency/chemical form and will be added as a separate calculation layer.

## Important
The original product formulation workbook is not used to populate product formulas. The raw-material catalogue and conversion reference libraries remain separate. A catalogue declaration is not a substitute for the batch CoA or QA/QC release.
