#!/usr/bin/env python3
import os
import sys
import csv
import re
import time
import argparse
from datetime import datetime
from urllib.parse import urlparse
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configuration
PLACES_API_KEY = os.getenv("EXPO_PUBLIC_GOOGLE_PLACES_API_KEY")

# Check for required Places API Key
if not PLACES_API_KEY or "YOUR_" in PLACES_API_KEY or PLACES_API_KEY == "":
    print("❌ ERROR: EXPO_PUBLIC_GOOGLE_PLACES_API_KEY is not configured in .env file.")
    sys.exit(1)

def clean_phone_for_whatsapp(phone):
    """
    Clean the phone number to extract a valid WhatsApp format.
    If it's an Indian mobile number, formats with '91' prefix.
    """
    if not phone:
        return ""
    # Extract only digits
    digits = re.sub(r'\D', '', phone)
    
    # Standard Indian mobile checks:
    # 10 digits starting with 6, 7, 8, 9
    if len(digits) == 10 and digits[0] in '6789':
        return "91" + digits
    # 12 digits starting with 91, and mobile prefix
    elif len(digits) == 12 and digits.startswith("91") and digits[2] in '6789':
        return digits
    # If the user has explicitly formatted with 0 prefix (e.g. 09876543210)
    elif len(digits) == 11 and digits.startswith("0") and digits[1] in '6789':
        return "91" + digits[1:]
        
    # Generic fallback: if it's long enough, return the raw digits
    if len(digits) >= 10:
        return digits
        
    return ""

def search_places(query, limit=20):
    """
    Search Google Places for businesses matching a single query term.
    Handles next_page_token pagination up to the requested limit.
    """
    url = "https://maps.googleapis.com/maps/api/place/textsearch/json"
    params = {
        "query": query,
        "key": PLACES_API_KEY
    }
    
    places = []
    next_page_token = None
    
    while len(places) < limit:
        if next_page_token:
            params = {
                "pagetoken": next_page_token,
                "key": PLACES_API_KEY
            }
            # Google requires a short delay before page token becomes active
            time.sleep(2)
            
        try:
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            if data.get("status") not in ["OK", "ZERO_RESULTS"]:
                print(f"⚠️ Google Places API returned status: {data.get('status')}. Error: {data.get('error_message', 'None')}")
                break
                
            results = data.get("results", [])
            places.extend(results)
            
            next_page_token = data.get("next_page_token")
            if not next_page_token or len(places) >= limit:
                break
        except Exception as e:
            print(f"❌ Error fetching places: {e}")
            break
            
    return places[:limit]

def get_deduplicated_places(industry, city, limit=100):
    """
    Generate multiple search terms, run searches sequentially, 
    and deduplicate results by place_id to bypass the 60-result limit.
    """
    # Create a list of queries to cover more results
    queries = [
        f"{industry} in {city}",
        f"{industry} institute in {city}",
        f"best {industry} in {city}",
        f"{industry} classes in {city}",
        f"{industry} academy in {city}",
        f"top {industry} in {city}",
        f"popular {industry} in {city}",
        f"private {industry} in {city}"
    ]
    
    # If the limit is small, a single search term is sufficient
    if limit <= 20:
        queries = [queries[0]]
        
    seen_ids = set()
    all_places = []
    
    print(f"🕵️ Starting multi-query extraction to reach target limit of {limit} unique leads...")
    
    for query in queries:
        if len(all_places) >= limit:
            break
            
        remaining = limit - len(all_places)
        print(f"🔍 Sub-query search: '{query}' (need {remaining} more)...")
        
        places = search_places(query, limit=min(remaining, 60))
        new_count = 0
        
        for p in places:
            place_id = p.get("place_id")
            if place_id and place_id not in seen_ids:
                seen_ids.add(place_id)
                all_places.append(p)
                new_count += 1
                if len(all_places) >= limit:
                    break
                    
        print(f"➕ Found {len(places)} results ({new_count} unique new leads added). Total so far: {len(all_places)}/{limit}")
        
        # Short pause between search terms
        time.sleep(1)
        
    return all_places

