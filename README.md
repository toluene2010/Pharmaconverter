# PharmaNutri

Streamlit supplement formulation and batch calculation application with Google Sheets as the cloud reference database.

## Deployment
1. Upload the contents of this project folder to the connected GitHub repository.
2. In Apps Script, replace the deployed bridge code with `GoogleSheetsBridge.gs`, save, and redeploy the Web App.
3. Keep the existing Streamlit secrets `PHARMANUTRI_SHEETS_WEBAPP_URL` and `PHARMANUTRI_SHEETS_TOKEN`.
4. In PharmaNutri, open **Google Sheets database setup**. Run **Initialize empty Google Sheets tabs from GitHub templates** for new tabs.
5. Review the target Google Sheets tabs, tick the merge confirmation, and run **Merge latest PharmaNutri data into Google Sheets** to update existing reference rows.
6. See `GOOGLE_SHEETS_SETUP.md` and `PHARMANUTRI_DATABASE_UPDATE_2026-12-14.md` for details.

## Important data status
The 42 product names and 1,284 source formula lines are imported for review only. The extracted numeric values have not been normalized or approved as manufacturing formulas. Sodium molybdate remains on HOLD. User-confirmed material forms and potency bases are recorded with CoA requirements. Do not treat catalogue strengths as verified batch assay.


## Formulation entry policy
Product formula extraction/import from the legacy portfolio workbook is disabled. Create formulations manually by selecting raw materials from the Raw Material Library and entering quantities per unit. The raw-material catalogue and calculation references remain separate from user-created product formulas.
