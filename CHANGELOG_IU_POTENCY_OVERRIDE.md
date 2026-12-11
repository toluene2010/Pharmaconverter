# IU potency override update

- Added editable IU activity potency for the IU potency calculation mode.
- Supports supplier/CoA values entered as IU/g or IU/mg.
- Converts IU/g to IU/mg by dividing by 1,000.
- Keeps the reference database value available as a fallback and labels its source.
- A measured supplier/CoA IU potency is treated as the activity of the supplied material; the separate percentage assay is not applied again, preventing double correction.
- Stores the potency value, unit and source with each calculation row so the result report can show the calculation basis.

Important: enter the activity exactly as stated on the relevant supplier specification or batch CoA, and confirm that the IU definition and vitamin chemical form match the intended nutrient claim. This software feature does not independently validate supplier potency.
