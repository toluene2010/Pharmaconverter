# Reference database guide

## NRV reference
`nrv_reference.csv` contains EU adult labelling reference values from Regulation (EU) No 1169/2011, Annex XIII, with searchable ingredient/nutrient aliases. Alias rows are lookup conveniences, not additional independent NRVs. Units preserve nutrient expression bases such as µg RE, mg α-TE and mg NE. The calculator converts a supplied mg quantity to µg where the NRV unit begins with µg; it does not itself convert a nutrient into RE, α-TE or NE. The formulation engine must supply an amount already expressed on the stated equivalent basis.

The database intentionally excludes boron, silicon and choline from the EU Annex XIII set because they are not listed there. Potassium, chloride, phosphorus and fluoride are retained because they are listed in Annex XIII. No Nigerian-specific NRV is asserted in this file. Add a separately sourced national profile only after confirming the applicable NAFDAC/Nigerian reference.

## Molecular-weight reference
`mw_reference.csv` contains material-specific formula and molecular-weight records. Confirm the exact salt, hydrate, solvate and formula against the current supplier specification/CoA before use. The calculator's target atom count is a suggested value and must be checked for each formula. Mixtures, variable-composition materials and proprietary premixes should use a verified potency basis rather than an assumed molecular weight.

## IU and alpha-tocopherol references
`iu_reference.csv` and `ate_reference.csv` are conversion lookups. Their factors are material-form-specific and must be checked against the declared chemical form, source/stereochemistry, concentration and applicable standard. A powder labelled 50% must not be treated as 50% active ester or 50% vitamin activity until its specification/CoA defines that basis.

## COA assay basis
For mineral salts, distinguish assay of the salt from assay reported as the elemental nutrient. Apply molecular conversion only to salt-basis assay. If the CoA reports elemental content directly, use that direct elemental potency and do not apply the salt-to-element factor again.

These files are calculation references, not regulatory approval or a substitute for technical review and verification against official/current sources.
