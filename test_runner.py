import csv
import re
import json
import sys
import importlib.util
from datetime import datetime
from validator import ShipmentValidator

# Import the dataset creator module dynamically
try:
    import dataset_creator
except ImportError:
    dataset_creator = None

class TestRunner:
    def __init__(self, csv_path):
        self.csv_path = csv_path
        self.results = []

    def load_prompts(self):
        prompts = []
        with open(self.csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                prompts.append(row)
        return prompts

    def parse_value(self, text):
        """Attempts to parse a number from text (int or float)."""
        try:
            return float(text.replace(',', ''))
        except ValueError:
            return text

    def extract_constraint_value(self, prompt, regex_patterns):
        """
        Tries to extract a value from the prompt using a list of regex patterns.
        Returns the first match.
        """
        for pattern in regex_patterns:
            match = re.search(pattern, prompt, re.IGNORECASE)
            if match:
                groups = match.groups()
                if len(groups) == 1:
                    return self.parse_value(groups[0])
                return [self.parse_value(g) for g in groups]
        return None

    def get_validation_logic(self, prompt, field_tested):
        """
        Decides which validator method to call based on 'Primary Field Tested'
        and extracts the necessary parameters from the prompt.
        
        Returns: function(validator) -> (bool, errors)
        """
        # Map field names from CSV text to JSON fields
        field_map = {
            "totalWeightLbs": "weight_lbs",
            "totalVolumeCuFt": "volume_cuft",
            "totalPalletCount": "pallet_count",
            "totalCaseCount": "case_count",
            "shipToLocationAddress.zipCode": "delivery_location.zipcode",
            "shipToLocationAddress.city": "delivery_location.city",
            "shipToLocationAddress.state": "delivery_location.state",
            "shipToLocationAddress.countryCode": "delivery_location.country",
            "commodityCode": "commodity",
            "equipmentTypeCode": "equipment_required",
            "pickupFromDateTime": "ready_date",
            "pickupToDateTime": "ready_date", # Assuming generic pickup date field
            "deliveryFromDateTime": "delivery_deadline", # Mapping to available fields
            "deliveryToDateTime": "delivery_deadline"
        }

        # Determine the JSON field
        json_field = None
        for k, v in field_map.items():
            if k in field_tested:
                json_field = v
                break
        
        # Guard clause: if we can't identify the field, fall back to structure check
        if json_field is None:
             return lambda v: v.validate_structure()

        # --- Specific Logic for Zip Codes (String) ---
        if "zipCode" in field_tested and "specific" in field_tested:
             match = re.search(r"zip code (\d{5})", prompt, re.IGNORECASE)
             if match:
                 return lambda v: v.validate_exact_value(json_field, match.group(1))

        # --- Logic for Quantity Fields (Weight, Volume, etc.) ---
        if "exact value" in field_tested or "specific" in field_tested:
            # Look for number near the field name keywords
            target = self.extract_constraint_value(prompt, [
                r"exactly ([\d,]+)", 
                r"(\d+) (?:pounds|lbs|cubic feet|cuft|pallets|cases)",
                r"zip code (\d{5})"
            ])
            if target is not None:
                return lambda v: v.validate_exact_value(json_field, target)

        elif "range" in field_tested:
            vals = self.extract_constraint_value(prompt, [
                r"(\d+)[- ]*to[- ]*(\d+)", 
                r"between ([\d,]+) and ([\d,]+)"
            ])
            if vals and len(vals) == 2:
                return lambda v: v.validate_range(json_field, vals[0], vals[1])

        elif "aggregate" in field_tested:
            target = self.extract_constraint_value(prompt, [r"total.*?([\d,]+)"])
            if target is not None:
                return lambda v: v.validate_aggregate_sum(json_field, target_sum=target)

        elif "mean" in field_tested:
            target = self.extract_constraint_value(prompt, [r"mean.*?([\d,]+)", r"average.*?([\d,]+)"])
            if target is not None:
                return lambda v: v.validate_mean(json_field, target, tolerance=target*0.01) # 1% tolerance

        # --- Logic for Locations ---
        if "zipCode" in field_tested:
            if "range" in field_tested:
                 # "zip codes 33601 33602 and 33603" -> List check
                 zips = re.findall(r"\b\d{5}\b", prompt)
                 if zips:
                     return lambda v: v.validate_location_field("delivery", "zipcode", zips)

        if "state" in field_tested:
             # Extract state name? Simplification: verify state field is valid string
             # "destinations in Louisiana Mississippi and Alabama"
             # Hard to regex all state names reliably without a list, but we can try simple extraction if prompt mentions specific states.
             pass 

        # --- Fallback: Structural Check ---
        return lambda v: v.validate_structure()

    def run(self):
        if not dataset_creator:
            print("Error: dataset_creator module not found. Please create dataset_creator.py")
            return

        prompts = self.load_prompts()
        passed = 0
        total = 0

        print(f"{'ID':<4} | {'Status':<6} | {'Difficulty':<8} | {'Details'}")
        print("-" * 80)

        for row in prompts:
            prompt_id = row['#']
            prompt_text = row['User Prompt']
            difficulty = row['Difficulty Level']
            field_tested = row['Primary Field Tested']

            total += 1
            
            try:
                # 1. Generate Data
                shipments = dataset_creator.generate_shipments(prompt_text)
                
                # 2. Basic Validation (Structure)
                validator = ShipmentValidator(shipments)
                struct_pass, struct_errs = validator.validate_structure()
                
                if not struct_pass:
                    self.results.append((prompt_id, "FAIL", f"Structure Error: {struct_errs[0]}"))
                    print(f"{prompt_id:<4} | FAIL   | {difficulty:<8} | Structure Error")
                    continue

                # 3. Specific Constraint Validation
                validation_func = self.get_validation_logic(prompt_text, field_tested)
                
                # Verify shipment count first (common to all)
                count_match = re.search(r"(?:Generate|Create) (\d+) shipments", prompt_text, re.IGNORECASE)
                if count_match:
                    expected_count = int(count_match.group(1))
                    if len(shipments) != expected_count:
                        self.results.append((prompt_id, "FAIL", f"Count Mismatch: Expected {expected_count}, got {len(shipments)}"))
                        print(f"{prompt_id:<4} | FAIL   | {difficulty:<8} | Count: Expected {expected_count}, got {len(shipments)}")
                        continue

                # Run specific check
                is_valid, errs = validation_func(validator)
                
                if is_valid:
                    passed += 1
                    self.results.append((prompt_id, "PASS", ""))
                    print(f"{prompt_id:<4} | PASS   | {difficulty:<8} |")
                else:
                    self.results.append((prompt_id, "FAIL", errs[0] if errs else "Unknown Error"))
                    print(f"{prompt_id:<4} | FAIL   | {difficulty:<8} | {errs[0] if errs else 'Unknown'}")

            except Exception as e:
                self.results.append((prompt_id, "ERR", str(e)))
                print(f"{prompt_id:<4} | ERR    | {difficulty:<8} | Exception: {e}")

        print("-" * 80)
        print(f"Total: {total}, Passed: {passed}, Failed: {total - passed}")
        print(f"Success Rate: {(passed/total)*100:.1f}%")

if __name__ == "__main__":
    runner = TestRunner('evaluation/Eval_Set-User_Prompts.csv')
    runner.run()
