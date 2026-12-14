"""End-to-end workflow: reviews -> themes -> quotes -> fee issue -> pulse + explainer -> doc entry + email draft.

Nothing here writes anywhere. Writing happens only through the MCP tools after approval (see pulse/mcp_server.py).
"""
import hashlib
import json
from functools import lru_cache

from config.settings import REVIEWS_CSV
from pulse import fees, themes, writer
from pulse.reviews import load_csv, parse_csv


def _quote(r, theme_key):
    return {"text": r.text, "rating": r.rating, "date": r.day.isoformat(), "theme": theme_key,
            "review_id": r.review_id, "thumbs_up": r.thumbs_up}


def select_quotes(analysis, fee):
    used, quotes = set(), []
    fee_ids = {r.review_id for r in fee.get("evidence", [])}
    for t in analysis["themes"][:3]:
        rows = t["_rows"]
        pick = None
        if t["key"] == "charges" and fee_ids:   # the charges quote should show the fee confusion itself
            pick = themes.pick_quote([(r, sc) for r, sc in rows if r.review_id in fee_ids], used)
        pick = pick or themes.pick_quote(rows, used)
        if pick:
            used.add(pick.review_id)
            quotes.append(_quote(pick, t["key"]))
    return quotes


def payload_hash(doc_entry, email) -> str:
    blob = json.dumps({"doc_entry": doc_entry, "email": email}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def run(reviews) -> dict:
    analysis = themes.analyse(reviews)
    fee = fees.detect(reviews)
    if not fee.get("chosen"):
        raise ValueError("No recurring fee confusion found in these reviews.")
    quotes = select_quotes(analysis, fee)
    exp = fees.explainer(fee["chosen"]["key"])
    pulse = writer.write_pulse(analysis, quotes, fee)
    entry = writer.doc_entry(analysis, pulse, fee, exp)
    email = writer.email_draft(analysis, pulse, exp)

    fee_examples = [_quote(r, "fee") for r in fee["evidence"] if themes.is_quotable(r, max_words=80)][:3]
    for t in analysis["themes"]:
        t.pop("_rows", None)
    return {
        "analysis": analysis,
        "quotes": quotes,
        "fee": {"chosen": fee["chosen"], "top_detected": fee.get("top_detected"), "table": fee["table"],
                "evidence_count": fee["evidence_count"], "examples": fee_examples},
        "explainer": exp,
        "explainer_markdown": writer.explainer_markdown(exp),
        "pulse": pulse,
        "doc_entry": entry,
        "email": email,
        "payload_hash": payload_hash(entry, email),
    }


@lru_cache(maxsize=1)
def run_default_json() -> str:
    return json.dumps(run(load_csv(REVIEWS_CSV)), ensure_ascii=False)


def run_default() -> dict:
    return json.loads(run_default_json())


def run_text(csv_text: str) -> dict:
    return run(parse_csv(csv_text))
