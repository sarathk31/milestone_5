"""Turn analysis results into the weekly pulse, the fee explainer text, the doc entry and the email draft.

The pulse is first written from a fixed template (always available). If GROQ_API_KEY is set, an LLM rewrite
is attempted and accepted only if it passes validate_pulse(): at most 250 words, all three quotes verbatim,
three action ideas, and no number that is not in the analysis. Otherwise the template version is used.
"""
import json
import re
import urllib.request
from datetime import date

from config.settings import GROQ_API_URL, GROQ_MODEL, LLM_TIMEOUT_SECONDS, PRODUCT, PULSE_MAX_WORDS, env

IDEAS = {
    "reliability": "Gate releases on order latency and failure rate; show a status banner during market-hours incidents.",
    "support": "Fast-track money-at-risk tickets (failed exits, stuck funds) with a same-day callback target.",
    "charges": "Show an estimated charges breakdown on the order screen before the user confirms.",
    "money": "Add a withdrawal and US-deposit tracker with expected dates and step-by-step updates.",
    "experience": "Save chart drawings and indicator settings to the account across updates and devices.",
}
FEE_IDEA = {
    "trade_charges": "Show an estimate of brokerage, DP charge and taxes on the order screen before the user confirms.",
}


def _d(d: str) -> str:
    x = date.fromisoformat(d)
    return f"{x.day} {x.strftime('%b')}"


def _dy(d: str) -> str:
    x = date.fromisoformat(d)
    return f"{x.day} {x.strftime('%b %Y')}"


def count_words(text: str) -> int:
    clean = re.sub(r"^\s*(?:#+|>|\d+\.|[-*])\s*", "", text, flags=re.M).replace("**", "")
    return len(re.findall(r"[A-Za-z0-9₹][^\s]*", clean))


def key_observation(analysis, fee):
    th = analysis["themes"]
    top = th[0]
    total = analysis["counts"]["issue_reviews"]
    parts = [f"{top['short']} leads, with {top['issue_reviews']:,} of {total:,} low-rated reviews."]
    movers = [t for t in th if t["this_week_share"] > 0]
    mover = max(movers, key=lambda t: t["trend_pp"]) if movers else None
    if mover and mover["trend_pp"] >= 2:
        parts.append(f"This week {mover['short'].lower()} rose to {mover['this_week_share']}% of low-rated reviews, "
                     f"from {mover['baseline_share']}% before.")
    else:
        parts.append("No theme moved by 2 points or more this week.")
    if fee.get("chosen"):
        parts.append(f"{fee['evidence_count']} reviews tie {fee['chosen']['short']} to words like "
                     f"\"hidden\", \"not shown\" or \"deducted\".")
    return " ".join(parts)


def action_ideas(analysis, fee):
    top_keys = [t["key"] for t in analysis["themes"][:3]]
    ideas = [IDEAS[k] for k in top_keys]
    fk = fee.get("chosen", {}) and fee["chosen"]["key"]
    if fk in FEE_IDEA:
        if "charges" in top_keys:
            ideas[top_keys.index("charges")] = FEE_IDEA[fk]
        else:
            ideas[-1] = FEE_IDEA[fk]
    return ideas


def template_pulse(analysis, quotes, fee, ideas):
    w, c = analysis["window"], analysis["counts"]
    lines = [f"## {PRODUCT} Weekly Product Pulse: week ending {_dy(w['end'])}",
             f"Based on {c['reviews']:,} Play Store reviews ({_d(w['start'])} to {_dy(w['end'])}); "
             f"{c['issue_reviews']:,} rated 1-3 stars were clustered.",
             "", "**Top themes**"]
    for i, t in enumerate(analysis["themes"][:3], 1):
        lines.append(f"{i}. {t['short']}: {t['issue_reviews']} low-rated reviews ({t['share_of_issues']}%)")
    lines += ["", "**What users say**"]
    for q in quotes:
        lines.append(f"> \"{q['text']}\" ({q['rating']}★, {_d(q['date'])})")
    lines += ["", "**Key observation**", key_observation(analysis, fee), "", "**Action ideas**"]
    lines += [f"{i}. {idea}" for i, idea in enumerate(ideas, 1)]
    return "\n".join(lines)


def _numbers(text):
    return set(re.findall(r"\d+(?:[.,]\d+)*", text))


