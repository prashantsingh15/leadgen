#!/usr/bin/env python3
"""
Background Worker
=================
Manages lead-generation jobs in background threads and reports progress.
No external task queue (Redis/Celery) is required.

NOTE: Background threads do NOT work reliably on serverless platforms like Vercel.
Use the synchronous endpoint (/search-sync) for Vercel deployments.
"""

import os
import threading
import time
import uuid
from datetime import datetime

from search_engine import deep_search, validate_api_key
from excel_exporter import export_to_excel

# In-memory job store. thread-safe via locks.
_jobs = {}
_jobs_lock = threading.Lock()

# Use /tmp on serverless platforms (Vercel), otherwise use project downloads folder.
# Override with DOWNLOADS_DIR env var if needed.
DEFAULT_DOWNLOADS_DIR = os.getenv("DOWNLOADS_DIR")
if not DEFAULT_DOWNLOADS_DIR:
    if os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        DEFAULT_DOWNLOADS_DIR = "/tmp/leadgen_downloads"
    else:
        DEFAULT_DOWNLOADS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "downloads")


def _ensure_downloads_dir():
    """Lazily create the downloads directory when needed."""
    os.makedirs(DEFAULT_DOWNLOADS_DIR, exist_ok=True)
    return DEFAULT_DOWNLOADS_DIR


def get_downloads_dir():
    return _ensure_downloads_dir()


def get_job(job_id):
    with _jobs_lock:
        return _jobs.get(job_id)


def list_jobs():
    with _jobs_lock:
        return dict(_jobs)


def _update_job(job_id, updates):
    with _jobs_lock:
        if job_id in _jobs:
            _jobs[job_id].update(updates)


def start_job(business_type, city, state, country, target_count,
              enable_website_scrape=True, require_no_website=False):
    """
    Start a new background lead-generation job.
    Returns the job_id immediately.
    """
    try:
        validate_api_key()
    except RuntimeError as e:
        job_id = str(uuid.uuid4())
        with _jobs_lock:
            _jobs[job_id] = {
                "id": job_id,
                "status": "failed",
                "error": str(e),
                "created_at": datetime.now().isoformat(),
                "params": {"business_type": business_type, "city": city, "state": state,
                           "country": country, "target_count": target_count},
                "progress": {},
                "file_path": None,
            }
        return job_id

    job_id = str(uuid.uuid4())
    created_at = datetime.now().isoformat()

    with _jobs_lock:
        _jobs[job_id] = {
            "id": job_id,
            "status": "queued",
            "error": None,
            "created_at": created_at,
            "params": {
                "business_type": business_type,
                "city": city,
                "state": state,
                "country": country,
                "target_count": target_count,
                "enable_website_scrape": enable_website_scrape,
                "require_no_website": require_no_website,
            },
            "progress": {
                "stage": "queued",
                "message": "Job queued...",
                "queries_total": 0,
                "queries_done": 0,
                "places_found": 0,
                "details_done": 0,
                "details_total": 0,
                "leads_ready": 0,
            },
            "file_path": None,
            "file_name": None,
        }

    thread = threading.Thread(
        target=_run_job,
        args=(job_id, business_type, city, state, country, target_count,
              enable_website_scrape, require_no_website),
        daemon=True,
    )
    thread.start()

    return job_id


def _run_job(job_id, business_type, city, state, country, target_count,
             enable_website_scrape, require_no_website):
    _update_job(job_id, {"status": "running"})

    try:
        def progress_callback(progress):
            _update_job(job_id, {"progress": progress})

        leads = deep_search(
            business_type=business_type,
            city=city,
            state=state,
            country=country,
            target_count=target_count,
            enable_website_scrape=enable_website_scrape,
            require_no_website=require_no_website,
            progress_callback=progress_callback,
        )

        if not leads:
            _update_job(job_id, {"status": "failed", "error": "No leads found for the given criteria."})
            return

        downloads_dir = get_downloads_dir()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_business = "".join(c if c.isalnum() else "_" for c in business_type.lower())
        safe_city = "".join(c if c.isalnum() else "_" for c in city.lower())
        file_name = f"leads_{safe_business}_in_{safe_city}_{timestamp}.xlsx"
        file_path = os.path.join(downloads_dir, file_name)

        export_to_excel(leads, file_path)

        # Preserve the last progress values (query counts etc.) and mark done.
        with _jobs_lock:
            last_progress = _jobs.get(job_id, {}).get("progress", {})

        completed_progress = dict(last_progress)
        completed_progress.update({
            "stage": "done",
            "message": f"Completed! {len(leads)} leads saved.",
            "places_found": len(leads),
            "details_done": len(leads),
            "details_total": len(leads),
            "leads_ready": len(leads),
        })

        _update_job(job_id, {
            "status": "completed",
            "file_path": file_path,
            "file_name": file_name,
            "progress": completed_progress,
        })

    except Exception as e:
        _update_job(job_id, {"status": "failed", "error": str(e)})
