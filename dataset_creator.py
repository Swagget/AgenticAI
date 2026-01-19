import re
import random
import sys
import json
import os
from datetime import datetime, timedelta

try:
    import google.generativeai as genai
except ImportError:
    genai = None

def parse_number(text):
    if not text: return 0
    return float(text.replace(',', ''))

def extract_requirements(prompt):
    """
    Parses a natural language prompt and returns a requirements dictionary using ONLY the LLM.
    """
    if genai is None:
        print("Error: 'google-generativeai' library not installed. Please install it.")
        sys.exit(1)

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        print("Error: GEMINI_API_KEY (or GOOGLE_API_KEY) environment variable not set.")
        sys.exit(1)

    genai.configure(api_key=api_key)
    model = genai.GenerativeModel('gemini-2.0-flash')
    
    schema_hint = """
    {
      "num_shipments": int,
      "pickup_location": {
        "city": ["String"], 
        "state": ["String"], 
        "allowed_zips": ["String"]
      },
      "delivery_location": {
        "city": ["String"], 
        "state": ["String"], 
        "allowed_zips": ["String"]
      },
      "equipment_required": ["String"],
      "commodity": ["String"],
      "dates": {
        "start_ready_date": "YYYY-MM-DD", 
        "end_ready_date": "YYYY-MM-DD",
        "start_delivery_deadline": "YYYY-MM-DD",
        "end_delivery_deadline": "YYYY-MM-DD"
      },
      "constraints": {
        "weight_lbs": {"mode": "exact|range|mean|total", "val": number, "min": number, "max": number},
        "volume_cuft": {"mode": "exact|range|mean|total", "val": number, "min": number, "max": number},
        "pallet_count": {"mode": "exact|range|mean|total", "val": number, "min": number, "max": number},
        "case_count": {"mode": "exact|range|mean|total", "val": number, "min": number, "max": number}
      }
    }
    """
    
    llm_prompt = f"""
    You are a logistics requirements extractor.
    Extract the shipment generation requirements from the user's prompt into a JSON object strictly following this schema:
    {schema_hint}
    
    User Prompt: "{prompt}"
    
    Rules:
    - Lists: If the prompt mentions "to destinations in California: San Francisco, Sacramento", put ["San Francisco", "Sacramento"] in delivery_location.city and ["CA"] in state.
    - If a single value is mentioned (e.g. "from Atlanta"), put it in a list ["Atlanta"].
    - If a field is missing, use empty lists [] for arrays.
    - Dates: Infer "start" and "end" ranges. If a specific date is given (e.g. "pickup Feb 20"), start and end are the same. If a window ("Feb 20-22"), map accordingly. Default ready_date to 2026-02-01 if missing.
    - Constraints: Extract quantitative constraints (weights, pallets, etc.) as before.
    - Return ONLY the JSON object.
    """
    
    try:
        response = model.generate_content(llm_prompt, generation_config={"response_mime_type": "application/json"})
        data = json.loads(response.text)
        return data[0]
    except Exception as e:
        print(f"Error: LLM Requirement Extraction Failed: {e}")
        sys.exit(1)

def generate_locations_with_llm(reqs, count):
    """
    Uses Google Gemini to generate realistic location data.
    """
    if genai is None:
        return None

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        return None

    genai.configure(api_key=api_key)
    model = genai.GenerativeModel('gemini-2.0-flash')

    # Serialize lists for the prompt
    p_cities = ", ".join(reqs['pickup_location'].get('city', []))
    p_states = ", ".join(reqs['pickup_location'].get('state', []))
    d_cities = ", ".join(reqs['delivery_location'].get('city', []))
    d_states = ", ".join(reqs['delivery_location'].get('state', []))
    d_zips = ", ".join(reqs['delivery_location'].get('allowed_zips', []))

    prompt = f"""
    Generate {count} realistic shipment location pairs (Pickup and Delivery) based on these constraints:
    Pickup Cities: [{p_cities}]
    Pickup States: [{p_states}]
    Delivery Cities: [{d_cities}]
    Delivery States: [{d_states}]
    Allowed Delivery Zip Codes: [{d_zips}]
    
    Instructions:
    - You must choose valid locations from the provided lists if they are not empty.
    - If a list has multiple options (e.g. multiple destination cities), distribute the shipments randomly among them.
    - Use REAL valid US zip codes for the chosen cities.
    - Output strictly valid JSON.
    
    Output Format:
    [
      {{
        "pickup_location": {{"city": "String", "state": "String", "zipcode": "String"}},
        "delivery_location": {{"city": "String", "state": "String", "zipcode": "String"}}
      }}
    ]
    """
    
    try:
        response = model.generate_content(prompt, generation_config={"response_mime_type": "application/json"})
        return json.loads(response.text)
    except Exception as e:
        return None

