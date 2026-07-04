#!/usr/bin/env python3
"""
Lead Search Engine
==================
Reusable module that performs deep lead searches using the Google Places API.
Supports text-search variations and grid-based nearby searches to maximize
unique results beyond the default 60-result API limit.
"""

import os
import re
import time
import math
import requests
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv()

PLACES_API_KEY = os.getenv("EXPO_PUBLIC_GOOGLE_PLACES_API_KEY")


def validate_api_key():
    if not PLACES_API_KEY or "YOUR_" in PLACES_API_KEY or PLACES_API_KEY == "":
        raise RuntimeError("EXPO_PUBLIC_GOOGLE_PLACES_API_KEY is not configured in .env file.")


def _clean_phone_for_whatsapp(phone, country_code_hint="91"):
    """
    Clean the phone number to extract a valid WhatsApp format.
    Uses country_code_hint as the default prefix when no clear country code is found.
    """
    if not phone:
        return ""
    digits = re.sub(r'\D', '', phone)

    # Indian mobile
    if len(digits) == 10 and digits[0] in '6789':
        return "91" + digits
    if len(digits) == 12 and digits.startswith("91") and digits[2] in '6789':
        return digits
    if len(digits) == 11 and digits.startswith("0") and digits[1] in '6789':
        return "91" + digits[1:]

    # Ethiopian mobile
    if digits.startswith("251"):
        return digits
    if digits.startswith("0") and len(digits) == 10:
        return "251" + digits[1:]
    if len(digits) == 9 and digits[0] in "93":
        return "251" + digits

    # Generic: if number already looks like it has a country code
    if len(digits) >= 10 and (digits.startswith("1") or len(digits) >= 11):
        return digits

    # Fallback: prepend hint
    if len(digits) >= 7:
        return country_code_hint + digits

    return digits


def geocode_location(city, state, country):
    """
    Geocode a location string using Google Geocoding API.
    Returns (lat, lng, formatted_address) or (None, None, None).
    """
    parts = [p for p in [city, state, country] if p]
    address = ", ".join(parts)
    url = "https://maps.googleapis.com/maps/api/geocode/json"
    params = {"address": address, "key": PLACES_API_KEY}

    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        if data.get("status") == "OK" and data.get("results"):
            result = data["results"][0]
            loc = result["geometry"]["location"]
            return loc["lat"], loc["lng"], result.get("formatted_address", address)
    except Exception as e:
        print(f"⚠️ Geocoding error: {e}")

    # Fallback: try without state
    if state:
        return geocode_location(city, None, country)

    return None, None, None


def _paginate_places_search(base_params, max_results=60, progress_callback=None, endpoint="textsearch"):
    """
    Internal helper. Calls the Google Places endpoint with pagination.
    endpoint should be "textsearch" or "nearbysearch".
    """
    url = f"https://maps.googleapis.com/maps/api/place/{endpoint}/json"

    places = []
    next_page_token = None
    first_run = True

    while first_run or next_page_token:
        first_run = False
        if next_page_token:
            params = {
                "pagetoken": next_page_token,
                "key": PLACES_API_KEY,
            }
            time.sleep(2.0)  # token activation delay
        else:
            params = dict(base_params)

        try:
            response = requests.get(url, params=params, timeout=15)
            response.raise_for_status()
            data = response.json()

            status = data.get("status")
            if status not in ["OK", "ZERO_RESULTS"]:
                # Pagetoken requests sometimes fail silently for certain API keys/projects.
                # Only warn on the first request; ignore pagination errors to reduce noise.
                if not next_page_token:
                    print(f"⚠️ Places API status: {status}. Error: {data.get('error_message', 'None')}")
                break

            results = data.get("results", [])
            places.extend(results)

            if progress_callback:
                progress_callback(found_so_far=len(places))

            next_page_token = data.get("next_page_token")
            if not next_page_token or len(places) >= max_results:
                break

        except Exception as e:
            print(f"❌ Error fetching places: {e}")
            break

    return places[:max_results]


