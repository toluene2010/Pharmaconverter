# Change: Single product-level production quantity

- Removed `Number of Units` from the ingredient-level Excel/CSV upload template.
- Added/positioned one product-level `NUMBER OF TABLETS / UNITS TO MANUFACTURE` input before formula upload.
- Every imported ingredient now inherits the same production quantity from that single input.
- Legacy uploads that still contain `Number of Units` remain accepted, but that repeated column is ignored; the single product-level input is authoritative.
- Nutrient targets remain per tablet/capsule/serving. Per-unit raw-material requirements and total batch requirements continue to be calculated separately.
