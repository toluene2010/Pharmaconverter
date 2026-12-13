# Google Sheets full reference database update

- Expanded the Apps Script bridge from a single nutrient tab to multiple named reference tabs.
- Added safe one-time initialization that only populates empty tabs from bundled GitHub CSV templates.
- Connected reference loaders to their corresponding Google Sheets tabs with bundled CSV fallback.
- Added in-app editing and saving for RawMaterialLibrary, alongside the existing NutrientLibrary editor.
- Kept replace operations restricted to the two editable libraries; reference tabs are not overwritten by normal app actions.
- Retained GitHub CSVs and Excel templates as version-controlled backup/source files.
- Explicitly documented transactional modules that are not yet persisted (COA history, formulations, batches, approvals, users and audit trail).
