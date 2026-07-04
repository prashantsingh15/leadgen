#!/usr/bin/env python3
import os
import sys
import re
import time
import urllib.parse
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

def format_ethiopian_phone(phone):
    """
    Clean the phone number and format it for international WhatsApp dialing (prefix 251 for Ethiopia).
    """
    if not phone:
        return ""
    # Extract only digits
    digits = re.sub(r'\D', '', phone)
    
    # If the digits already start with 251
    if digits.startswith("251"):
        return digits
    # If it starts with 0 (e.g. 0911234567 or 0331234567), strip 0 and prepend 251
    if digits.startswith("0"):
        return "251" + digits[1:]
    # If it is a 9-digit mobile number starting with 9 or 3 (e.g. 911234567), prepend 251
    if len(digits) == 9 and digits[0] in "93":
        return "251" + digits
        
    return digits

def search_places(query):
    """
    Search Google Places for businesses matching a query.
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

def search_email_for_business(name, city):
    """
    Search DuckDuckGo search HTML for the business email contact.
    """
    query = f'"{name}" {city} Ethiopia email contact'
    url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote_plus(query)}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    }
    try:
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            email_regex = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}')
            emails = set(email_regex.findall(response.text))
            
            # Filter junk/assets
            filtered = []
            ignored_ext = ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.woff', '.woff2', '.ttf', '.css', '.js')
            for email in emails:
                email_lower = email.lower()
                if not email_lower.endswith(ignored_ext):
                    if not any(x in email_lower for x in ["example.com", "yourdomain.com", "email@email.com", "domain.com", "bootstrap", "jquery", "w3.org", "w3c"]):
                        filtered.append(email)
            if filtered:
                return ", ".join(list(set(filtered)))
    except Exception as e:
        print(f"      ⚠️ Web search for email failed: {e}")
    return ""

def extract_ethiopia_leads():
    targets = [
        {"query": "hotels in Lalibela, Ethiopia", "city": "Lalibela"},
        {"query": "guesthouses in Gondar, Ethiopia", "city": "Gondar"}
    ]
    
    print("\n" + "="*60)
    print("🚀 Starting Ethiopia Hotel & Guesthouse Lead Extractor")
    print("="*60 + "\n")
    
    seen_ids = set()
    raw_places = []
    
    # 1. Search Google Places for Lalibela hotels and Gondar guesthouses
    for target in targets:
        query = target["query"]
        city = target["city"]
        print(f"🔍 Searching Google Places for: '{query}'...")
        results = search_places(query)
        new_count = 0
        for r in results:
            place_id = r.get("place_id")
            if place_id and place_id not in seen_ids:
                seen_ids.add(place_id)
                r["target_city"] = city
                raw_places.append(r)
                new_count += 1
        print(f"➕ Found {len(results)} results ({new_count} unique new places). Total unique so far: {len(raw_places)}")
        time.sleep(1)
        
    print(f"\n✅ Search complete. Found {len(raw_places)} unique listings.")
    print("🔍 Fetching details, checking for phone numbers, filtering out listings with websites, and searching for emails...")
    
    leads = []
    
    # 2. Detail and filter
    for idx, place in enumerate(raw_places, 1):
        place_id = place.get("place_id")
        name = place.get("name")
        city = place.get("target_city")
        
        print(f"[{idx}/{len(raw_places)}] Checking: {name} ({city})...")
        
        details = get_place_details(place_id)
        website = details.get("website") or ""
        
        # FILTER 1: Must NOT have a website listed on Google Maps
        if website:
            print("   skip: Has website listed on Google Maps")
            time.sleep(0.5)
            continue
            
        phone = details.get("formatted_phone_number") or ""
        
        # FILTER 2: Must HAVE a phone number
        if not phone:
            print("   skip: No phone number listed")
            time.sleep(0.5)
            continue
            
        rating = details.get("rating") or place.get("rating", "N/A")
        
        # 3. Search the web for email addresses
        print(f"   🔍 Searching web for contact email...")
        email = search_email_for_business(name, city)
        if email:
            print(f"   📧 Found email(s): {email}")
        else:
            print("   ℹ️ No email found in search snippets")
            
        # 4. Generate Pre-filled, Customized WhatsApp outreach link
        # "Lodge" for Gondar guesthouses, "Hotel" for Lalibela hotels
        keyword = "Lodge" if city == "Gondar" else "Hotel"
        
        outreach_msg = f"""Hi,

I did a quick online search for {name} in Ethiopia and found your property — but I noticed three things that may be costing you bookings:

1. No direct booking website (guests have to call or use a 3rd party)
2. Limited photos online for international tourists to see
3. Not appearing in Google search for "{keyword} in {city}"

I build hotel websites that fix all three problems. The result: more direct bookings, no commission to Booking.com, and guests finding you first.

I'd love to show you a free sample page for your {name}— no obligation.

Interested? Just reply "yes" and I'll send it over.

Prashant Singh
WhatsApp: +91-9798883085"""

        wa_phone = format_ethiopian_phone(phone)
        wa_hyperlink = "N/A"
        
        if wa_phone:
            encoded_msg = urllib.parse.quote(outreach_msg)
            wa_link = f"https://wa.me/{wa_phone}?text={encoded_msg}"
            wa_hyperlink = f'=HYPERLINK("{wa_link}", "Send WhatsApp")'
            
        leads.append({
            "Hotel Name": name,
            "City": city,
            "Website": "Null",
            "Phone Number": phone,
            "Email": email if email else "Null",
            "WhatsApp Outreach Link": wa_hyperlink,
            "Rating": rating
        })
        
        time.sleep(1) # Sleep to respect search rate limits
        
    print(f"\n📂 Processed all listings. Found {len(leads)} leads matching criteria. Writing to Excel...")
    
    if not leads:
        print("📭 No leads match the filter criteria (no website + has phone number). Excel file not created.")
        return
        
    # 5. Save to Excel with Custom Styling
    df = pd.DataFrame(leads)
    output_xlsx = "ethiopia_leads.xlsx"
    
    with pd.ExcelWriter(output_xlsx, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name="Ethiopia Leads")
        
        workbook = writer.book
        worksheet = writer.sheets["Ethiopia Leads"]
        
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
        link_font = Font(name="Calibri", size=11, color="0563C1", underline="single") # Blue & underlined
        
        for row in range(2, len(df) + 2):
            for col in range(1, len(df.columns) + 1):
                cell = worksheet.cell(row=row, column=col)
                col_name = df.columns[col - 1]
                
                # Check for hyperlink column
                if col_name == "WhatsApp Outreach Link" and cell.value != "N/A":
                    cell.font = link_font
                    cell.alignment = center_align
                else:
                    cell.font = body_font
                    if col_name in ["Rating", "Website", "WhatsApp Outreach Link"]:
                        cell.alignment = center_align
                    else:
                        cell.alignment = left_align
                    
        # Auto-adjust column widths
        for col in worksheet.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                val = str(cell.value or '')
                # If it's a formula, keep a reasonable default width instead of the huge encoded string
                if val.startswith("="):
                    val = "Send WhatsApp"
                if len(val) > max_len:
                    max_len = len(val)
            worksheet.column_dimensions[col_letter].width = max(max_len + 3, 12)
            
    print("\n" + "="*50)
    print("🎉 Excel generation complete!")
    print(f"📂 Output Saved: {output_xlsx}")
    print(f"📋 Total website-less leads found: {len(leads)}")
    print("="*50 + "\n")

if __name__ == "__main__":
    extract_ethiopia_leads()