def text_search_places(query, max_results=60, progress_callback=None):
    """Run a single Google Places Text Search query with pagination."""
    params = {"query": query, "key": PLACES_API_KEY}
    return _paginate_places_search(params, max_results=max_results, progress_callback=progress_callback, endpoint="textsearch")


def nearby_search_places(lat, lng, keyword, radius=5000, max_results=60, progress_callback=None):
    """Run a Google Places Nearby Search around a lat/lng point."""
    params = {
        "location": f"{lat},{lng}",
        "radius": radius,
        "keyword": keyword,
        "key": PLACES_API_KEY,
    }
    return _paginate_places_search(params, max_results=max_results, progress_callback=progress_callback, endpoint="nearbysearch")


def get_place_details(place_id):
    """Fetch detailed business fields using the Place Details API."""
    url = "https://maps.googleapis.com/maps/api/place/details/json"
    params = {
        "place_id": place_id,
        "fields": "name,formatted_address,formatted_phone_number,website,rating,address_component",
        "key": PLACES_API_KEY,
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


def _normalize_url(url):
    if not url:
        return ""
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


def scrape_website(url):
    """Scrape a business website for emails and WhatsApp numbers."""
    result = {"emails": [], "whatsapp_number": ""}
    if not url:
        return result

    normalized_url = _normalize_url(url)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }

    try:
        response = requests.get(normalized_url, headers=headers, timeout=10, allow_redirects=True)
        if response.status_code >= 400:
            return result

        soup = BeautifulSoup(response.text, "html.parser")

        # Emails
        email_regex = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}')
        emails = set(email_regex.findall(response.text))

        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if href.startswith("mailto:"):
                email_val = href.replace("mailto:", "").split("?")[0]
                if email_regex.match(email_val):
                    emails.add(email_val)

        ignored_ext = ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.woff', '.woff2', '.ttf', '.css', '.js')
        filtered_emails = []
        for email in emails:
            email_lower = email.lower()
            if not email_lower.endswith(ignored_ext):
                if not any(x in email_lower for x in ["example.com", "yourdomain.com", "email@email.com", "domain.com"]):
                    filtered_emails.append(email)

        result["emails"] = list(set(filtered_emails))

        # WhatsApp
        whatsapp_patterns = [
            r'wa\.me/([0-9]+)',
            r'api\.whatsapp\.com/send\?phone=([0-9]+)',
            r'web\.whatsapp\.com/send\?phone=([0-9]+)',
            r'whatsapp\.com/send\?phone=([0-9]+)',
        ]
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            for pattern in whatsapp_patterns:
                match = re.search(pattern, href)
                if match:
                    result["whatsapp_number"] = match.group(1)
                    break
            if result["whatsapp_number"]:
                break

    except Exception:
        pass

    return result


def _build_query_variations(business_type, city, state, country):
    """Create a diverse list of text-search queries to maximize coverage."""
    location_parts = [p for p in [city, state, country] if p]
    full_location = ", ".join(location_parts)

    prefixes = ["", "best ", "top ", "popular ", "private ", "leading ", "professional "]
    suffixes = ["", f" in {city}", f" near {city}", f" in {full_location}"]

    queries = set()
    for prefix in prefixes:
        for suffix in suffixes:
            queries.add(f"{prefix}{business_type}{suffix}".strip())

    # Add some plural / synonym hints if business_type is singular-ish
    if not business_type.endswith("s"):
        for prefix in ["", "best ", "top "]:
            queries.add(f"{prefix}{business_type}s in {full_location}")

    # Add 'services/classes/clinics' suffixes for common categories
    service_suffixes = ["services", "clinics", "center", "centre", "classes", "institute"]
    for sfx in service_suffixes:
        queries.add(f"{business_type} {sfx} in {full_location}")

    return list(queries)


def _build_grid_points(lat, lng, radius_km=10, points_per_ring=6, rings=2):
    """
    Build a hexagonal-ish grid of lat/lng points around a center.
    Useful for nearby-search coverage beyond a single radius.
    """
    points = [(lat, lng)]
    # Approximate degrees per km
    lat_deg_per_km = 1 / 111.0
    lng_deg_per_km = 1 / (111.32 * math.cos(math.radians(lat)))

    for ring in range(1, rings + 1):
        ring_radius_km = radius_km * ring / rings
        for i in range(points_per_ring * ring):
            angle = 2 * math.pi * i / (points_per_ring * ring)
            d_lat = ring_radius_km * math.cos(angle) * lat_deg_per_km
            d_lng = ring_radius_km * math.sin(angle) * lng_deg_per_km
            points.append((lat + d_lat, lng + d_lng))

    return points


