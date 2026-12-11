# Update notes – reference database audit

## Changes in this revision
- Rebuilt `data/nrv_reference.csv` around the EU adult labelling NRVs in Regulation (EU) No 1169/2011, Annex XIII.
- Removed the duplicate Vitamin E row.
- Preserved common searchable nutrient aliases while documenting that aliases are not separate NRVs.
- Retained potassium, chloride, phosphorus and fluoride as EU Annex XIII nutrients; removed boron, silicon, choline and beta-carotene from the EU NRV lookup because they are not Annex XIII NRVs.
- Added explicit equivalent units for Vitamin A (µg RE), Vitamin E (mg α-TE) and niacin (mg NE).
- Updated NRV calculation unit handling so qualified microgram units are recognised.
- Added `data/REFERENCE_DATABASE_GUIDE.md` explaining molecular-weight, IU, alpha-TE and COA assay-basis limitations.

## Important limitations retained
- This update does not certify or validate the software for GMP use.
- Existing molecular-weight, IU and alpha-TE factors have not all been independently requalified against supplier CoAs and current official standards. Review them before production use.
- The calculator does not automatically transform a mass value into RE, α-TE or NE solely because the NRV unit is expressed in that equivalent. The input amount must already be calculated on the corresponding basis.
- No Nigerian-specific NRV profile has been invented or represented as official.

## Formula parser correction and regression tests
- Replaced the simple element-subscript regex with a nested chemical-formula parser.
- Supports parentheses/brackets, element subscripts, hydrate segments using `.` or `·`, and simple terminal ionic charges.
- The parser now raises an explicit validation error for malformed formulas or missing target elements instead of silently assuming one target atom.
- Updated the original elemental conversion workflow to multiply by the target-element atom count from the selected reference formula.
- Added offline regression tests under `tests/test_formula_parser.py`.
- Tested all non-empty, non-variable formulas in `data/mw_reference.csv`; all 127 rows parsed successfully.
- Full live Streamlit UI and export testing still requires installing the dependencies in `requirements.txt` in a connected environment.

## Nutritional Information / Label Generator
- Added a consumer-facing nutritional panel generated from per-unit formulation nutrient targets, separate from the technical raw-material batch weighing report.
- Added serving size/unit controls, editable nutrient display names and label amounts, optional custom rows for botanicals and other ingredients, and row visibility controls.
- Added PDF, Excel and CSV exports for the nutritional panel.
- Added an editable nutrient reporting library covering common vitamins, minerals, carotenoids, botanicals and other supplement ingredients.
- NRV calculations are shown only when a matching reference exists and the entered label unit matches the reference unit. The supplied NRV database is EU Regulation 1169/2011; Nigeria/NAFDAC is selectable but requires verified market-specific NRV values to be entered rather than assuming EU values apply.
- Label preview is a development aid and does not constitute regulatory label approval. Verify ingredient identity, nutrient equivalents, tolerances, claims and applicable market requirements before artwork/release.
