# PharmaNutri Streamlit update

## Changes in this revision
- Added product/document metadata to the target-based formulation workflow: manufacturer, product name/code, dosage form, batch, formula revision, production quantity, supplier/lot/CoA references, and prepared/checked/approved fields.
- Added explicit custom-potency interpretation:
  - Label claim × relative assay.
  - Actual active content (% w/w), treated as final potency.
  - Direct elemental assay (%), treated as final potency.
  This prevents multiplying an already-final COA potency by assay a second time.
- Added mass-based NRV percentage to the nutrient calculation result where a matching NRV reference exists. IU targets are not assigned an NRV percentage without an explicit unit conversion.
- Added controlled Excel report sheets for batch record, batch weighing, raw-material summary and technical calculation details.
- Added printable PDF report with traceability metadata, target/weighing table, calculation basis and prepared/checked/approved signature spaces.
- Corrected the Beta-Carotene Powder inventory auto-match to use its declared 10% active fraction rather than a generic IU pathway.

## Verification
- Python syntax compilation passed.
- Automated test suite: 33 tests passed.
- Streamlit browser/UI execution and generated PDF/Excel download interaction were not exercised in this environment.

## Important GMP limitation
This remains a calculation-support tool, not validated GMP software or an electronic batch-record approval system. Approved formula revision control, immutable audit trail, electronic signatures, secure user roles, and verified CoA-to-batch binding still require a controlled database/workflow and QA validation. Supplier identity, lot-specific potency, chemical form/hydration state and COA basis must be verified before manufacturing.
