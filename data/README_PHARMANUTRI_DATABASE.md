# PharmaNutri reference data

The CSV files in this directory are version-controlled seed copies for Google Sheets. Google Sheets is the live reference database when configured.

## User-confirmed chemical and potency controls
- Chromium trichloride: anhydrous CrCl3; 1% w/w CrCl3 compound in carrier. Theoretical elemental chromium in premix = 0.3284% w/w (3.284 mg/g premix); batch CoA required. The pure CrCl3 molecular-weight reference is NOT the premix potency.
- Sodium molybdate: HOLD. Hydrate form and whether 50% refers to salt or elemental molybdenum are unresolved. Do not calculate.
- Vitamin E acetate powder: synthetic DL-alpha-tocopheryl acetate, 50% w/w compound in carrier. Theoretical α-TE = premix mass × 0.50 × 0.45 = 0.225 mg α-TE/mg premix. Actual batch CoA required.
- Sodium selenite: anhydrous Na2SeO3 is user-stated provisionally; supplier identity and batch CoA confirmation required.
- Phytonadione powder: 20% Vitamin K1 by weight is user-confirmed declaration; batch assay required.

Catalogue strengths (including 100%) are declarations, not verified batch assay. Distinguish compound assay, elemental nutrient assay, active-vitamin potency and botanical marker assay. Do not apply a stoichiometric conversion when the CoA already reports the nutrient directly.

## Portfolio tables
`portfolio_product_master.csv` lists the 42 source product tabs. `portfolio_formula_source_lines.csv` contains 1,284 extracted source lines from the portfolio workbook. These lines are explicitly UNVALIDATED: the adjacent numeric values may be nutrient targets, raw-material weights, premix masses or calculation outputs. They must not be used directly as manufacturing formula records until each sheet is mapped and reviewed.

The user-supplied source workbook is preserved unchanged.
