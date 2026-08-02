"""
parser.py
Core extraction logic for the Resume Parser.

Given raw text from a resume (PDF or DOCX), this module extracts:
  - contact info (name, email, phone, location, linkedin/portfolio)
  - summary/objective
  - work experience
  - education
  - skills
  - certifications

This is a heuristic / regex-based parser (no ML model), designed to work
reasonably well on standard-format resumes with common section headings.
"""

import re
from datetime import datetime

# ---------------------------------------------------------------------------
# File readers
# ---------------------------------------------------------------------------

def extract_text_from_pdf(filepath: str) -> str:
    """Extract raw text from a PDF file using pdfplumber."""
    import pdfplumber

    text_chunks = []
    with pdfplumber.open(filepath) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text() or ""
            text_chunks.append(page_text)
    return "\n".join(text_chunks)


def extract_text_from_docx(filepath: str) -> str:
    """Extract raw text from a DOCX file using python-docx."""
    import docx

    doc = docx.Document(filepath)
    paragraphs = [p.text for p in doc.paragraphs]
    # Also pull text out of tables, since some resumes use table layouts
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    paragraphs.append(cell.text)
    return "\n".join(paragraphs)


def extract_text(filepath: str) -> str:
    """Dispatch to the right extractor based on file extension."""
    lower = filepath.lower()
    if lower.endswith(".pdf"):
        return extract_text_from_pdf(filepath)
    elif lower.endswith(".docx"):
        return extract_text_from_docx(filepath)
    else:
        raise ValueError(f"Unsupported file type: {filepath}")


# ---------------------------------------------------------------------------
# Regex patterns
# ---------------------------------------------------------------------------

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")

PHONE_RE = re.compile(
    r"(\+?\d{1,3}[\s.-]?)?(\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}"
)

LINKEDIN_RE = re.compile(r"(https?://)?(www\.)?linkedin\.com/in/[A-Za-z0-9_-]+/?")

PORTFOLIO_RE = re.compile(
    r"(https?://)?(www\.)?(?!linkedin\.com)[A-Za-z0-9-]+\.(?:com|io|dev|me|net|org)(/[A-Za-z0-9_\-./]*)?"
)

SECTION_HEADERS = {
    "summary": ["summary", "objective", "profile", "about me"],
    "experience": ["experience", "work experience", "employment history",
                   "professional experience", "work history"],
    "education": ["education", "academic background"],
    "skills": ["skills", "technical skills", "core competencies", "key skills"],
    "certifications": ["certifications", "certificates", "licenses",
                        "licenses & certifications"],
}

DATE_RANGE_RE = re.compile(
    r"(?P<start>(?:\b[A-Za-z]{3,9}\.?\s+\d{4}\b)|\b\d{4}\b)"
    r"\s*[-–—to]+\s*"
    r"(?P<end>(?:\b[A-Za-z]{3,9}\.?\s+\d{4}\b)|\b\d{4}\b|present|current)",
    re.IGNORECASE,
)

DEGREE_KEYWORDS = [
    "bachelor", "master", "ph.d", "phd", "b.sc", "bsc", "m.sc", "msc",
    "b.a.", "b.a", "m.a.", "m.a", "mba", "associate", "doctorate",
    "b.tech", "m.tech", "diploma",
]


# ---------------------------------------------------------------------------
# Section splitting
# ---------------------------------------------------------------------------

def _find_section_spans(lines):
    """
    Scan resume lines and find the start index of each known section
    (based on SECTION_HEADERS). Returns a dict: section_name -> start_line_idx
    """
    spans = {}
    for idx, line in enumerate(lines):
        clean = line.strip().lower().rstrip(":")
        if not clean or len(clean.split()) > 5:
            continue
        for section, keywords in SECTION_HEADERS.items():
            if clean in keywords:
                spans[section] = idx
                break
    return spans