def deep_search(business_type, city, state, country, target_count=100,
                enable_website_scrape=True, require_no_website=False, progress_callback=None):
    """
    Perform a deep lead search.

    Args:
        require_no_website: If True, only return businesses that do NOT have a website.

    progress_callback(dict) receives updates:
        {
            "stage": "searching_text" | "searching_nearby" | "fetching_details" | "scraping" | "done",
            "message": "human readable status",
            "queries_total": int,
            "queries_done": int,
            "places_found": int,
            "details_done": int,
            "details_total": int,
            "leads_ready": int
        }
    """
    validate_api_key()

    if progress_callback:
        progress_callback({
            "stage": "geocoding",
            "message": f"Locating {city}, {country}...",
            "queries_total": 0, "queries_done": 0,
            "places_found": 0, "details_done": 0,
            "details_total": 0, "leads_ready": 0
        })

    lat, lng, formatted_address = geocode_location(city, state, country)

    if progress_callback:
        progress_callback({
            "stage": "searching_text",
            "message": f"Found location: {formatted_address or city}. Searching text queries...",
            "queries_total": 0, "queries_done": 0,
            "places_found": 0, "details_done": 0,
            "details_total": 0, "leads_ready": 0
        })

    text_queries = _build_query_variations(business_type, city, state, country)

    # Limit queries so the search doesn't run forever for small targets
    if target_count <= 100:
        text_queries = text_queries[:12]
    elif target_count <= 250:
        text_queries = text_queries[:24]

    seen_ids = set()
    raw_places = []

    def add_places(places):
        nonlocal raw_places
        for p in places:
            pid = p.get("place_id")
            if pid and pid not in seen_ids:
                seen_ids.add(pid)
                raw_places.append(p)

    # When filtering out websites, collect a larger pool because many results will be dropped.
    collection_multiplier = 4 if require_no_website else 2

    # Phase 1: Text searches
    queries_total = len(text_queries)
    for idx, query in enumerate(text_queries, 1):
        if len(raw_places) >= target_count * collection_multiplier:
            break

        if progress_callback:
            progress_callback({
                "stage": "searching_text",
                "message": f"Text query {idx}/{queries_total}: '{query}'",
                "queries_total": queries_total,
                "queries_done": idx,
                "places_found": len(raw_places),
                "details_done": 0,
                "details_total": 0,
                "leads_ready": 0
            })

        places = text_search_places(query, max_results=60)
        add_places(places)
        time.sleep(0.5)

    # Phase 2: Nearby grid searches (only if we still need more)
    grid_points = []
    if lat is not None and lng is not None and len(raw_places) < target_count * collection_multiplier:
        grid_points = _build_grid_points(lat, lng, radius_km=8, points_per_ring=6, rings=2)
        if progress_callback:
            progress_callback({
                "stage": "searching_nearby",
                "message": f"Running nearby searches at {len(grid_points)} grid points...",
                "queries_total": queries_total + len(grid_points),
                "queries_done": queries_total,
                "places_found": len(raw_places),
                "details_done": 0,
                "details_total": 0,
                "leads_ready": 0
            })

        for idx, (glat, glng) in enumerate(grid_points, 1):
            if len(raw_places) >= target_count * collection_multiplier:
                break
            places = nearby_search_places(glat, glng, keyword=business_type, radius=3500, max_results=60)
            add_places(places)

            if progress_callback:
                progress_callback({
                    "stage": "searching_nearby",
                    "message": f"Nearby grid {idx}/{len(grid_points)}: {len(raw_places)} unique places found",
                    "queries_total": queries_total + len(grid_points),
                    "queries_done": queries_total + idx,
                    "places_found": len(raw_places),
                    "details_done": 0,
                    "details_total": 0,
                    "leads_ready": 0
                })
            time.sleep(0.5)

    # Phase 3: Fetch details for each place
    details_total = len(raw_places)
    leads = []
    skipped_website_count = 0

    if progress_callback:
        progress_callback({
            "stage": "fetching_details",
            "message": f"Fetching details for {details_total} places...",
            "queries_total": queries_total + len(grid_points) if lat else queries_total,
            "queries_done": queries_total + len(grid_points) if lat else queries_total,
            "places_found": len(raw_places),
            "details_done": 0,
            "details_total": details_total,
            "leads_ready": 0
        })

    for idx, place in enumerate(raw_places, 1):
        # Stop early only if we have enough leads AND we are not filtering websites.
        # When filtering, keep checking all collected places to maximize results.
        if not require_no_website and len(leads) >= target_count:
            break

        place_id = place.get("place_id")
        name = place.get("name", "")

        details = get_place_details(place_id)
        phone = details.get("formatted_phone_number") or ""
        website = details.get("website") or ""
        address = details.get("formatted_address") or place.get("formatted_address", "")
        rating = details.get("rating") or place.get("rating", "")

        # FILTER: skip businesses that have a website if requested
        if require_no_website and website:
            skipped_website_count += 1
            if progress_callback:
                progress_callback({
                    "stage": "fetching_details",
                    "message": f"Skipped (has website): {name}",
                    "queries_total": queries_total + len(grid_points) if lat else queries_total,
                    "queries_done": queries_total + len(grid_points) if lat else queries_total,
                    "places_found": len(raw_places),
                    "details_done": idx,
                    "details_total": details_total,
                    "leads_ready": len(leads)
                })
            continue

        emails = []
        whatsapp_number = ""

        if enable_website_scrape and website:
            scrap_results = scrape_website(website)
            emails = scrap_results["emails"]
            whatsapp_number = scrap_results["whatsapp_number"]

        if not whatsapp_number and phone:
            whatsapp_number = _clean_phone_for_whatsapp(phone)

        leads.append({
            "Business Name": name,
            "City": city.title() if city else "",
            "State": state.title() if state else "",
            "Country": country.title() if country else "",
            "Address": address,
            "Phone Number": phone,
            "Website": website if website else "null",
            "Email": ", ".join(emails) if emails else "",
            "WhatsApp Number": whatsapp_number,
            "Rating": rating if rating else "",
        })

        # When filtering websites, stop once we reach the target
        if require_no_website and len(leads) >= target_count:
            if progress_callback:
                progress_callback({
                    "stage": "fetching_details",
                    "message": f"Fetched details: {len(leads)}/{target_count} no-website leads ready",
                    "queries_total": queries_total + len(grid_points) if lat else queries_total,
                    "queries_done": queries_total + len(grid_points) if lat else queries_total,
                    "places_found": len(raw_places),
                    "details_done": idx,
                    "details_total": details_total,
                    "leads_ready": len(leads)
                })
            break

        if progress_callback:
            progress_callback({
                "stage": "fetching_details",
                "message": f"Fetched details: {len(leads)}/{details_total} leads ready",
                "queries_total": queries_total + len(grid_points) if lat else queries_total,
                "queries_done": queries_total + len(grid_points) if lat else queries_total,
                "places_found": len(raw_places),
                "details_done": idx,
                "details_total": details_total,
                "leads_ready": len(leads)
            })

        time.sleep(0.25)

    if progress_callback:
        progress_callback({
            "stage": "done",
            "message": f"Done! Found {len(leads)} leads.",
            "queries_total": queries_total + len(grid_points) if lat else queries_total,
            "queries_done": queries_total + len(grid_points) if lat else queries_total,
            "places_found": len(raw_places),
            "details_done": len(leads),
            "details_total": details_total,
            "leads_ready": len(leads)
        })

    return leads


if __name__ == "__main__":
    # Quick local test
    validate_api_key()
    results = deep_search("dentist", "Patna", "Bihar", "India", target_count=10,
                          enable_website_scrape=False,
                          progress_callback=lambda x: print(x))
    print(f"\nTotal leads: {len(results)}")
    for r in results[:3]:
        print(r)
