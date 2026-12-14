"""Theme clustering, ranking, trend and quote selection.

Method (deterministic and explainable):
1. Five themes are defined by seed patterns (English and common Hinglish spellings), chosen after reading
   a random sample of 300 reviews from the window.
2. Every review with at least MIN_WORDS words is scored against each theme (one point per distinct pattern
   matched) and assigned to its best theme. Ties go to the theme mentioned first in the text.
3. Themes are ranked by issue volume: assigned reviews rated 1-3 stars.
4. For each theme, the most distinctive words (log-odds vs. all other reviews) are reported, so the clusters
   can be checked against the data rather than taken on trust.
"""
import math
import re
from collections import Counter
from datetime import timedelta

MIN_WORDS = 5

THEMES = {
    "reliability": {
        "name": "Trading reliability: lag, glitches and order execution",
        "short": "Trading reliability",
        "patterns": [
            r"\blag", r"\bhang", r"\bslow", r"glitch", r"crash", r"\bstuck", r"freez", r"buffer",
            r"not (?:get(?:ting)? )?exe?cut", r"\bexe?cut(?:e|ed|ion)\b", r"\berror", r"\bbugs?\b",
            r"not (?:working|opening|open|loading)", r"\bserver", r"technical", r"network issue",
            r"stop ?loss", r"square[- ]?off", r"\bexit (?:button|order|all)\b", r"order(?:s)? (?:not|fail|reject|stuck)",
            r"manipulat",
        ],
    },
    "charges": {
        "name": "Charges and brokerage transparency",
        "short": "Charges and brokerage",
        "patterns": [
            r"\bcharg(?:e|es|ed|ing)\b", r"\bbro[ck]{1,2}(?:e|a)?r+(?:a|e)?(?:g|j|z)e?|bokarage|broker(?:age)? charge",
            r"\bfees?\b", r"hidden", r"\bdp\b", r"\bgst\b", r"\bstt\b", r"commission", r"costly|expensive|overcharg",
            r"\bdeduct", r"interest (?:charges?|rate)|\bmtf interest", r"penalt", r"contract note",
            r"\bkat (?:liya|gaya|raha|liye|leta)", r"\bcostlier\b",
        ],
    },
    "money": {
        "name": "Money movement: withdrawals, deposits and US stocks",
        "short": "Money movement",
        "patterns": [
            r"withdr[ae]w", r"add(?:ed|ing)? (?:money|funds?)", r"\bdeposit", r"\brefund", r"\bcredited\b",
            r"\bsettle", r"payout", r"bank account", r"\bupi\b", r"transfer", r"\bus stocks?\b|\busd\b|dollar",
            r"international (?:stock|market)", r"\bwallet\b", r"\bmandate", r"payment (?:failed|pending|stuck)",
            r"redeem|redemption", r"money (?:is )?(?:stuck|frozen|not (?:received|credited))",
            r"\bipo\b.{0,60}(?:refund|money|paise|cut|deduct|blocked)|(?:refund|paise).{0,60}\bipo\b",
        ],
    },
    "support": {
        "name": "Customer support and account servicing",
        "short": "Customer support",
        "patterns": [
            r"customer (?:care|support|service)", r"\bsupport\b", r"helpline", r"\bagents?\b", r"\bticket",
            r"no (?:response|reply)|not (?:respond|reply)|never (?:respond|reply)|(?:don'?t|didn'?t) (?:respond|reply)",
            r"\bcomplain", r"escalat", r"call (?:back|center|centre)", r"\bkyc\b",
            r"(?:account|demat) (?:is )?(?:block|freez|frozen|hold|on hold|reactivat|closure|close|delet)",
            r"reactivat", r"unable to (?:delete|close|login|log in)", r"\blog ?in\b", r"\botp\b",
        ],
    },
    "experience": {
        "name": "App experience and feature requests",
        "short": "App experience and features",
        "patterns": [
            r"\bcharts?\b", r"indicator", r"option chain", r"\bfeatures?\b", r"\bui\b|interface|design",
            r"trading ?view", r"watchlist|screener|alerts?\b|widget", r"please (?:add|provide|bring|give)|pls add|should add",
            r"\beasy\b|\bsimple\b|user ?friendly|beginner|\bsmooth\b|\bclean\b", r"font|dark mode",
            r"\bgraphs?\b", r"(?:option|feature|section|button) (?:is )?(?:missing|removed|gone)|bring (?:it )?back|revoked",
        ],
    },
}
_COMPILED = {k: [re.compile(p, re.I) for p in v["patterns"]] for k, v in THEMES.items()}

STOP = set("""a an the and or but if to of in on for with at by from is are was were be been am i my me we our you your
they them their it its this that these those not no yes so very too much more most just also can could will would should
do does did have has had app groww grow please pls hai h ko ki ka ke se me mein nahi nhi bhi aur ye yeh hi kya koi
there here what when why how all any some one only after before about into than then out up down over again even
get got use using used good bad best worst nice great""".split())

_FRAUD = re.compile(r"fraud|scam|loot|cheat|chor|thief|robbery|froud", re.I)
_EN = set("the is to and of for in it this but not my i you app have with when after was are be".split())