def _get_section_text(lines, spans, section):
    """Return the text of a section, from its header to the next header."""
    if section not in spans:
        return ""
    start = spans[section] + 1
    following_starts = sorted(v for v in spans.values() if v > spans[section])
    end = following_starts[0] if following_starts else len(lines)
    return "\n".join(lines[start:end]).strip()


# ---------------------------------------------------------------------------
# Field extractors
# ---------------------------------------------------------------------------

def extract_email(text: str):
    match = EMAIL_RE.search(text)
    return match.group(0) if match else None


def extract_phone(text: str):
    match = PHONE_RE.search(text)
    return match.group(0).strip() if match else None


def extract_linkedin(text: str):
    match = LINKEDIN_RE.search(text)
    if match:
        url = match.group(0)
        if not url.startswith("http"):
            url = "https://" + url
        return url
    return None


def extract_portfolio(text: str):
    email = extract_email(text)
    email_domain = email.split("@", 1)[1].lower() if email else None

    # Pre-compute the character spans already claimed by a LinkedIn URL so
    # the portfolio regex can't match a trailing substring of it (e.g. the
    # negative lookahead in PORTFOLIO_RE can still match "inkedin.com").
    linkedin_spans = [m.span() for m in LINKEDIN_RE.finditer(text)]

    def overlaps_linkedin(start, end):
        return any(start < ls_end and end > ls_start for ls_start, ls_end in linkedin_spans)

    for match in PORTFOLIO_RE.finditer(text):
        url = match.group(0)
        start, end = match.span()

        if start > 0 and text[start - 1] == "@":
            continue  # domain half of an email address
        if overlaps_linkedin(start, end):
            continue
        if email_domain and url.lower().rstrip("/") == email_domain:
            continue
        if not url.startswith("http"):
            url = "https://" + url
        return url
    return None


def extract_name(lines):
    """
    Heuristic: the candidate's name is usually one of the first few lines,
    is short (2-4 words), has no digits/@ symbols, and is title-cased.
    """
    for line in lines[:6]:
        candidate = line.strip()
        if not candidate:
            continue
        if "@" in candidate or any(ch.isdigit() for ch in candidate):
            continue
        words = candidate.split()
        if 1 < len(words) <= 4 and all(w[0].isupper() for w in words if w):
            return candidate
    return None


def extract_location(text: str):
    """
    Heuristic: look for 'City, ST' or 'City, Country' patterns near the top
    of the resume (first 500 characters).
    """
    snippet = text[:500]
    match = re.search(r"\b([A-Z][a-zA-Z\s]+,\s?[A-Z]{2}(\s\d{5})?)\b", snippet)
    if match:
        return match.group(1).strip()
    match = re.search(r"\b([A-Z][a-zA-Z]+,\s?[A-Z][a-zA-Z]+)\b", snippet)
    return match.group(1).strip() if match else None


def extract_skills(section_text: str):
    if not section_text:
        return []
    # Split on commas, bullets, pipes, semicolons, or newlines
    raw_items = re.split(r"[,\n•|;/]", section_text)
    skills = [s.strip(" -–\t") for s in raw_items]
    skills = [s for s in skills if s and len(s) < 40]
    # Dedupe while preserving order
    seen = set()
    result = []
    for s in skills:
        key = s.lower()
        if key not in seen:
            seen.add(key)
            result.append(s)
    return result


def extract_education(section_text: str):
    if not section_text:
        return []
    entries = []
    blocks = [b.strip() for b in section_text.split("\n") if b.strip()]

    current = {}
    for line in blocks:
        date_match = DATE_RANGE_RE.search(line)
        has_degree = any(kw in line.lower() for kw in DEGREE_KEYWORDS)

        if has_degree or date_match:
            if current:
                entries.append(current)
            current = {
                "institution": None,
                "degree": line if has_degree else None,
                "field_of_study": None,
                "graduation_date": date_match.group("end") if date_match else None,
            }
        else:
            if current:
                if not current.get("institution"):
                    current["institution"] = line
                elif not current.get("field_of_study"):
                    current["field_of_study"] = line

    if current:
        entries.append(current)

    # If nothing structured was found, fall back to raw lines
    if not entries and blocks:
        entries = [{"institution": blocks[0], "degree": None,
                    "field_of_study": None, "graduation_date": None}]
    return entries


