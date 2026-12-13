# PharmaNutri update — 13 December 2026

## Included in this update
- Vitamin E ingredients are now resolved to the nutrient identity `Vitamin E` even if a stale custom-target field contains another nutrient name.
- Vitamin E α-TE targets are used as the declared nutrient amount for NRV evaluation rather than the intermediate mass of the selected acetate/tocopherol form.
- The nutritional label generator now preserves an explicit `mg α-TE` / `µg α-TE` declaration when the formulation target basis is α-TE. It does not substitute commercial powder weighing mass for the consumer-facing nutrient declaration.
- The label preview and PDF can additionally show a form-specific Vitamin E IU equivalent when the reference database supports the conversion. IU-targeted nutrients remain displayed in their declared IU unit without a redundant duplicate column value.
- Expanded Vitamin E target-basis help text to distinguish α-TE activity from chemical-form mass and commercial premix concentration.
- Added regression checks for Vitamin E nutrient mapping and α-TE label output.

## Important limitations / release controls
- A raw-material declaration such as `Vitamin E Acetate 50%` is not enough to determine whether 50% means acetate compound by weight or α-TE activity. Confirm chemical form and potency basis with the supplier before calculating a production batch.
- This update does not certify a formulation or approve label artwork. Verify all reference factors, NRVs and market-specific label rules with the applicable current regulatory requirements and QA/regulatory review.
- The label generator continues to use the user-entered formulation target and selected serving size. It does not independently validate claims, stability, overages, or finished-product assay.
- Existing local SQLite commercial material / CoA records remain local; the Google Sheets bridge does not automatically make those records cloud-persistent.
