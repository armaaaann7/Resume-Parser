# Resume Parser (MVP)

A lightweight web app that extracts structured candidate data (contact info,
skills, work history, education) from PDF/DOCX resumes. Built to match the
PRD's MVP + V1 scope: upload, parse, review/correct, and export.

## Features
- Upload single or multiple PDF/DOCX resumes
- Extracts: name, email, phone, location, LinkedIn, portfolio URL, summary,
  skills, work experience, education, certifications
- Review UI with inline editing/correction
- "Not found" badges flag fields that need manual review
- Export all parsed candidates to CSV, or a single candidate to JSON
- Simple `/api/candidates?q=` keyword search endpoint

## Project Structure
```
resume-parser/
├── app.py              # Flask app: routes, in-memory storage, CSV/JSON export
├── parser.py           # Text extraction (PDF/DOCX) + field extraction logic
├── requirements.txt    # Python dependencies
├── templates/
│   ├── base.html        # Shared layout
│   ├── index.html       # Upload page
│   └── results.html     # Review/edit table
└── static/
    └── style.css         # Styling
```

## Setup

```bash
cd resume-parser
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Then open http://localhost:5000 in your browser.

## How It Works
1. **Upload** — drop one or more PDF/DOCX files on the homepage.
2. **Parse** — `parser.py` extracts raw text (via `pdfplumber` for PDFs,
   `python-docx` for Word files), then uses regex + section-heading
   heuristics to pull out structured fields.
3. **Review** — the results page shows each candidate as a card. Fields the
   parser couldn't find are flagged with a warning badge. Click a card to
   expand it and manually correct any field.
4. **Export** — download all candidates as CSV, or an individual candidate
   as JSON.

## Notes & Limitations (matches PRD non-goals for v1)
- Text-based PDFs/DOCX only — scanned/image resumes are not OCR'd.
- English-language resumes with standard section headings work best
  ("Experience", "Education", "Skills", etc.). Heavily stylized or
  creative resume layouts may parse less reliably.
- Data is stored **in-memory** — restarting the server clears all parsed
  candidates. Swap in a real database (e.g. SQLite/Postgres) for
  production use.
- No authentication/PII compliance handling included — add before storing
  real candidate data in a shared environment.

## Extending This MVP
- Swap in-memory `CANDIDATES` dict for a real database.
- Add a proper NLP/NER model (e.g. spaCy) for higher extraction accuracy.
- Add OCR (e.g. `pytesseract`) to support scanned resumes.
- Add ATS integration via the `/api/candidates` endpoint.
