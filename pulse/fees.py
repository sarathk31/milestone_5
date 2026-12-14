"""Detect the most misunderstood fee in reviews, and explain it from verified official sources only.

Detection: a review counts as fee *confusion* (not just a price complaint) when it mentions a fee type AND a
confusion signal (hidden, not shown, deducted, didn't know, contract note, profit reduced...). The fee type with
the most confused reviews wins, provided it has a verified explainer; otherwise the next one with an explainer.

Explanation: bullets come from FEE_KB, written from Groww's pricing and help pages and the CDSL tariff page,
checked in a browser on LAST_CHECKED. Reviews never supply facts, only the choice of topic.
"""
import re

LAST_CHECKED = "30 Nov 2026"

_BROKERAGE = r"\bbro[ck]{1,2}(?:e|a)?r+(?:a|e)?(?:g|j|z)e?|bokarage"
_SELL = r"\b(?:sell|selling|sold|sale|exit(?:ed|ing)?)\b"
_CHARGE = r"\b(?:charg\w*|deduct\w*|fees?|kat\w*|cut)\b"

FEE_TYPES = {
    "trade_charges": {
        "label": "Brokerage, DP and other charges deducted on stock trades",
        "short": "per-trade charges (brokerage, DP, taxes)",
        "patterns": [_BROKERAGE, r"\bdp\b", r"depositor", r"contract note", r"\bgst\b", r"\bstt\b", r"stamp duty",
                     r"(?:₹|rs\.? ?|rupees? ?)20\b|\b20 ?(?:rs|rupees?)\b", r"0\.1 ?%",
                     _SELL + r".{0,60}" + _CHARGE, _CHARGE + r".{0,60}" + _SELL,
                     r"after (?:the )?(?:transaction and )?deductions?",
                     r"(?:profit|gain)\w*.{0,90}(?:deduct|charges|less than|reduced|kam ho)"],
    },
    "mtf_interest": {"label": "MTF interest and pledge charges", "short": "MTF interest",
                     "patterns": [r"\bmtf\b", r"pledge", r"interest (?:charge|rate)"]},
    "us_stocks": {"label": "US stocks fees and deposits", "short": "US stocks fees",
                  "patterns": [r"\bus stocks?\b", r"\busd\b|dollar|\$\s?\d"]},
    "penalties": {"label": "Delayed payment and auto square-off charges", "short": "penalty charges",
                  "patterns": [r"delayed payment", r"penalt", r"auto square"]},
    "account_charges": {"label": "Account and service charges (DDPI, number change, account opening)",
                        "short": "account service charges",
                        "patterns": [r"\bddpi\b", r"(?:number|mobile|nabar) (?:change|edit)", r"account opening charge"]},
}
_FEE_RX = {k: [re.compile(p, re.I) for p in v["patterns"]] for k, v in FEE_TYPES.items()}

CONFUSION = re.compile(
    r"hidden|not (?:clearly )?(?:shown|showing|show|displayed|display|visible|mentioned|clear|transparent)|unclear|confus|"
    r"never (?:show|display)|without (?:prior )?(?:notice|informing|consent|telling)|"
    r"(?:didn'?t|did not|don'?t|do not|hard to|difficult to|not able to) (?:know|understand)|ununderstandable|no idea|"
    r"not aware|surpris|realis|realiz|contract note|deduct|less than (?:the|what|my|i\b)|irrelevant|unexpected|"
    r"explain|how much|extra charge|samajh|kat (?:liya|gaya|liye)|negative balance|wallet negative", re.I)
_MIN_CONFUSED = 5

_DP_HELP = "https://groww.in/help/stocks/sx-margin/what-are-dp-charges-depository-participant-charges-1"
_CDSL = "https://www.cdslindia.com/DP/CurrentDPs.html"
_PRICING = "https://groww.in/pricing"
_CHARGES_HELP = "https://groww.in/help/brokerage-and-taxes/charges-for-delivery/what-are-the-different-charges-mentioned-in-the-report"
_PER_ORDER_HELP = "https://groww.in/help/stocks/searchable/are-dp-charges-per-stock-or-per-order"
_WHERE_HELP = "https://groww.in/help/stocks/sx-pricing/where-can-i-see-the-fees-i-ve-been-charged--43"

FEE_KB = {
    "trade_charges": {
        "title": "What is charged on a Groww stock trade",
        "bullets": [
            "Brokerage is ₹20 or 0.1% of the order value per executed order, whichever is lower, with a minimum of ₹5. It applies to both buy and sell orders.",
            "Selling shares from your demat holdings adds a DP charge of ₹20.00 per sell order: ₹3.50 to the depository plus ₹16.50 to Groww (women first holders pay ₹3.25 to the depository). Intraday trades have no DP charge.",
            "The DP charge is per sell order, not per share. If the sell value is under ₹100, Groww waives its ₹16.50 and only the depository fee applies.",
            "Statutory charges are added on top: STT (0.1% on delivery buy and sell, 0.025% on intraday sell), stamp duty on buys, exchange transaction charges and the SEBI turnover fee.",
            "18% GST is charged on brokerage, DP charges, exchange transaction charges and the SEBI fee.",
            "The full breakdown appears after the end-of-day bill: Stock F&O Balance > All Transactions > select the trade, and in the contract note emailed that evening (also under Reports).",
        ],
        "sources": [
            {"title": "Groww: Brokerage charges and pricing", "url": _PRICING},
            {"title": "Groww Help: Where can I see the fees I've been charged?", "url": _WHERE_HELP},
        ],
        "supporting_sources": [_DP_HELP, _PER_ORDER_HELP, _CDSL, _CHARGES_HELP],
    },
}


def fee_matches(text: str) -> list[str]:
    return [k for k, rx in _FEE_RX.items() if any(p.search(text) for p in rx)]


def detect(reviews) -> dict:
    """Return the most misunderstood fee with evidence. `reviews` are pulse.reviews.Review objects."""
    mentions = {k: [] for k in FEE_TYPES}
    confused = {k: [] for k in FEE_TYPES}
    for r in reviews:
        if r.rating > 3:          # a pain point: praise such as "no hidden fees" is not confusion
            continue
        types = fee_matches(r.text)
        if not types:
            continue
        is_confused = bool(CONFUSION.search(r.text))
        for k in types:
            mentions[k].append(r)
            if is_confused:
                confused[k].append(r)
    table = sorted(
        ({"key": k, "label": FEE_TYPES[k]["label"], "short": FEE_TYPES[k]["short"], "mentions": len(mentions[k]), "confused": len(confused[k]),
          "has_explainer": k in FEE_KB} for k in FEE_TYPES),
        key=lambda x: (x["confused"], x["mentions"]), reverse=True)
    chosen = next((t for t in table if t["has_explainer"] and t["confused"] >= _MIN_CONFUSED), None)
    if not chosen:
        return {"table": table, "chosen": None, "evidence": []}
    ev = sorted(confused[chosen["key"]], key=lambda r: (r.thumbs_up, r.words), reverse=True)
    return {"table": table, "chosen": chosen, "top_detected": table[0]["key"],
            "evidence": ev, "evidence_count": len(ev)}


def explainer(fee_key: str) -> dict:
    kb = FEE_KB[fee_key]
    return {"fee_key": fee_key, "title": kb["title"], "bullets": list(kb["bullets"]),
            "sources": list(kb["sources"]), "last_checked": LAST_CHECKED}
