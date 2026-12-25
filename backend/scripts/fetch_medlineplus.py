"""Rebuild the shared medical documents from MedlinePlus health topic summaries.

    python scripts/fetch_medlineplus.py

The summaries on MedlinePlus health topic pages are works of the US government and in the public
domain (https://medlineplus.gov/about/using/usingcontent/). The A.D.A.M. encyclopedia and the AHFS
drug monographs on the same site are copyrighted and are not used here.
"""

from __future__ import annotations

import html
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

SERVICE = "https://wsearch.nlm.nih.gov/ws/query"
OUT = Path(__file__).resolve().parents[1] / "data" / "kb" / "shared"
# file name (letters and underscores only, so an answer can cite it) -> topic page
TOPICS = {
    "medlineplus_glycated_haemoglobin": ("a1c", "HbA1c (A1C) blood test"),
    "medlineplus_diabetes": ("diabetes", "Diabetes"),
    "medlineplus_high_blood_pressure": ("highbloodpressure", "High blood pressure"),
    "medlineplus_cholesterol": ("cholesterol", "Cholesterol"),
    "medlineplus_anemia": ("anemia", "Anemia"),
    "medlineplus_thyroid_diseases": ("thyroiddiseases", "Thyroid diseases"),
    "medlineplus_vitamin_d_deficiency": ("vitaminddeficiency", "Vitamin D deficiency"),
    "medlineplus_childhood_vaccines": ("childhoodvaccines", "Childhood vaccines"),
    "medlineplus_kidney_tests": ("kidneytests", "Kidney tests"),
    "medlineplus_asthma": ("asthma", "Asthma"),
}


def fetch_summary(slug: str, title: str) -> str:
    """The summary (HTML) of exactly one topic page."""
    url = f"https://medlineplus.gov/{slug}.html"
    query = urllib.parse.urlencode({"db": "healthTopics", "term": title, "retmax": 20})
    with urllib.request.urlopen(f"{SERVICE}?{query}", timeout=30) as response:
        root = ET.fromstring(response.read())
    for document in root.iter("document"):
        if document.get("url") == url:
            return next((c.text or "" for c in document.iter("content") if c.get("name") == "FullSummary"), "")
    raise LookupError(f"{url} was not in the search result for {title!r}")


def to_markdown(summary: str) -> str:
    """Headings, paragraphs and lists only; links and other tags are dropped."""
    text = re.sub(r"</?span[^>]*>", "", summary)
    text = re.sub(r"<h[1-6][^>]*>(.*?)</h[1-6]>", r"\n\n## \1\n\n", text, flags=re.S)
    text = re.sub(r"<li[^>]*>", "\n- ", text)
    text = re.sub(r"</?(p|ul|ol)[^>]*>", "\n\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    # keep a list in one block, as the chunker expects
    return re.sub(r"\n+(?=- )", "\n", re.sub(r"\n{3,}", "\n\n", "\n".join(lines))).strip()


def document(doc_id: str, slug: str, title: str, body: str, today: date) -> str:
    front = [f"doc_id: {doc_id}", f'title: "{title}"', 'version: "1"', f"effective_date: {today}",
             f"review_by: {today + timedelta(days=365)}", "owner: medical-knowledge", "intents: [policy_faq]",
             f"source_url: https://medlineplus.gov/{slug}.html", f"retrieved_on: {today}",
             'licence: "Public domain (US government work)"',
             'attribution: "Source: MedlinePlus, National Library of Medicine"']
    first = body if body.startswith("## ") else f"## Overview\n\n{body}"
    return "---\n" + "\n".join(front) + f"\n---\n# {title}\n\n{first}\n"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    today, failed = date.today(), 0
    for doc_id, (slug, title) in TOPICS.items():
        try:
            body = to_markdown(fetch_summary(slug, title))
        except (LookupError, OSError, ET.ParseError) as exc:
            print(f"FAILED {doc_id}: {exc}", file=sys.stderr)
            failed += 1
            continue
        (OUT / f"{doc_id}.md").write_text(document(doc_id, slug, title, body, today))
        print(f"wrote {doc_id}.md ({len(body.split())} words)")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
