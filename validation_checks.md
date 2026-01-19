# Possible Validation Checks for Shipment Orders

Based on `evaluation/Eval_Set-User_Prompts.csv` and `data/package.json`, the following checks are required:

## 1. Field Integrity Checks
- **Field Existence**: Verify fields like `weight_lbs`, `volume_cuft`, `pallet_count`, `case_count` exist when required.
- **Data Types**: Ensure numeric fields are numbers and date fields are valid datetime strings.

## 2. Quantity Checks (Weight, Volume, Pallets, Cases)
- **Per-Shipment Range**: `min <= value <= max`
- **Per-Shipment Exact**: `value == target`
- **Aggregate Sum (Total)**: `sum(values) == target` or `min <= sum(values) <= max`
- **Average (Mean)**: `mean(values) == target`
- **Standard Deviation**: `std_dev(values) ≈ target`
- **Modulo/Divisibility**: `value % factor == 0`
- **Uniqueness**: All values in the list must be unique.
- **Ratios**: Check relationships between fields (e.g., `weight / volume == ratio`).

## 3. Location Checks (Pickup & Delivery)
- **Specific Match**: City/State/Zip matches exactly.
- **List Inclusion**: Location is within a provided list (e.g., "Portland, Eugene").
- **State Check**: State matches target (e.g., "CA").
- **Zip Code Range**: Zip code falls numerically within a range.
- **Distance**: Calculated distance between pickup and delivery (requires geocoding or mock logic).

## 4. Commodity & Equipment Checks
- **Exact Match**: `commodity == "Electronics"`, `equipment_required == "Dry Van"`.
- **Category Match**: Check if commodity/equipment belongs to a defined group (e.g., "Refrigerated" implies "Refrigerated Truck").
- **Equipment Distribution**: "X flatbeds, Y dry vans".

## 5. Date & Time Checks
- **Specific Date**: Pickup/Delivery on `YYYY-MM-DD`.
- **Date Range**: Date between Start and End.
- **Time Window**: Time is between `HH:MM` and `HH:MM`.
- **Deadline**: Date/Time <= Target.
- **Duration**: `Delivery - Pickup <= max_duration`.
- **Non-Overlapping**: Time windows of shipments do not overlap.
- **Sequential Constraints**: "Day 1 total < Day 2 total".

## 6. Complex & Distribution Checks
- **Percentage Split**: "40% to City A, 60% to City B".
- **Bin Packing**: Shipments fit into N trucks with specific capacities.
- **Graph Constraints**: specific pairs cannot be on same day.
- **Pattern Matching**: Values follow a sequence (Arithmetic, Fibonacci).
