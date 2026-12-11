# PharmaConverter correction and regression test report

## Changes
- Fixed the salt-to-base conversion branch by initializing the stoichiometric multiplier before it is used in the result status and calculation.
- Added a direct elemental-assay route for the explicitly named sodium molybdate premix variants. The entered `Conc (%)` is treated as elemental molybdenum potency; molecular-weight conversion is bypassed for that premix only.
- Kept pure sodium molybdate anhydrous/dihydrate/decahydrate entries in the molecular-weight reference table for stoichiometric salt calculations.
- Updated the target-based calculator guidance: for the user's 0.48% Mo CoA premix, use Custom active fraction = 0.48% and assay = 100%, avoiding double application of the assay.
- Set manganese sulphate monohydrate as the preferred manganese form and removed the heptahydrate preferred flag.
- Set sodium selenite anhydrous as preferred and removed the sodium selenate decahydrate preferred flag. These are separate compounds and are not interchangeable.

## Automated tests
- 10 unit/regression tests passed.
- Python syntax compilation passed.
- CSV reference table preference checks passed.

## Numerical sanity check
For a 0.48% elemental Mo premix:
- 100 mg premix supplies 0.48 mg = 480 micrograms elemental Mo.
- To supply 100 micrograms Mo, required premix = 100 / 0.0048 = 20.8333 mg.

## Limitations
The live Streamlit UI could not be launched in this execution environment because Streamlit is not installed. Browser interaction, download buttons, and end-to-end export generation therefore remain unverified here. Confirm actual supplier identity/hydrate and CoA basis before use. The preferred-form changes apply to the named reference entries; a supplier's confirmed material specification takes precedence.