def validate_pulse(text: str, reference: str, quotes) -> list[str]:
    problems = []
    if count_words(text) > PULSE_MAX_WORDS:
        problems.append(f"over {PULSE_MAX_WORDS} words")
    for q in quotes:
        if q["text"] not in text:
            problems.append("a quote was changed or dropped")
    if re.search(r"https?://", text):
        problems.append("contains a URL")
    extra = _numbers(text) - _numbers(reference)
    if extra:
        problems.append("numbers not in the analysis: " + ", ".join(sorted(extra)[:5]))
    if not re.search(r"action ideas", text, re.I) or len(re.findall(r"^\s*\d+\.\s", text, re.M)) < 6:
        problems.append("missing themes or action ideas")
    return problems


SYSTEM = """You edit an internal weekly product note for a fintech product team.
Rewrite the DRAFT so it reads clearly and concisely. Rules:
- Keep the same five sections and headings, in order: title, Top themes, What users say, Key observation, Action ideas.
- Keep exactly 3 numbered themes and exactly 3 numbered action ideas.
- Copy every quoted user review exactly, character for character, including its rating and date.
- Do not add any number, percentage, date or fact that is not in the DRAFT. Do not add links.
- At most 230 words. Plain Markdown. No preamble, return only the note."""


def llm_pulse(draft: str):
    key = env("GROQ_API_KEY")
    if not key:
        return None
    body = json.dumps({"model": GROQ_MODEL, "temperature": 0, "max_tokens": 600,
                       "messages": [{"role": "system", "content": SYSTEM},
                                    {"role": "user", "content": "DRAFT:\n" + draft}]}).encode()
    req = urllib.request.Request(GROQ_API_URL, data=body, headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "review-pulse/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=LLM_TIMEOUT_SECONDS) as r:
            return json.load(r)["choices"][0]["message"]["content"].strip()
    except Exception:
        return None


def _shorten(q, n=22):
    words = q["text"].split()
    return q if len(words) <= n else {**q, "text": " ".join(words[:n]) + "…"}


def write_pulse(analysis, quotes, fee):
    ideas = action_ideas(analysis, fee)
    draft = template_pulse(analysis, quotes, fee, ideas)
    if count_words(draft) > PULSE_MAX_WORDS:   # keep quotes verbatim but cut long ones at a word boundary
        quotes[:] = [_shorten(q) for q in quotes]
        draft = template_pulse(analysis, quotes, fee, ideas)
    text, mode, notes = draft, "template", []
    candidate = llm_pulse(draft)
    if candidate:
        problems = validate_pulse(candidate, draft, quotes)
        if problems:
            notes = problems
        else:
            text, mode = candidate, f"llm ({GROQ_MODEL})"
    return {"markdown": text, "mode": mode, "words": count_words(text), "ideas": ideas,
            "key_observation": key_observation(analysis, fee), "llm_rejected_for": notes}


def explainer_markdown(exp) -> str:
    lines = [f"### {exp['title']}"] + [f"- {b}" for b in exp["bullets"]]
    lines += ["", "Sources: " + " · ".join(f"[{s['title']}]({s['url']})" for s in exp["sources"]),
              f"Last checked: {exp['last_checked']}"]
    return "\n".join(lines)


def doc_entry(analysis, pulse, fee, exp) -> dict:
    return {
        "date": analysis["window"]["end"],
        "top_themes": [{"theme": t["name"], "low_rated_reviews": t["issue_reviews"], "share_pct": t["share_of_issues"]}
                       for t in analysis["themes"][:3]],
        "weekly_pulse": pulse["markdown"],
        "identified_fee_issue": {"fee": fee["chosen"]["label"], "confused_reviews": fee["evidence_count"],
                                 "reviews_mentioning_fee": fee["chosen"]["mentions"]},
        "explanation_bullets": exp["bullets"],
        "source_links": [s["url"] for s in exp["sources"]],
        "last_checked": exp["last_checked"],
    }


def _plain(md: str) -> str:
    return re.sub(r"\*\*|^#+\s*", "", md, flags=re.M)


def email_draft(analysis, pulse, exp) -> dict:
    subject = f"Weekly Product Pulse + Customer Clarification — {_dy(analysis['window']['end'])}"
    body = "\n".join([
        "Hi team,", "",
        "Here is this week's product pulse from Play Store reviews, followed by a support snippet for the fee "
        "users find most confusing.", "",
        "WEEKLY PRODUCT PULSE", "", _plain(pulse["markdown"]), "",
        "SUPPORT SNIPPET (reusable)", "", exp["title"],
        *[f"- {b}" for b in exp["bullets"]], "",
        "Sources:", *[f"- {s['title']}: {s['url']}" for s in exp["sources"]],
        f"Last checked: {exp['last_checked']}", "",
        "This is a draft for review. It has not been sent.",
    ])
    return {"subject": subject, "body": body}