def theme_scores(text: str) -> dict:
    scores = {}
    for key, pats in _COMPILED.items():
        hits = [m.start() for p in pats for m in [p.search(text)] if m]
        if hits:
            scores[key] = (len(hits), -min(hits))
    return scores


def assign(text: str):
    s = theme_scores(text)
    if not s:
        return None, 0
    key = max(s, key=lambda k: s[k])
    return key, s[key][0]


def _tokens(text):
    return {t for t in re.findall(r"[a-z]{3,}", text.lower()) if t not in STOP}


def distinctive_terms(assigned, k=6, min_df=5):
    """Top words over-represented in each theme compared with all other analysed reviews (smoothed log-odds)."""
    df_total, df_theme, n_theme = Counter(), {t: Counter() for t in THEMES}, Counter()
    for r, key in assigned:
        toks = _tokens(r.text)
        df_total.update(toks)
        if key:
            df_theme[key].update(toks)
            n_theme[key] += 1
    n_all = len(assigned)
    out = {}
    for key in THEMES:
        n_in, n_out = n_theme[key], n_all - n_theme[key]
        scored = []
        for tok, c_in in df_theme[key].items():
            if c_in < min_df:
                continue
            c_out = df_total[tok] - c_in
            lo = math.log((c_in + 0.5) / (n_in - c_in + 0.5)) - math.log((c_out + 0.5) / (n_out - c_out + 0.5))
            scored.append((lo, tok))
        out[key] = [t for _, t in sorted(scored, reverse=True)[:k]]
    return out


def is_quotable(r, max_words=45) -> bool:
    words = r.text.split()
    if not (12 <= len(words) <= max_words) or r.has_pii:
        return False
    letters = [c for c in r.text if c.isalpha()]
    if not letters or sum(c.isascii() for c in letters) / len(letters) < 0.97:
        return False
    return len(_EN & {w.lower().strip(".,!?") for w in words}) >= 3


def pick_quote(candidates, used_ids):
    best, best_score = None, -1e9
    for r, sc in candidates:
        if r.review_id in used_ids or r.rating > 3 or not is_quotable(r):
            continue
        score = sc * 2 + math.log1p(r.thumbs_up) * 2 - (4 if _FRAUD.search(r.text) else 0)
        if score > best_score:
            best, best_score = r, score
    return best


def analyse(reviews, end=None):
    """Cluster, rank and describe themes. Returns a plain dict (JSON-serialisable)."""
    if not reviews:
        raise ValueError("No reviews to analyse.")
    end = end or max(r.day for r in reviews)
    start = min(r.day for r in reviews)
    week_start = end - timedelta(days=6)
    weeks = max(1, round(((end - start).days + 1) / 7))

    analysed = [r for r in reviews if r.words >= MIN_WORDS]
    assigned = [(r, *assign(r.text)) for r in analysed]

    stats = {}
    for key, meta in THEMES.items():
        rows = [(r, sc) for r, k, sc in assigned if k == key]
        issues = [r for r, _ in rows if r.rating <= 3]
        wk = [r for r in issues if r.day >= week_start]
        base = [r for r in issues if r.day < week_start]
        all_issues = [r for r, k, _ in assigned if r.rating <= 3]
        wk_all = sum(1 for r in all_issues if r.day >= week_start) or 1
        base_all = sum(1 for r in all_issues if r.day < week_start) or 1
        stats[key] = {
            "key": key, "name": meta["name"], "short": meta["short"],
            "reviews": len(rows),
            "issue_reviews": len(issues),
            "avg_rating": round(sum(r.rating for r, _ in rows) / len(rows), 2) if rows else None,
            "share_of_issues": round(100 * len(issues) / max(1, len(all_issues)), 1),
            "this_week_share": round(100 * len(wk) / wk_all, 1),
            "baseline_share": round(100 * len(base) / base_all, 1),
            "_rows": rows,
        }
    for s in stats.values():
        s["trend_pp"] = round(s["this_week_share"] - s["baseline_share"], 1)

    ranked = sorted(stats.values(), key=lambda s: s["issue_reviews"], reverse=True)
    terms = distinctive_terms([(r, k) for r, k, _ in assigned])
    for s in ranked:
        s["top_terms"] = terms[s["key"]]

    unclassified = sum(1 for _, k, _ in assigned if k is None)
    ratings = Counter(r.rating for r in reviews)
    return {
        "window": {"start": start.isoformat(), "end": end.isoformat(), "weeks": weeks,
                   "this_week_start": week_start.isoformat()},
        "counts": {"reviews": len(reviews), "analysed": len(analysed), "unclassified": unclassified,
                   "issue_reviews": sum(1 for r in analysed if r.rating <= 3),
                   "this_week_reviews": sum(1 for r in reviews if r.day >= week_start),
                   "ratings": {str(k): ratings.get(k, 0) for k in range(1, 6)},
                   "avg_rating": round(sum(r.rating for r in reviews) / len(reviews), 2)},
        "themes": ranked,
    }
