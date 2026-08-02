"""
test_parser.py
Basic sanity tests for parser.py's field extraction logic.
Run with: python3 test_parser.py
(No external dependencies required — only exercises text-based parsing,
not the PDF/DOCX file readers.)
"""

from parser import parse_resume

SAMPLE_RESUME = """Jane Doe
jane.doe@example.com | (555) 123-4567 | Austin, TX
linkedin.com/in/janedoe | janedoe.dev

SUMMARY
Product-minded software engineer with 6 years of experience building
web applications.

EXPERIENCE
Senior Software Engineer
Acme Corp
Jan 2021 - Present
- Led migration of monolith to microservices
- Mentored 3 junior engineers

Software Engineer
Beta Inc
Jun 2018 - Dec 2020
- Built internal analytics dashboard

EDUCATION
Bachelor of Science in Computer Science
University of Texas
May 2018

SKILLS
Python, JavaScript, React, SQL, AWS, Docker

CERTIFICATIONS
AWS Certified Solutions Architect
"""


def run_tests():
    result = parse_resume(SAMPLE_RESUME)
    fields = result["fields"]

    checks = [
        ("name", fields["name"] == "Jane Doe"),
        ("email", fields["email"] == "jane.doe@example.com"),
        ("phone", fields["phone"] is not None),
        ("linkedin", fields["linkedin"] is not None and "janedoe" in fields["linkedin"]),
        ("skills contains Python", "Python" in fields["skills"]),
        ("skills contains SQL", "SQL" in fields["skills"]),
        ("experience found", len(fields["experience"]) >= 1),
        ("education found", len(fields["education"]) >= 1),
        ("certifications found", len(fields["certifications"]) >= 1),
    ]

    passed = 0
    for name, ok in checks:
        status = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        print(f"[{status}] {name}")

    print(f"\n{passed}/{len(checks)} checks passed")

    print("\n--- Extracted fields ---")
    for key, value in fields.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    run_tests()
