"""Load and clean the reviews CSV."""
import csv
import io
import re
from dataclasses import dataclass
from datetime import date

REQUIRED = {"review_id", "date", "rating", "review_text"}

PII_PATTERNS = [
    re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I),                    # PAN
    re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"),                         # Aadhaar-like
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),                            # email
    re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{9}\b"),                     # phone
    re.compile(r"\b(?:ticket|folio|account|client)\s*(?:no\.?|number|id|#)?\s*:?\s*\d{5,}", re.I),
    re.compile(r"\b\d{7,}\b"),                                         # long ids
]


@dataclass
class Review:
    review_id: str
    day: date
    rating: int
    text: str
    thumbs_up: int = 0
    app_version: str = ""

    @property
    def words(self) -> int:
        return len(self.text.split())

    @property
    def has_pii(self) -> bool:
        return any(p.search(self.text) for p in PII_PATTERNS)


def parse_csv(text: str) -> list[Review]:
    """Parse CSV text into reviews; drop empty, duplicate and malformed rows."""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    cols = set(reader.fieldnames or [])
    missing = REQUIRED - cols
    if missing:
        raise ValueError(f"CSV is missing columns: {', '.join(sorted(missing))}")
    seen, out = set(), []
    for row in reader:
        body = " ".join((row.get("review_text") or "").split())
        if not body:
            continue
        key = (row.get("review_id") or body).strip()
        if key in seen:
            continue
        seen.add(key)
        try:
            out.append(Review(
                review_id=key,
                day=date.fromisoformat((row.get("date") or "")[:10]),
                rating=int(float(row.get("rating") or 0)),
                text=body,
                thumbs_up=int(float(row.get("thumbs_up") or 0)),
                app_version=(row.get("app_version") or "").strip(),
            ))
        except ValueError:
            continue
    out.sort(key=lambda r: r.day, reverse=True)
    return out


def load_csv(path) -> list[Review]:
    with open(path, encoding="utf-8") as f:
        return parse_csv(f.read())
