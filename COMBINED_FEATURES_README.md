# PharmaNutri – Combined Nutritional Label Generator + Persistent Ingredient Database

This project combines both requested features in one Streamlit application (`App.py`):

1. **Nutritional Information / Label Generator** – builds a consumer-facing nutrition panel from the active formulation targets, with serving size, selectable NRV market, editable label rows, and PDF/Excel/CSV export.
2. **Persistent Nutrient and Ingredient Library** – add, edit, maintain, and export custom nutrients/ingredients. Records are stored in `data/pharmanutri_library.db` (SQLite) and persist across app restarts on the same installation.

## Run

```bash
pip install -r requirements.txt
streamlit run App.py
```

The SQLite database is created automatically on first launch. The starter `data/nutrient_library.csv` is imported once if the database is empty. Back up `data/pharmanutri_library.db` regularly.

## Important

- The label generator is separate from the technical batch-weighing report.
- NRV percentages are calculated only when a matching reference and compatible unit are available. The bundled NRV file contains EU reference values; enter verified values for other markets.
- Adding an ingredient to the persistent reporting library does not establish its potency, assay, safety, or regulatory NRV. Those must be verified independently.
