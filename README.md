# Lead Generator Web App

A personalized web application that finds business leads from Google Maps. Enter a **country, state, city, and business type**, and download a styled Excel file with leads including phone, website, email, WhatsApp, and rating.

## Features

- 🌐 Web form for **Country, State, City, Business Type**
- 🔍 Deep search using multiple query variations + grid-based nearby search
- 📊 Target lead counts: **100 / 250 / 500**
- 📧 Optional website scraping for emails and WhatsApp numbers
- 🚫 Filter: only businesses **without a website** (great for web-dev outreach)
- 📥 Styled Excel export
- ⏳ Live progress tracking with background job processing (local/async mode)
- ⚡ Synchronous mode for serverless deployments like Vercel

## Quick Start (Local)

### 1. Set up API key
Create or edit `.env` in the project root:

```env
EXPO_PUBLIC_GOOGLE_PLACES_API_KEY=your_actual_google_places_api_key
```

> **Never commit `.env` to GitHub.** It is already listed in `.gitignore`.

### 2. Create virtual environment
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Start the web app
```bash
python app.py
```

Open: **http://localhost:5050**

> On macOS, port 5000 is often used by AirPlay Receiver, so the app uses port **5050** by default. You can change it with the `PORT` environment variable.

## Project Structure

```
.
├── app.py                 # Flask web application
├── search_engine.py       # Google Places deep-search logic
├── worker.py              # Background job manager
├── excel_exporter.py      # Styled Excel export
├── api/
│   └── index.py           # Vercel serverless entry point
├── templates/             # Website pages
│   ├── index.html
│   ├── sync_index.html
│   ├── progress.html
│   └── base.html
├── public/static/
│   └── style.css          # App styling (also served by Vercel)
├── downloads/             # Generated Excel files
├── requirements.txt       # Python dependencies
├── vercel.json            # Vercel configuration
├── README.md              # Instructions
├── .env.example           # API key example
└── .gitignore             # Files ignored by Git
```

## Usage

### Async Mode (Local / Render / Railway)

1. Open http://localhost:5050 in your browser.
2. Fill in the form:
   - **Country**: e.g. India, Ethiopia, USA
   - **State**: e.g. Bihar, Maharashtra (optional)
   - **City**: e.g. Patna, Mumbai
   - **Business Type**: e.g. Dentist, Coaching, Hotel, Restaurant
   - **Target Lead Count**: 100 / 250 / 500
3. Click **Generate Leads**.
4. Wait on the progress page. Deep searches can take 5–15 minutes.
5. Click **Download Excel** when ready.

### Sync Mode (Vercel / Serverless)

1. Navigate to `/sync` (e.g. `https://your-app.vercel.app/sync`).
2. Fill in the same form.
3. Click **Generate & Download Excel**.
4. The file downloads directly after the search completes.

> ⚠️ Serverless platforms have execution time limits, so large target counts (250–500) may timeout. Use 50–100 leads on Vercel Hobby/Pro.

## Deployment

### Vercel

1. Push code to GitHub (make sure `.env` is NOT committed).
2. Import the repository in Vercel.
3. In Vercel project settings → Environment Variables, add:
   - `EXPO_PUBLIC_GOOGLE_PLACES_API_KEY` = your key
4. Deploy.
5. Visit `https://your-app.vercel.app/sync` to generate leads.

> **Note:** Vercel does not support long-running background threads. Use the `/sync` endpoint.

### Render / Railway (Recommended for 500 leads)

These platforms support long-running Python processes, so the async mode works perfectly.

1. Push code to GitHub.
2. Create a new Web Service on Render or Railway.
3. Set environment variable:
   - `EXPO_PUBLIC_GOOGLE_PLACES_API_KEY` = your key
4. Build command: `pip install -r requirements.txt`
5. Start command: `python app.py`
6. Use the main page (not `/sync`) for full background progress tracking.

## Important Notes

- Google Places API has a limit of ~60 results per search query. To reach 400–500 leads, the app runs many queries and deduplicates results by place ID.
- Deep searches consume significant Google Places API quota.
- The actual number of leads depends on the city size and business density.
- **Always keep your API key secret.** Use environment variables, never hardcode it.

## Existing Scripts

The original command-line scripts are still available:
- `lead_generator.py`
- `dentist_extractor.py`
- `ethiopia_extractor.py`
- `merge_leads.py`