def get_place_details(place_id):
    """
    Fetch detailed business fields using the Place Details API.
    """
    url = "https://maps.googleapis.com/maps/api/place/details/json"
    params = {
        "place_id": place_id,
        "fields": "name,formatted_address,formatted_phone_number,website,rating,user_ratings_total",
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

def normalize_url(url):
    """
    Ensure the URL has a protocol prefix (http/https).
    """
    if not url:
        return ""
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url

def scrape_website(url):
    """
    Scrapes the business website to look for emails and WhatsApp numbers.
    """
    result = {
        "emails": [],
        "whatsapp_number": ""
    }
    
    if not url:
        return result
        
    normalized_url = normalize_url(url)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    
    try:
        response = requests.get(normalized_url, headers=headers, timeout=10, allow_redirects=True)
        if response.status_code >= 400:
            return result
            
        soup = BeautifulSoup(response.text, "html.parser")
        
        # 1. Scrape Emails
        email_regex = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}')
        emails = set(email_regex.findall(response.text))
        
        # Look in mailto links
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if href.startswith("mailto:"):
                email_val = href.replace("mailto:", "").split("?")[0]
                if email_regex.match(email_val):
                    emails.add(email_val)
                    
        # Filter junk email files/assets
        filtered_emails = []
        ignored_ext = ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.woff', '.woff2', '.ttf', '.css', '.js')
        for email in emails:
            email_lower = email.lower()
            if not email_lower.endswith(ignored_ext):
                if not any(x in email_lower for x in ["example.com", "yourdomain.com", "email@email.com", "domain.com"]):
                    filtered_emails.append(email)
                    
        result["emails"] = list(set(filtered_emails))
        
        # 2. Scrape WhatsApp Links
        whatsapp_patterns = [
            r'wa\.me/([0-9]+)',
            r'api\.whatsapp\.com/send\?phone=([0-9]+)',
            r'web\.whatsapp\.com/send\?phone=([0-9]+)',
            r'whatsapp\.com/send\?phone=([0-9]+)'
        ]
        
        whatsapp_num = ""
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            for pattern in whatsapp_patterns:
                match = re.search(pattern, href)
                if match:
                    whatsapp_num = match.group(1)
                    break
            if whatsapp_num:
                break
                
        result["whatsapp_number"] = whatsapp_num
        
    except Exception:
        # Ignore errors and return what we found (empty lists)
        pass
        
    return result

def main():
    parser = argparse.ArgumentParser(description="Google Maps Business Lead Generation & Website Auditor Script")
    parser.add_argument("-i", "--industry", type=str, help="Target Industry (e.g. Dentist, Coachings)")
    parser.add_argument("-c", "--city", type=str, help="Target City (e.g. Patna, Mumbai)")
    parser.add_argument("-l", "--limit", type=str, default="100", help="Max leads (default: 100)")
    
    args = parser.parse_args()
    
    industry = args.industry
    city = args.city
    
    if not industry:
        industry = input("Enter target industry (e.g., Coachings): ").strip()
    if not city:
        city = input("Enter target city (e.g., Patna): ").strip()
        
    try:
        limit = int(args.limit)
    except ValueError:
        limit = 100
        
    if not industry or not city:
        print("❌ Error: Both Industry and City are required to run the script.")
        sys.exit(1)
        
    search_query = f"{industry} in {city}"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    sanitized_query = re.sub(r'[^a-zA-Z0-9]', '_', search_query.lower())
    csv_filename = f"leads_{sanitized_query}_{timestamp}.csv"
    
    print("\n" + "="*60)
    print(f"🚀 Starting Simplified Lead Generation Pipeline")
    print(f"📂 Output File: {csv_filename}")
    print(f"📋 Target: {search_query} | Limit: {limit}")
    print("="*60 + "\n")
    
    # Fetch places with multi-query deduplication
    raw_places = get_deduplicated_places(industry, city, limit=limit)
    
    if not raw_places:
        print("📭 No leads found. Exiting.")
        sys.exit(0)
        
    # Simplified Columns
    headers = [
        "Business Name", 
        "City", 
        "Website", 
        "Phone Number", 
        "Email", 
        "WhatsApp Number", 
        "Rating"
    ]
    
    # Initialize CSV with header
    with open(csv_filename, mode='w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        
    # Process each place
    for idx, place in enumerate(raw_places, 1):
        place_id = place.get("place_id")
        name = place.get("name")
        
        print(f"[{idx}/{len(raw_places)}] Processing: {name}")
        
        # Get details (website & phone are in place details)
        details = get_place_details(place_id)
        
        phone = details.get("formatted_phone_number") or ""
        website = details.get("website") or ""
        rating = details.get("rating") or place.get("rating", "N/A")
        
        # Scrape website if it exists
        emails = []
        whatsapp_number = ""
        
        if website:
            scrap_results = scrape_website(website)
            emails = scrap_results["emails"]
            whatsapp_number = scrap_results["whatsapp_number"]
            
        # WhatsApp fallback check:
        # If no WhatsApp number scraped from website, try to clean and use the business phone number
        if not whatsapp_number and phone:
            whatsapp_number = clean_phone_for_whatsapp(phone)
            
        # Format outputs:
        # Website agr hai to website, nahi hai to "null"
        website_output = website if website else "null"
        email_output = ", ".join(emails) if emails else ""
        whatsapp_output = whatsapp_number if whatsapp_number else ""
        
        # Compile row data
        row = [
            name,
            city.title(),
            website_output,
            phone,
            email_output,
            whatsapp_output,
            rating
        ]
        
        # Append to CSV incrementally
        with open(csv_filename, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(row)
            
        # Short sleep to prevent hitting Places API rate limits
        time.sleep(1)
        
    print("\n" + "="*60)
    print(f"🎉 Pipeline Completed successfully!")
    print(f"📁 All lead data saved to: {csv_filename}")
    print("="*60 + "\n")

if __name__ == "__main__":
    main()
