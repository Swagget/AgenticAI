import os
import json
import random
import datetime
import math
from typing import List, Dict

# Placeholder for the API client. 
# In a real scenario, you would install the library (e.g., pip install google-generativeai) and configure the client.

"""
Exercise: Generate Synthetic Customer Order Data
Goal: Use an LLM API to generate 20 realistic customer orders in JSON format.
Required Format: package.json
Requirements:

Generate 20 orders
Use realistic US cities
Weight: 1,000-20,000 lbs
Equipment: "Dry Van", "Refrigerated", "Flatbed"
Commodity: "General Freight", "Food", "Electronics"
Dates in October 2025
Delivery deadline after ready date

Deliverables:

Python script that calls LLM API
orders.json with 20 orders
README (how to run)
"""
try:
    import google.generativeai as genai
except ImportError:
    genai = None

def generate_dates(year=2025, month=10):
    """Generates a ready date and a delivery deadline in the specified month."""
    start_date = datetime.date(year, month, 1)
    end_date = datetime.date(year, month, 31)
    
    # Random ready date in October
    days_in_month = (end_date - start_date).days
    random_days = random.randint(0, days_in_month)
    ready_date = start_date + datetime.timedelta(days=random_days)
    
    # Delivery deadline 1-5 days after ready date
    delivery_deadline = ready_date + datetime.timedelta(days=random.randint(1, 5))
    
    return ready_date.isoformat(), delivery_deadline.isoformat()

def generate_weight():
    """Generates a weight normally distributed between 1,000 and 20,000 lbs."""
    # Mean centered in the range, std dev to cover most of the range within 3 sigmas
    mean = 10500
    std_dev = 3000
    
    while True:
        weight = random.gauss(mean, std_dev)
        if 1000 <= weight <= 20000:
            return int(weight)

def generate_orders_with_llm(num_orders=20):
    """
    Generates realistic order data (locations, commodities) using an LLM 
    one request at a time and combines it with programmatically generated 
    dates and weights to ensure strict constraints are met.
    """
    
    if genai is None:
        print("Error: 'google-generativeai' library not found. Please install it using 'pip install google-generativeai'.")
        return

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")

    if not api_key:
        print("Error: GEMINI_API_KEY (or GOOGLE_API_KEY) environment variable not set.")
        return

    genai.configure(api_key=api_key)

    # Use the Gemini Pro model
    model = genai.GenerativeModel('gemini-2.0-flash')
    
    final_orders = []
    print(f"Starting generation of {num_orders} orders...")

    for i in range(num_orders):
        prompt = """
        Generate 1 realistic US freight order.
        Provide:
        1. A realistic pickup city, state, and zipcode.
        2. A realistic delivery city, state, and zipcode (different from pickup).
        3. Equipment required: Choose from "Dry Van", "Refrigerated", "Flatbed".
        4. Commodity: Choose from "General Freight", "Food", "Electronics".
        
        Format the output as a valid JSON object (no markdown, just the raw JSON). Strictly follow this schema:
        {
          "pickup_location": {"city": "String", "state": "String", "zipcode": "String"},
          "delivery_location": {"city": "String", "state": "String", "zipcode": "String"},
          "equipment_required": "String",
          "commodity": "String"
        }
        """

        try:
            response = model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    response_mime_type="application/json"
                )
            )
            
            content = response.text
            # Clean up if the model includes markdown formatting despite request (though MIME type helps)
            content = content.replace('```json', '').replace('```', '')
            
            data = json.loads(content)
            
            # Handle potential list wrapping by the model
            item = data
            if isinstance(data, list):
                if len(data) > 0:
                    item = data[0]
                else:
                    print(f"Warning: Empty list received for order {i+1}")
                    continue

            ready_date, delivery_deadline = generate_dates(2025, 10)
            weight = generate_weight()
            
            order = {
                "order_id": f"ORD-2025-{str(i+1).zfill(3)}",
                "pickup_location": item.get("pickup_location"),
                "delivery_location": item.get("delivery_location"),
                "weight_lbs": weight,
                "equipment_required": item.get("equipment_required"),
                "commodity": item.get("commodity"),
                "ready_date": ready_date,
                "delivery_deadline": delivery_deadline
            }
            final_orders.append(order)
            print(f"Generated order {i+1}/{num_orders}")

        except Exception as e:
            print(f"Error generating order {i+1}: {e}")
            # Continue trying to generate the rest

    with open("orders.json", "w") as f:
        json.dump(final_orders, f, indent=2)
    
    print(f"Successfully generated {len(final_orders)} orders in 'orders.json'.")

if __name__ == "__main__":
    generate_orders_with_llm()