# PharmaNutri — Google Sheets setup

This project reads the Nutrient / Ingredient Library from a Google Sheet through the Apps Script web app.

## Streamlit Community Cloud Secrets

The app accepts either the current names below or the earlier names used in setup instructions. Use one pair only:

```toml
PHARMANUTRI_SHEETS_WEBAPP_URL = "YOUR_APPS_SCRIPT_WEB_APP_EXEC_URL"
PHARMANUTRI_SHEETS_TOKEN = "YOUR_LONG_RANDOM_TOKEN"
```

Earlier compatible names:
```toml
GOOGLE_SHEETS_WEB_APP_URL = "YOUR_APPS_SCRIPT_WEB_APP_EXEC_URL"
PHARMANUTRI_API_TOKEN = "YOUR_LONG_RANDOM_TOKEN"
```

Do not publish the token or commit it to GitHub.

## Apps Script

1. Open the `PharmaNutri Database` spreadsheet.
2. Select Extensions → Apps Script.
3. Paste the contents of `GoogleSheetsBridge.gs` and save.
4. In Project Settings → Script Properties, add `PHARMANUTRI_API_TOKEN` with the same secret used in Streamlit.
5. Deploy → New deployment → Web app.
6. Execute as: Me. Access: Anyone (if your Google Workspace permits it).
7. Copy the `/exec` URL into Streamlit Secrets.
8. Reboot the Streamlit app.

## Test

Open the app and use the prominent **Open Nutrient & Ingredient Library** link near the top. Add a test ingredient, save it, and confirm it appears in the `NutrientLibrary` tab in the spreadsheet. Refresh the app and confirm it remains.

## Scope and data safety

The current bridge stores only the Nutrient Library fields listed in the code. It does not yet store COA history, raw-material master records, formula revisions, batch records, or approvals. The `save` action replaces the entire NutrientLibrary sheet contents with the submitted library. Keep a backup before bulk editing. Do not use it as a store for unrelated sheets.


## Important: redeploy the Apps Script after updating the bridge

The bridge must return raw JSON using `ContentService` (not `HtmlService`). If the app reports `Expecting value: line 1 column 1`, it received an empty or non-JSON response instead of the expected JSON object.

1. Open the Google Sheet linked to this app, then **Extensions → Apps Script**.
2. Replace the existing script with the updated `GoogleSheetsBridge.gs` from this project and save. Keep the existing `PHARMANUTRI_API_TOKEN` Script Property unchanged.
3. Select **Deploy → Manage deployments**. Edit the existing Web App deployment (pencil icon), choose **New version**, and deploy.
4. Keep **Execute as: Me** and **Who has access: Anyone** (if your Google Workspace policy permits it).
5. Confirm the Streamlit Secret URL is the deployed Web App URL ending in `/exec`, not the Apps Script editor URL or a `/dev` test URL. Do not share the token.
6. Reload the Streamlit app and try saving one test ingredient.

The app now reports a short response preview if Google returns an HTML sign-in/error page, which helps distinguish a deployment/access problem from a storage error.
