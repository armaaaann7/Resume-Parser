"""
app.py
Flask web app for the Resume Parser MVP.

Routes:
    GET  /                      Upload page
    POST /parse                 Accepts one or more resume files, parses them
    GET  /results                Review/edit table of all parsed candidates
    POST /update/<candidate_id> Save manual corrections to a candidate record
    POST /delete/<candidate_id> Remove a candidate record
    GET  /export/csv             Download all candidates as a CSV file
    GET  /export/json/<id>       Download a single candidate as JSON

Data is stored in-memory for simplicity (candidates dict). Restarting the
server clears all data. Swap in a real database for production use.
"""

import csv
import io
import json
import os
import uuid

from flask import (
    Flask, render_template, request, redirect, url_for,
    send_file, flash, jsonify
)
from werkzeug.utils import secure_filename

from parser import extract_text, parse_resume

APP_ROOT = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(APP_ROOT, "uploads")
ALLOWED_EXTENSIONS = {"pdf", "docx"}
MAX_FILE_SIZE_MB = 10

os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.secret_key = "dev-secret-key-change-me"
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE_MB * 1024 * 1024

# In-memory store: { candidate_id: {filename, fields, confidence, parsed_at} }
CANDIDATES = {}


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/parse", methods=["POST"])
def parse():
    files = request.files.getlist("resumes")
    if not files or files[0].filename == "":
        flash("Please choose at least one PDF or DOCX file.", "error")
        return redirect(url_for("index"))

    parsed_count = 0
    skipped = []

    for file in files:
        filename = secure_filename(file.filename)
        if not filename or not allowed_file(filename):
            skipped.append(file.filename)
            continue

        save_path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4().hex}_{filename}")
        file.save(save_path)

        try:
            text = extract_text(save_path)
            result = parse_resume(text)
        except Exception as exc:  # noqa: BLE001 - surface parse errors to the user
            skipped.append(f"{filename} (error: {exc})")
            continue
        finally:
            # Clean up the uploaded file after parsing; only extracted data is kept
            if os.path.exists(save_path):
                os.remove(save_path)

        candidate_id = uuid.uuid4().hex[:8]
        CANDIDATES[candidate_id] = {
            "source_filename": filename,
            "fields": result["fields"],
            "confidence": result["confidence"],
            "parsed_at": result["parsed_at"],
        }
        parsed_count += 1

    if parsed_count:
        flash(f"Parsed {parsed_count} resume(s) successfully.", "success")
    if skipped:
        flash(f"Skipped {len(skipped)} file(s): {', '.join(skipped)}", "error")

    return redirect(url_for("results"))


@app.route("/results")
def results():
    return render_template("results.html", candidates=CANDIDATES)


@app.route("/update/<candidate_id>", methods=["POST"])
def update(candidate_id):
    candidate = CANDIDATES.get(candidate_id)
    if not candidate:
        flash("Candidate not found.", "error")
        return redirect(url_for("results"))

    editable_fields = ["name", "email", "phone", "location", "linkedin", "portfolio", "summary"]
    for field in editable_fields:
        if field in request.form:
            candidate["fields"][field] = request.form[field].strip() or None
            candidate["confidence"][field] = "manually_edited"

    if "skills" in request.form:
        skills_raw = request.form["skills"]
        candidate["fields"]["skills"] = [
            s.strip() for s in skills_raw.split(",") if s.strip()
        ]
        candidate["confidence"]["skills"] = "manually_edited"

    flash("Candidate updated.", "success")
    return redirect(url_for("results"))


@app.route("/delete/<candidate_id>", methods=["POST"])
def delete(candidate_id):
    CANDIDATES.pop(candidate_id, None)
    flash("Candidate removed.", "success")
    return redirect(url_for("results"))


@app.route("/export/csv")
def export_csv():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Name", "Email", "Phone", "Location", "LinkedIn", "Portfolio",
        "Skills", "Most Recent Title", "Most Recent Company",
        "Education", "Certifications", "Source File",
    ])

    for candidate in CANDIDATES.values():
        f = candidate["fields"]
        experience = f.get("experience") or []
        recent_title = experience[0]["title"] if experience else ""
        recent_company = experience[0]["company"] if experience else ""
        education = f.get("education") or []
        education_str = "; ".join(
            filter(None, [e.get("degree") for e in education])
        )
        writer.writerow([
            f.get("name") or "",
            f.get("email") or "",
            f.get("phone") or "",
            f.get("location") or "",
            f.get("linkedin") or "",
            f.get("portfolio") or "",
            ", ".join(f.get("skills") or []),
            recent_title or "",
            recent_company or "",
            education_str,
            "; ".join(f.get("certifications") or []),
            candidate.get("source_filename", ""),
        ])

    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode("utf-8")),
        mimetype="text/csv",
        as_attachment=True,
        download_name="parsed_candidates.csv",
    )


@app.route("/export/json/<candidate_id>")
def export_json(candidate_id):
    candidate = CANDIDATES.get(candidate_id)
    if not candidate:
        return jsonify({"error": "Candidate not found"}), 404
    return jsonify(candidate)


@app.route("/api/candidates")
def api_candidates():
    """Simple JSON API for search/filter tooling built on top of this app."""
    query = request.args.get("q", "").lower().strip()
    if not query:
        return jsonify(list(CANDIDATES.values()))

    matches = []
    for candidate in CANDIDATES.values():
        blob = json.dumps(candidate["fields"]).lower()
        if query in blob:
            matches.append(candidate)
    return jsonify(matches)


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
