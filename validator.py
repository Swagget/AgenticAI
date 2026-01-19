import json
from datetime import datetime, timedelta
from collections import defaultdict
import statistics
import math

class ShipmentValidator:
    """
    Validates a list of shipment dictionaries against various constraints.
    """
    def __init__(self, shipments):
        self.shipments = shipments

    def _get_field(self, shipment, field_path):
        """Helper to retrieve nested fields using dot notation."""
        keys = field_path.split('.')
        val = shipment
        for k in keys:
            if isinstance(val, dict) and k in val:
                val = val[k]
            else:
                return None
        return val

    def validate_structure(self):
        """
        Validates that all shipments have the required fields and structure.
        """
        required_fields = {
            "order_id": str,
            "weight_lbs": (int, float),
            "equipment_required": str,
            "commodity": str,
            "ready_date": str,
            "delivery_deadline": str,
            "pickup_location": dict,
            "delivery_location": dict
        }
        location_fields = {
            "city": str,
            "state": str,
            "zipcode": (str, int) # Zip can be string or int in JSON
        }
        
        errors = []
        for i, s in enumerate(self.shipments):
            # Check top level
            for field, type_check in required_fields.items():
                if field not in s:
                    errors.append(f"Shipment {i} missing required field: {field}")
                elif not isinstance(s[field], type_check):
                    errors.append(f"Shipment {i} field {field} has wrong type. Expected {type_check}, got {type(s[field])}")

            # Check nested locations if they exist
            for loc_type in ["pickup_location", "delivery_location"]:
                if loc_type in s and isinstance(s[loc_type], dict):
                    for field, type_check in location_fields.items():
                        if field not in s[loc_type]:
                            errors.append(f"Shipment {i} {loc_type} missing required field: {field}")
                        elif not isinstance(s[loc_type][field], type_check):
                             errors.append(f"Shipment {i} {loc_type}.{field} has wrong type")
        
        return len(errors) == 0, errors

    # --- Quantity Checks (Weight, Volume, Pallets, Cases) ---

    def validate_range(self, field, min_val, max_val):
        """Checks if a field value is within [min_val, max_val] for all shipments."""
        errors = []
        for i, s in enumerate(self.shipments):
            val = self._get_field(s, field)
            if val is None or not (min_val <= val <= max_val):
                errors.append(f"Shipment {i} {field} {val} out of range [{min_val}, {max_val}]")
        return len(errors) == 0, errors

    def validate_exact_value(self, field, target_value):
        """Checks if a field equals target_value for all shipments."""
        errors = []
        for i, s in enumerate(self.shipments):
            val = self._get_field(s, field)
            if val != target_value:
                errors.append(f"Shipment {i} {field} {val} != {target_value}")
        return len(errors) == 0, errors

    def validate_aggregate_sum(self, field, target_sum=None, min_sum=None, max_sum=None):
        """Checks if the sum of a field across all shipments meets criteria."""
        total = sum(self._get_field(s, field) or 0 for s in self.shipments)
        if target_sum is not None and total != target_sum:
            return False, [f"Total {field} {total} != {target_sum}"]
        if min_sum is not None and total < min_sum:
            return False, [f"Total {field} {total} < {min_sum}"]
        if max_sum is not None and total > max_sum:
            return False, [f"Total {field} {total} > {max_sum}"]
        return True, []

    def validate_mean(self, field, target_mean, tolerance=0):
        """Checks if the mean of a field is within tolerance of target."""
        values = [self._get_field(s, field) or 0 for s in self.shipments]
        if not values:
            return False, ["No values to average"]
        mean_val = statistics.mean(values)
        if abs(mean_val - target_mean) > tolerance:
            return False, [f"Mean {field} {mean_val} not within {tolerance} of {target_mean}"]
        return True, []

    def validate_std_dev(self, field, target_std, tolerance=0.1):
        """Checks if standard deviation is close to target."""
        values = [self._get_field(s, field) or 0 for s in self.shipments]
        if len(values) < 2:
            return False, ["Not enough values for std dev"]
        stdev = statistics.stdev(values)
        if abs(stdev - target_std) > tolerance:
            return False, [f"StdDev {field} {stdev} not within {tolerance} of {target_std}"]
        return True, []

    def validate_unique_values(self, field):
        """Checks if all values for a field are unique."""
        values = [self._get_field(s, field) for s in self.shipments]
        if len(values) != len(set(values)):
            return False, [f"Duplicate values found for {field}"]
        return True, []

    # --- Location Checks ---

    def validate_location_field(self, location_type, field, allowed_values):
        """
        Checks if a location field (e.g. delivery_location.state) is in allowed_values.
        location_type: 'pickup' or 'delivery'
        field: 'city', 'state', 'zipcode'
        allowed_values: list of strings
        """
        errors = []
        path = f"{location_type}_location.{field}"
        allowed_set = set(str(v).lower() for v in allowed_values)
        
        for i, s in enumerate(self.shipments):
            val = str(self._get_field(s, path)).lower()
            if val not in allowed_set:
                errors.append(f"Shipment {i} {path} '{val}' not in allowed values")
        return len(errors) == 0, errors

    def validate_zip_range(self, location_type, min_zip, max_zip):
        """Checks if zip code is within numerical range."""
        errors = []
        path = f"{location_type}_location.zipcode"
        for i, s in enumerate(self.shipments):
            val = self._get_field(s, path)
            if val is None:
                errors.append(f"Shipment {i} missing zip code")
                continue
            try:
                # Ensure val is string
                val_str = str(val)
                zip_num = int(val_str.split('-')[0]) # Handle 5-4 formats if simple
                if not (min_zip <= zip_num <= max_zip):
                    errors.append(f"Shipment {i} zip {zip_num} out of range")
            except (ValueError, AttributeError):
                errors.append(f"Shipment {i} invalid zip format: {val}")
        return len(errors) == 0, errors

    # --- Date/Time Checks ---

    def validate_date_range(self, date_field, min_date_str, max_date_str):
        """Checks if date field is between min and max dates (ISO format YYYY-MM-DD)."""
        errors = []
        try:
            min_d = datetime.fromisoformat(min_date_str)
            max_d = datetime.fromisoformat(max_date_str)
        except ValueError:
            return False, ["Invalid date format in constraints"]

        for i, s in enumerate(self.shipments):
            val_str = self._get_field(s, date_field)
            if not val_str:
                errors.append(f"Shipment {i} missing {date_field}")
                continue
            try:
                # Handle simplified dates or iso
                val_d = datetime.fromisoformat(val_str.replace("Z", "+00:00"))
                # Compare dates only if inputs were dates, or datetimes if inputs had time
                if not (min_d <= val_d <= max_d):
                    errors.append(f"Shipment {i} {date_field} {val_str} not in range")
            except ValueError:
                errors.append(f"Shipment {i} invalid date format: {val_str}")
        return len(errors) == 0, errors

    # --- Complex Checks ---
    
    def validate_distribution(self, field, distribution_dict):
        """
        Checks if the split of values matches the distribution_dict (e.g., {"A": 0.4, "B": 0.6}).
        """
        total = len(self.shipments)
        counts = defaultdict(int)
        for s in self.shipments:
            counts[self._get_field(s, field)] += 1
        
        errors = []
        for key, expected_ratio in distribution_dict.items():
            actual_count = counts.get(key, 0)
            expected_count = total * expected_ratio
            # Allow slight variance due to integer rounding
            if abs(actual_count - expected_count) > 1: 
                errors.append(f"Distribution for {key}: expected ~{expected_count}, got {actual_count}")
        return len(errors) == 0, errors

    def validate_non_overlapping_windows(self, start_field, end_field):
        """
        Checks that time windows for all shipments do not overlap.
        Assumes fields are ISO datetime strings.
        """
        intervals = []
        for i, s in enumerate(self.shipments):
            start = self._get_field(s, start_field)
            end = self._get_field(s, end_field)
            if start and end:
                try:
                    intervals.append((datetime.fromisoformat(start), datetime.fromisoformat(end)))
                except ValueError:
                    return False, [f"Invalid date format in shipment {i}"]
        
        intervals.sort()
        for i in range(len(intervals) - 1):
            if intervals[i][1] > intervals[i+1][0]:
                return False, [f"Overlap detected between window ending {intervals[i][1]} and starting {intervals[i+1][0]}"]
        return True, []

    def validate_arithmetic_sequence(self, field):
        """
        Checks if the sorted values of a field form an arithmetic sequence.
        """
        values = sorted([self._get_field(s, field) for s in self.shipments if self._get_field(s, field) is not None])
        if len(values) < 2:
            return True, []
        
        diff = values[1] - values[0]
        for i in range(1, len(values) - 1):
            if abs((values[i+1] - values[i]) - diff) > 1e-9: # Float tolerance
                return False, [f"Values do not form arithmetic sequence. Diffs: {values[i+1]-values[i]} vs {diff}"]
        return True, []

    def validate_pattern(self, field, expected_sequence):
        """
        Checks if the values of a field match a specific sequence pattern (repeating if necessary).
        expected_sequence: list of values
        """
        errors = []
        seq_len = len(expected_sequence)
        for i, s in enumerate(self.shipments):
            val = self._get_field(s, field)
            expected = expected_sequence[i % seq_len]
            if val != expected:
                errors.append(f"Shipment {i} {field} {val} != expected {expected}")
        return len(errors) == 0, errors

    def validate_realistic_locations(self):
        """
        Checks that locations are not 'Unknown' and zipcodes are not '00000'.
        """
        errors = []
        for i, s in enumerate(self.shipments):
            for loc_type in ["pickup_location", "delivery_location"]:
                if loc_type in s:
                    loc = s[loc_type]
                    # Check City/State
                    for field in ["city", "state"]:
                        val = loc.get(field, "")
                        if str(val).lower() == "unknown":
                            errors.append(f"Shipment {i} {loc_type}.{field} is 'Unknown'")
                    
                    # Check Zip
                    zip_code = str(loc.get("zipcode", ""))
                    if zip_code == "00000":
                        errors.append(f"Shipment {i} {loc_type}.zipcode is '00000'")
        
        return len(errors) == 0, errors

if __name__ == "__main__":
    # Example Usage
    import sys
    
    # Load example data (optional, just for testing if run directly)
    try:
        with open('orders.json', 'r') as f:
            data = json.load(f)
            
        validator = ShipmentValidator(data)
        
        # Example 1: Check if all weights are > 1000
        pass_check, errs = validator.validate_range('weight_lbs', 1000, 50000)
        print(f"Weight Range Check: {'PASS' if pass_check else 'FAIL'}")
        if not pass_check:
            print(errs[:3]) # Print first few errors

        # Example 2: Check total weight > 100000
        pass_check, errs = validator.validate_aggregate_sum('weight_lbs', min_sum=100000)
        print(f"Total Weight Check: {'PASS' if pass_check else 'FAIL'}")

        # Example 3: Check realistic locations
        pass_check, errs = validator.validate_realistic_locations()
        print(f"Realistic Location Check: {'PASS' if pass_check else 'FAIL'}")
        if not pass_check:
            print(errs[:3])

    except FileNotFoundError:
        print("orders.json not found for testing.")

