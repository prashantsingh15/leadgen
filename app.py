#!/usr/bin/env python3
"""
Lead Generation Web App
=======================
Flask application that accepts country, state, city, and business type,
performs a deep background search, and lets the user download an Excel file.
"""

import os
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_file, redirect, url_for

from worker import start_job, get_job, get_downloads_dir
from search_engine import deep_search, validate_api_key
from excel_exporter import export_to_excel

app = Flask(__name__, static_folder="public/static", static_url_path="/static")
app.secret_key = os.getenv("FLASK_SECRET_KEY", "lead-gen-secret-key-change-me")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/health")
def health():
    """Simple health check endpoint for Vercel."""
    return jsonify({"status": "ok"}), 200


@app.route("/start", methods=["POST"])
def start():
    data = request.form

    business_type = data.get("business_type", "").strip()
    city = data.get("city", "").strip()
    state = data.get("state", "").strip()
    country = data.get("country", "").strip()
    target_count = data.get("target_count", "100").strip()
    enable_website_scrape = data.get("enable_website_scrape") == "on"
    require_no_website = data.get("require_no_website") == "on"

    if not business_type or not city or not country:
        return jsonify({"success": False, "error": "Business Type, City and Country are required."}), 400

    try:
        target_count = int(target_count)
        if target_count < 10:
            target_count = 10
        if target_count > 500:
            target_count = 500
    except ValueError:
        target_count = 100

    job_id = start_job(
        business_type=business_type,
        city=city,
        state=state,
        country=country,
        target_count=target_count,
        enable_website_scrape=enable_website_scrape,
        require_no_website=require_no_website,
    )

    return jsonify({"success": True, "job_id": job_id})


@app.route("/status/<job_id>")
def status(job_id):
    job = get_job(job_id)
    if not job:
        return jsonify({"success": False, "error": "Job not found."}), 404
    return jsonify({"success": True, "job": job})


@app.route("/progress/<job_id>")
def progress_page(job_id):
    job = get_job(job_id)
    if not job:
        return redirect(url_for("index"))
    return render_template("progress.html", job=job)


@app.route("/sync")
def sync_index():
    """Synchronous search page — recommended for Vercel/serverless deployments."""
    return render_template("sync_index.html")


@app.route("/search-sync", methods=["POST"])
def search_sync():
    """
    Synchronous endpoint that performs the search in the same request.
    Suitable for serverless platforms like Vercel where background threads
    cannot run after the response is sent.

    WARNING: Large target counts (250/500) may exceed serverless timeouts.
    """
    data = request.form

    business_type = data.get("business_type", "").strip()
    city = data.get("city", "").strip()
    state = data.get("state", "").strip()
    country = data.get("country", "").strip()
    target_count = data.get("target_count", "50").strip()
    enable_website_scrape = data.get("enable_website_scrape") == "on"
    require_no_website = data.get("require_no_website") == "on"

    if not business_type or not city or not country:
        return jsonify({"success": False, "error": "Business Type, City and Country are required."}), 400

    try:
        target_count = int(target_count)
        if target_count < 10:
            target_count = 10
        if target_count > 500:
            target_count = 500
    except ValueError:
        target_count = 50

    try:
        validate_api_key()
    except RuntimeError as e:
        return jsonify({"success": False, "error": str(e)}), 500

    try:
        leads = deep_search(
            business_type=business_type,
            city=city,
            state=state,
            country=country,
            target_count=target_count,
            enable_website_scrape=enable_website_scrape,
            require_no_website=require_no_website,
            progress_callback=None,
        )

        if not leads:
            return jsonify({"success": False, "error": "No leads found for the given criteria."}), 404

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_business = "".join(c if c.isalnum() else "_" for c in business_type.lower())
        safe_city = "".join(c if c.isalnum() else "_" for c in city.lower())
        file_name = f"leads_{safe_business}_in_{safe_city}_{timestamp}.xlsx"
        file_path = os.path.join(get_downloads_dir(), file_name)

        export_to_excel(leads, file_path)

        return send_file(
            file_path,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=file_name,
        )

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/download/<job_id>")
def download(job_id):
    job = get_job(job_id)
    if not job or job.get("status") != "completed":
        return jsonify({"success": False, "error": "File not ready."}), 400

    file_path = job.get("file_path")
    if not file_path or not os.path.exists(file_path):
        return jsonify({"success": False, "error": "File missing on server."}), 404

    return send_file(
        file_path,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=job.get("file_name", "leads.xlsx"),
    )


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5050))
    app.run(host="0.0.0.0", port=port, debug=True)