def extract_experience(section_text: str):
    """
    Parses experience blocks using date lines as anchors. For each date range
    found, the 1-2 non-bullet lines immediately preceding it are treated as
    the job title / company header, and bullet (or lowercase-leading) lines
    immediately following it are treated as the description, up until the
    next date anchor.

    Handles the common resume pattern:
        Job Title
        Company Name
        Jan 2021 - Present
        - bullet
        - bullet
    """
    if not section_text:
        return []

    lines = [l.strip() for l in section_text.split("\n") if l.strip()]

    def is_bullet(line):
        return line.startswith(("-", "•", "*", "‣", "◦")) or (line[:1].islower())

    anchor_idxs = []
    for idx, line in enumerate(lines):
        if DATE_RANGE_RE.search(line) and not is_bullet(line):
            anchor_idxs.append(idx)

    if not anchor_idxs:
        return [{
            "company": None,
            "title": lines[0] if lines else None,
            "start_date": None,
            "end_date": None,
            "location": None,
            "description": lines[1:],
        }]

    entries = []
    prev_header_end = 0

    for i, anchor in enumerate(anchor_idxs):
        header_lines = [
            l for l in lines[prev_header_end:anchor] if not is_bullet(l)
        ]
        header_lines = header_lines[-2:]
        title = header_lines[0] if len(header_lines) >= 1 else None
        company = header_lines[1] if len(header_lines) >= 2 else None

        date_match = DATE_RANGE_RE.search(lines[anchor])

        next_anchor = anchor_idxs[i + 1] if i + 1 < len(anchor_idxs) else len(lines)
        next_header_start = max(anchor + 1, next_anchor - 2) if i + 1 < len(anchor_idxs) else next_anchor
        description_lines = [
            l.lstrip("-*").strip() for l in lines[anchor + 1:next_header_start]
        ]

        entries.append({
            "company": company,
            "title": title,
            "start_date": date_match.group("start") if date_match else None,
            "end_date": date_match.group("end") if date_match else None,
            "location": None,
            "description": [d for d in description_lines if d],
        })

        prev_header_end = next_header_start

    return entries


def extract_certifications(section_text: str):
    if not section_text:
        return []
    lines = [l.strip(" -–\t") for l in section_text.split("\n") if l.strip()]
    return lines


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def parse_resume(text: str) -> dict:
    """Parse raw resume text into a structured dictionary with confidence flags."""
    lines = [l for l in text.split("\n")]
    non_empty_lines = [l for l in lines if l.strip()]

    spans = _find_section_spans(lines)

    summary_text = _get_section_text(lines, spans, "summary")
    experience_text = _get_section_text(lines, spans, "experience")
    education_text = _get_section_text(lines, spans, "education")
    skills_text = _get_section_text(lines, spans, "skills")
    certifications_text = _get_section_text(lines, spans, "certifications")

    fields = {
        "name": extract_name(non_empty_lines),
        "email": extract_email(text),
        "phone": extract_phone(text),
        "location": extract_location(text),
        "linkedin": extract_linkedin(text),
        "portfolio": extract_portfolio(text),
        "summary": summary_text or None,
        "skills": extract_skills(skills_text),
        "education": extract_education(education_text),
        "experience": extract_experience(experience_text),
        "certifications": extract_certifications(certifications_text),
    }

    confidence = {}
    for key, value in fields.items():
        if value in (None, [], ""):
            confidence[key] = "not_found"
        else:
            confidence[key] = "found"

    return {
        "fields": fields,
        "confidence": confidence,
        "parsed_at": datetime.utcnow().isoformat() + "Z",
    }