def generate_from_requirements(reqs):
    """
    Generates a list of shipments based on the requirements dictionary.
    """
    shipments = []
    num_shipments = reqs.get("num_shipments", 5)
    
    # Try getting realistic locations from LLM
    llm_locations = generate_locations_with_llm(reqs, num_shipments)
    
    for i in range(num_shipments):
        # Locations
        pickup = {}
        delivery = {}
        
        if llm_locations and i < len(llm_locations):
            # Trust LLM output if available
            p_loc = llm_locations[i].get("pickup_location", {})
            d_loc = llm_locations[i].get("delivery_location", {})
            pickup = {
                "city": p_loc.get("city", "Unknown"),
                "state": p_loc.get("state", "Unknown"),
                "zipcode": str(p_loc.get("zipcode", "00000"))
            }
            delivery = {
                "city": d_loc.get("city", "Unknown"),
                "state": d_loc.get("state", "Unknown"),
                "zipcode": str(d_loc.get("zipcode", "00000"))
            }
        else:
            # Fallback: Pick random from lists
            p_cities = reqs["pickup_location"].get("city", [])
            p_states = reqs["pickup_location"].get("state", [])
            d_cities = reqs["delivery_location"].get("city", [])
            d_states = reqs["delivery_location"].get("state", [])
            d_zips = reqs["delivery_location"].get("allowed_zips", [])
            
            pickup = {
                "city": random.choice(p_cities) if p_cities else "Unknown",
                "state": random.choice(p_states) if p_states else "Unknown",
                "zipcode": "00000"
            }
            delivery = {
                "city": random.choice(d_cities) if d_cities else "Unknown",
                "state": random.choice(d_states) if d_states else "Unknown",
                "zipcode": random.choice(d_zips) if d_zips else "00000"
            }

        # Equipment & Commodity
        eq_list = reqs.get("equipment_required", [])
        eq = random.choice(eq_list) if eq_list else "Dry Van"
        
        comm_list = reqs.get("commodity", [])
        comm = random.choice(comm_list) if comm_list else "General Freight"

        # Dates (Simplified Logic: Pick random within range if range exists, else default)
        dates = reqs.get("dates", {})
        ready_str = dates.get("start_ready_date", "2026-02-01") # Simplification: Just taking start
        deadline_str = dates.get("end_delivery_deadline", "2026-02-04")

        s = {
            "order_id": f"ORD-2026-{str(i+1).zfill(3)}",
            "pickup_location": pickup,
            "delivery_location": delivery,
            "equipment_required": eq,
            "commodity": comm,
            "ready_date": ready_str,
            "delivery_deadline": deadline_str
        }
        
        # Apply Constraints
        constraints = reqs.get("constraints", {})
        for field in ["weight_lbs", "volume_cuft", "pallet_count", "case_count"]:
            if field in constraints:
                c = constraints[field]
                mode = c.get("mode")
                val = c.get("val")
                
                if mode == "exact":
                    s[field] = val
                elif mode == "range":
                    s[field] = random.randint(int(c.get("min", 0)), int(c.get("max", 0)))
                elif mode == "mean":
                    s[field] = val
                elif mode == "total":
                    if val:
                        s[field] = val / num_shipments
                    else:
                        s[field] = 0
            else:
                # Defaults
                if field == "weight_lbs": s[field] = random.randint(1000, 45000)
                elif field == "volume_cuft": s[field] = random.randint(100, 3000)
                elif field == "pallet_count": s[field] = random.randint(1, 30)
                elif field == "case_count": s[field] = random.randint(10, 2000)
        
        shipments.append(s)
        
    return shipments

def generate_shipments(prompt):
    """
    Main entry point: text prompt -> shipment list
    """
    reqs = extract_requirements(prompt)
    print("Generating shipments...")
    print(json.dumps(reqs, indent=2))
    return generate_from_requirements(reqs)

if __name__ == "__main__":
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        if arg.endswith(".json"):
            try:
                with open(arg, 'r') as f:
                    reqs = json.load(f)
                data = generate_from_requirements(reqs)
                print(json.dumps(data, indent=2))
            except Exception as e:
                print(f"Error reading requirements file: {e}")
        else:
            data = generate_shipments(arg)
            print(json.dumps(data, indent=2))
    else:
        print("Usage: python dataset_creator.py \"<prompt>\"")