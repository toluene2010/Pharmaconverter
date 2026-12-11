# PharmaNutri simple formulation workflow

1. Open **Formulate a tablet, capsule or serving**.
2. Choose a calculation method:
   - Elemental mineral for a pure chemical salt with a verified formula.
   - Salt/base equivalent for a salt supplying a vitamin/base nutrient.
   - IU potency for materials with a verified IU-per-mg reference.
   - Custom active fraction for botanical extracts, premixes and ingredients selected from the uploaded raw-material library.
3. In **Custom active fraction**, choose the ingredient from **Choose ingredient from your uploaded raw-material database**. The source strength and marker are displayed as reference information.
4. Enter the nutrient/active name and verified active potency percentage. Enter the batch assay separately only if it is an additional assay correction. Do not apply the same COA potency twice.
5. Select Tablet, Capsule, Sachet, Serving or Other unit.
6. Enter the desired nutrient/active amount per one unit and its unit.
7. Enter the number of units to manufacture and any justified overage.
8. Add the ingredient requirement, then calculate. The output gives raw material per unit and total batch requirement, plus an Excel export.

## Important controls

- Uploaded inventory strengths are not automatically treated as verified assay values.
- Botanical extract markers must be tied to the intended active constituent (e.g. ellagic acid, cynarin or polyphenols).
- For the sodium molybdate premix, use direct elemental Mo potency 0.48% from the batch CoA with the additional assay set to 100% if that 0.48% is already the final potency. Do not use the pure salt molecular-weight route for the premix.
- Pure anhydrous sodium molybdate and its hydrates remain distinct chemical-form entries in the molecular-weight database.
- Verify every calculation against approved specifications and batch CoA before manufacture.


## Flexible vitamin target units (IU, µg, mg)

In IU potency mode, the target unit selector supports IU, µg and mg. IU targets are used directly. µg and mg targets are converted to IU using the selected material's form-specific IU reference (IU/mg). The report records the conversion basis. If no verified reference is available for the selected vitamin form, the application stops and asks for an approved conversion rather than guessing. Supplier/CoA IU potency remains independently editable in IU/g or IU/mg and is not assay-corrected a second time.
