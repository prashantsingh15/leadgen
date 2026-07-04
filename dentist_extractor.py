#!/usr/bin/env python3
import os
import sys
import re
import time
import requests
import pandas as pd
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configuration
PLACES_API_KEY = os.getenv("EXPO_PUBLIC_GOOGLE_PLACES_API_KEY")

if not PLACES_API_KEY or "YOUR_" in PLACES_API_KEY or PLACES_API_KEY == "":
    print("❌ ERROR: EXPO_PUBLIC_GOOGLE_PLACES_API_KEY is not configured in .env file.")
    sys.exit(1)

def search_places(query):
    """
    Search Google Places for businesses matching a single query.
    Paginates correctly (omitting query when pagetoken is present).
    """
    url = "https://maps.googleapis.com/maps/api/place/textsearch/json"
    params = {
        "query": query,
        "key": PLACES_API_KEY
    }
    
    places = []
    next_page_token = None
    first_run = True
    
    while first_run or next_page_token:
        first_run = False
        if next_page_token:
            params = {
                "pagetoken": next_page_token,
                "key": PLACES_API_KEY
            }
            # Wait 2 seconds for token to become active
            time.sleep(2.5)
            
        try:
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            if data.get("status") not in ["OK", "ZERO_RESULTS"]:
                print(f"⚠️ Google Places API status: {data.get('status')}. Error: {data.get('error_message', 'None')}")
                break
                
            results = data.get("results", [])
            places.extend(results)
            
            next_page_token = data.get("next_page_token")
        except Exception as e:
            print(f"❌ Error fetching places for query '{query}': {e}")
            break
            
    return places

def get_place_details(place_id):
    """
    Fetch detailed business fields using the Place Details API.
    """
    url = "https://maps.googleapis.com/maps/api/place/details/json"
    params = {
        "place_id": place_id,
        "fields": "name,formatted_address,formatted_phone_number,website,rating",
        "key": PLACES_API_KEY
    }
    
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        if data.get("status") == "OK":
            return data.get("result", {})
    except Exception as e:
        print(f"❌ Error fetching details for place {place_id}: {e}")
    return {}

def extract_dentists_no_website():
    city = "Patna"
    target_count = 100
    
    # Major neighborhoods of Patna to perform hyper-local searches
    patna_areas = [
        "Boring Road",
        "Kankarbagh",
        "Raja Bazar",
        "Patna City",
        "Danapur",
        "Anisabad",
        "Bailey Road",
        "Phulwari Sharif",
        "Rajendra Nagar",
        "Kidwaipuri",
        "Ashiana Nagar",
        "Gola Road",
        "Jagdeo Path",
        "Mahendru",
        "Fraser Road",
        "Shastri Nagar",
        "Patliputra Colony",
        "Digha",
        "Kadamkuan",
        "Gardanibagh"
    ]
    
    print("\n" + "="*60)
    print("🚀 Starting Dental Clinics Lead Extractor (NO-WEBSITE Only)")
    print(f"📍 City: {city} | Target Leads: {target_count}")
    print(f"🏘️ Searching in {len(patna_areas)} Patna sub-areas to bypass Google limits.")
    print("="*60 + "\n")
    
    seen_ids = set()
    raw_places = []
    
    # 1. Search across multiple areas and query types until we have a substantial pool of unique places
    for area in patna_areas:
        # Stop searching if we already have a huge pool (e.g. 350 places) to inspect
        if len(raw_places) >= 350:
            break
            
        queries = [
            f"dentist in {area} {city}",
            f"dental clinic in {area} {city}"
        ]
        
        for query in queries:
            print(f"🔍 Searching: '{query}'...")
            results = search_places(query)
            new_count = 0
            for r in results:
                place_id = r.get("place_id")
                if place_id and place_id not in seen_ids:
                    seen_ids.add(place_id)
                    raw_places.append(r)
                    new_count += 1
            print(f"➕ Added {new_count} unique new places. Total unique pool: {len(raw_places)}")
            time.sleep(1)
            
    print(f"\n✅ Finished search phase. Found {len(raw_places)} unique places.")
    print(f"🔍 Now fetching details and filtering for NO-WEBSITE clinics (Target: {target_count} leads)...")
    
    leads = []
    
    # 2. Fetch details for each place and filter out those WITH websites, stop at target_count
    for idx, place in enumerate(raw_places, 1):
        if len(leads) >= target_count:
            print(f"\n🎉 Successfully reached the target of {target_count} leads without websites!")
            break
            
        place_id = place.get("place_id")
        name = place.get("name")
        
        print(f"[{idx}/{len(raw_places)}] ({len(leads)}/{target_count} saved) Checking: {name}...")
        
        details = get_place_details(place_id)
        website = details.get("website") or ""
        
        # FILTER: Keep only those that DO NOT have a website
        if website:
            print("   ⏭️ Skipped: Has website")
            time.sleep(0.5)
            continue
            
        phone = details.get("formatted_phone_number") or ""
        address = details.get("formatted_address") or place.get("formatted_address", "")
        rating = details.get("rating") or place.get("rating", "N/A")
        
        leads.append({
            "Business Name": name,
            "City": city.title(),
            "Website": "Null",
            "Phone Number": phone,
            "Address": address,
            "Rating": rating
        })
        
        print(f"   ✅ Saved! (Phone: {phone})")
        time.sleep(0.5)
        
    print(f"\n📂 Extracted {len(leads)} dentists without websites. Writing to Excel...")
    
    if not leads:
        print("📭 No leads match the filter criteria. Excel file not created.")
        return
        
    # 3. Export to Excel with custom styling
    df = pd.DataFrame(leads)
    output_xlsx = "dentists_no_website_patna.xlsx"
    
    with pd.ExcelWriter(output_xlsx, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name="Patna Dentists No Website")
        
        # Access openpyxl elements
        workbook = writer.book
        worksheet = writer.sheets["Patna Dentists No Website"]
        
        from openpyxl.styles import Font, Alignment, PatternFill
        from openpyxl.utils import get_column_letter
        
        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid") # Dark blue fill
        header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        
        # Style headers
        for col_idx in range(1, len(df.columns) + 1):
            cell = worksheet.cell(row=1, column=col_idx)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align
            
        # Style body rows
        body_font = Font(name="Calibri", size=11)
        left_align = Alignment(horizontal="left", vertical="center")
        center_align = Alignment(horizontal="center", vertical="center")
        
        for row in range(2, len(df) + 2):
            for col in range(1, len(df.columns) + 1):
                cell = worksheet.cell(row=row, column=col)
                cell.font = body_font
                if df.columns[col - 1] in ["Rating", "Website"]:
                    cell.alignment = center_align
                else:
                    cell.alignment = left_align
                    
        # Auto-adjust column widths
        for col in worksheet.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                val = str(cell.value or '')
                if len(val) > max_len:
                    max_len = len(val)
            worksheet.column_dimensions[col_letter].width = max(max_len + 3, 12)
            
    print("\n" + "="*50)
    print("🎉 Excel generation complete!")
    print(f"📂 Output Saved: {output_xlsx}")
    print(f"📋 Total Leads without website: {len(leads)}")
    print("="*50 + "\n")

if __name__ == "__main__":
    extract_dentists_no_website()
