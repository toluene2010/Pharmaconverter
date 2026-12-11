# PharmaNutri — GitHub + Streamlit Community Cloud deployment

## Recommended deployment

1. Create a private GitHub repository (recommended for proprietary formulation logic).
2. Upload the contents of this project folder to the repository root. `App.py` must be at the repository root.
3. Create a PostgreSQL database in Supabase (or another managed PostgreSQL provider). Keep its credentials private.
4. In Supabase, copy the PostgreSQL connection string. Use the session/pooler connection string if your network/provider requires it; ensure SSL is enabled.
5. In Streamlit Community Cloud, deploy the GitHub repository and select `App.py` as the main file.
6. Open the deployed app's **Settings → Secrets** and add:

```toml
DATABASE_URL = "postgresql://USER:PASSWORD@HOST:5432/postgres?sslmode=require"
```

7. Save and reboot/redeploy the app. Open **Nutritional Information / Label Generator → Nutrient and ingredient library**. It should report **Cloud persistence enabled** and **PostgreSQL**.

## Important data behaviour

- When `DATABASE_URL` is configured, the ingredient library is stored in PostgreSQL and is independent of the GitHub repository and Streamlit app filesystem. Ingredient additions and edits persist through app restarts and redeployments.
- Without `DATABASE_URL`, the app falls back to local SQLite for development. Streamlit Community Cloud local storage is not guaranteed to persist; do not use this mode as the production ingredient database.
- The app creates the `nutrient_library` table automatically and imports `data/nutrient_library.csv` once when the database table is empty.
- Do not commit `.streamlit/secrets.toml`, database credentials, or live SQLite database files to GitHub. `.gitignore` excludes them.
- Back up the managed PostgreSQL database regularly using the provider's backup/export tools.

## Local development

```bash
pip install -r requirements.txt
streamlit run App.py
```

For local PostgreSQL testing, set `DATABASE_URL` as an environment variable. Otherwise SQLite is used locally.

## Scope note

This change makes the **nutrient/ingredient library** persistent in cloud deployment. Other application data modules that still use local SQLite or files require their own migration before they can be considered cloud-persistent or multi-user safe.
