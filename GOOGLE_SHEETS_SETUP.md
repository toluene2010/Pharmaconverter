# PharmaNutri — Full Google Sheets database setup

Google Sheets is the live operational store for the reference libraries. GitHub remains the version-controlled application and seed-data backup. The app can continue calculations from bundled CSV files if the cloud endpoint is temporarily unavailable; this fallback is not a guaranteed offline write queue.

## Tabs initialized from the GitHub CSV templates

| Google Sheets tab | GitHub source | Purpose |
|---|---|---|
| `NutrientLibrary` | `data/nutrient_library.csv` | Nutrient / ingredient names, synonyms and label units |
| `PortfolioProductMaster` | `data/portfolio_product_master.csv` | 42 product source-tab index; formula mapping status remains review-required |
| `PortfolioFormulaSourceLines` | `data/portfolio_formula_source_lines.csv` | 1,284 preserved extracted source lines; explicitly unvalidated |
| `UnitConversionReference` | `data/unit_conversion_reference.csv` | Unit conversion reference and calculation notes |
| `VitaminConversionReference` | `data/vitamin_conversion_reference.csv` | Vitamin conversion families and caveats |
| `MineralSaltConversionReference` | `data/mineral_salt_conversion_reference.csv` | Theoretical salt-to-element relationships and hold conditions |
| `BotanicalMarkerReference` | `data/botanical_marker_reference.csv` | Botanical and marker declarations / review rules |
| `RawMaterialLibrary` | `data/raw_material_library.csv` | Raw-material inventory and source-declared strengths |
| `MWReference` | `data/mw_reference.csv` | Molecular weights, chemical formulas and elemental targets |
| `IUReference` | `data/iu_reference.csv` | IU conversion factors |
| `ATEReference` | `data/ate_reference.csv` | Alpha-tocopherol-equivalent factors |
| `NRVDatabase` | `data/nrv_reference.csv` | Current bundled NRV reference data |
| `BaseMWReference` | `data/base_mw_reference.csv` | Base-equivalent reference data |
| `DetectionRules` | `data/detection_rules.csv` | Automatic material / nutrient matching rules |

The Excel files under `templates/` remain version-controlled downloadable formulation templates. They are not operational database tables and are not silently converted into reference data.

## 1. Prepare the Google Sheet

1. Create or open the Google spreadsheet you want PharmaNutri to use.
2. Open **Extensions → Apps Script**.
3. Replace the editor contents with the complete `GoogleSheetsBridge.gs` file from this project and save.
4. In **Project Settings → Script Properties**, add `PHARMANUTRI_API_TOKEN` with the same long random token already used in Streamlit Cloud. Do not share or commit this token.
5. Select **Deploy → Manage deployments**. Edit the existing Web App deployment or create a new one; execute as **Me** and set access to **Anyone** where your Google account permits it.
6. Copy the deployed `/exec` URL.

## 2. Configure Streamlit Community Cloud

In the app's **Settings → Secrets**, retain or add:

```toml
PHARMANUTRI_SHEETS_WEBAPP_URL = "YOUR_APPS_SCRIPT_WEB_APP_EXEC_URL"
PHARMANUTRI_SHEETS_TOKEN = "YOUR_LONG_RANDOM_TOKEN"
```

The app also accepts the earlier secret names `GOOGLE_SHEETS_WEB_APP_URL` and `PHARMANUTRI_API_TOKEN`. Do not put real credentials in GitHub.

## 3. Initialize the tabs safely

1. Redeploy the updated project to GitHub / Streamlit Community Cloud.
2. Open PharmaNutri and locate **Google Sheets database setup**.
3. Click **Initialize empty Google Sheets tabs from GitHub templates**.
4. The bridge creates/populates only tabs that are empty (or contain only a header row). Tabs that already contain data are skipped and are not overwritten.
5. Confirm the reference and portfolio tabs listed above appear in the spreadsheet.
6. In the app, under **Google Sheets database setup**, tick the merge confirmation and click **Merge latest PharmaNutri data into Google Sheets**. This updates matching source records by their first-column key, adds new records, and preserves rows/columns not supplied by the project. It can update matching source-managed fields, so review the listed tabs before confirming.
7. The `PortfolioFormulaSourceLines` tab contains unvalidated extracts only. Do not treat them as approved formulas.

## 4. Daily operation

- NutrientLibrary and RawMaterialLibrary can be edited in the app and saved to Google Sheets.
- The other reference tabs are read from Google Sheets; their GitHub CSV copies remain recovery copies. Edit those reference tabs directly in Google Sheets only with controlled review and keep the column headers unchanged.
- The app refreshes cached reference data after a successful in-app save; otherwise cached reads refresh within about 60 seconds.
- The bridge does not currently persist formulation history, batch records, COA attachments/history, approvals, users or audit events. Those require dedicated app workflows and schema validation before they should be called a complete GMP record system. PortfolioFormulaSourceLines is a source-review table only; it is not an approved formula master.

## Data integrity cautions

- The source CSV strengths are transcribed inventory declarations, not independently verified CoA results. Do not treat a listed 100% as verified potency.
- Confirm exact salt / hydrate form and elemental assay before mineral calculations.
- Chromium trichloride is recorded as anhydrous CrCl3 at 1% w/w CrCl3 in carrier; theoretical elemental chromium in the premix is 0.3284% w/w. Use the premix pathway, not the pure-salt molecular-weight pathway, and require batch CoA.
- Sodium molybdate inventory is on HOLD; do not calculate until hydrate form and salt-vs-elemental strength basis are confirmed.
- Vitamin E powder is synthetic DL-alpha-tocopheryl acetate at 50% w/w compound in carrier; theoretical α-TE factor is 0.225 mg per mg premix (0.50 × 0.45), pending batch CoA.
- Sodium selenite is provisionally anhydrous Na2SeO3; supplier identity and batch CoA remain pending.
- Keep the Sodium Molybdate source discrepancy unresolved until the supplier specification / CoA confirms the correct basis.
- `replace` is restricted to NutrientLibrary and RawMaterialLibrary. Bulk initialization (`seed`) never overwrites a non-empty tab.
- GitHub is a code and seed-data backup, not a live mirror of changes made in Google Sheets. Export periodic dated spreadsheet backups to Drive / Excel.
