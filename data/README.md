# data directory

This directory is intended to store data files used by the Pharmaconverter project (CSV, JSON, etc.).

## Uploaded raw-material library

`raw_material_library.csv` was generated from the user's uploaded raw-material inventory. It preserves the ingredient names, declared strengths, botanical names and declared markers. These are inventory declarations only; they are not automatically treated as verified potency. In the formulation calculator, choose **Custom active fraction** to select an ingredient directly from this imported list. Confirm the active constituent and batch potency against the approved specification and current CoA before using a value in a formulation.

Important: the uploaded Sodium Molybdate line states `molybdenum (50%)`, while the user's later clarification specifies a 0.5% elemental molybdenum premix and a batch CoA assay of 0.48%. This conflict is explicitly flagged in the library. Do not assume the 50% entry means 0.5%; verify the controlled specification and material identity. The application keeps pure sodium molybdate salts in the molecular-weight reference and the premix on the direct-assay pathway.
