# PharmaNutri app and database update — 14 December 2026

## Included
- Updated Streamlit app and Apps Script Google Sheets bridge.
- Google Sheets merge action for controlled updates to existing reference tabs; new empty tabs are initialized by seed.
- Expanded 72-row RawMaterialLibrary with chemical form, hydration, declared-strength basis, theoretical active fraction, calculation status, CoA requirement and calculation rule.
- Updated molecular-weight, IU, α-TE, NRV, base molecular-weight and detection-rule seed references.
- Added conversion-reference seed tabs for units, vitamins, mineral salts and botanical markers.
- Added 42-product source index and 1,284 extracted portfolio formula source lines for review.
- Added portfolio browser to the app.

## Key material controls
- Chromium trichloride: anhydrous CrCl3, 1% w/w CrCl3 in carrier; theoretical elemental Cr in premix = 0.3284% w/w. The app requires the custom-active-fraction pathway for this premix and warns that batch CoA is required.
- Vitamin E acetate powder: synthetic DL-alpha-tocopheryl acetate, 50% w/w compound in carrier; theoretical α-TE factor = 0.225 mg α-TE per mg premix. The app resolves the inventory spelling “Vitamine E” to Vitamin E for the α-TE lookup.
- Sodium molybdate: HOLD; the app blocks the legacy premix calculation until hydrate and salt-versus-elemental basis are confirmed.
- Sodium selenite: anhydrous Na2SeO3 provisionally; supplier identity and batch CoA confirmation required.
- Catalogue declarations, including 100%, are not verified batch assay.

## Portfolio caution
The 1,284 extracted formula lines preserve source values and cells but are unvalidated. They may represent nutrient targets, raw-material weights, premix quantities or calculated values. The portfolio browser labels them as unvalidated and does not load them as active production formulas. Product-by-product mapping and technical review remain necessary.

## Deployment
See `GOOGLE_SHEETS_SETUP.md`. After deploying the updated `GoogleSheetsBridge.gs`, use the app's **Initialize empty Google Sheets tabs** button for new tabs, then review and confirm **Merge latest PharmaNutri data into Google Sheets** to update existing reference records.

## Verification
Python syntax compilation and all 41 automated tests passed in the build environment. Google Sheets live merge was not executed from this environment because the user's private Web App URL/token are not available here.
