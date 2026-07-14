#!/usr/bin/env python3
"""
Vercel Serverless Entry Point
==============================
Vercel's Python runtime looks for a WSGI/ASGI app or a `handler` function.
This file wraps the Flask application so it can be deployed as a serverless function.

IMPORTANT:
- Vercel serverless functions have execution time limits (10s Hobby, 60s Pro, 900s Enterprise).
- Therefore, on Vercel you should use the synchronous search endpoint `/search-sync`.
- The background-job endpoints (`/start`, `/status`) will NOT work reliably on Vercel
  because serverless functions are terminated after the HTTP response is sent.
"""

import os
import sys

# Mark as serverless deployment
os.environ.setdefault("VERCEL", "1")

# Add parent directory to path so we can import app modules
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app

# Expose Flask app for Vercel (WSGI callable)
handler = app
