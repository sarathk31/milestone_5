"""Write the submission files from a real run of the workflow on data/reviews_raw.csv.

    python export_outputs.py

Creates in outputs/: weekly_pulse.md, fee_explainer.md, doc_entry.json, email_draft.txt, analysis.json,
and data/reviews_sample.csv (the 3 quoted reviews, the fee evidence, and a dated random sample).
"""
import csv
import json
import random
from pathlib import Path

from config.settings import REVIEWS_CSV
from pulse import workflow
from pulse.reviews import load_csv

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"


def main():
    reviews = load_csv(REVIEWS_CSV)
    r = workflow.run(reviews)
    OUT.mkdir(exist_ok=True)
    (OUT / "weekly_pulse.md").write_text(r["pulse"]["markdown"] + "\n", encoding="utf-8")
    (OUT / "fee_explainer.md").write_text(r["explainer_markdown"] + "\n", encoding="utf-8")
    (OUT / "doc_entry.json").write_text(json.dumps(r["doc_entry"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (OUT / "email_draft.txt").write_text(f"Subject: {r['email']['subject']}\n\n{r['email']['body']}\n", encoding="utf-8")
    slim = {k: r[k] for k in ("analysis", "quotes", "fee")}
    (OUT / "analysis.json").write_text(json.dumps(slim, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    keep = {q["review_id"] for q in r["quotes"]} | {q["review_id"] for q in r["fee"]["examples"]}
    rng = random.Random(7)
    pool = [x for x in reviews if x.review_id not in keep and x.words >= 5]
    sample = [x for x in reviews if x.review_id in keep] + rng.sample(pool, min(150, len(pool)))
    sample.sort(key=lambda x: x.day, reverse=True)
    with (ROOT / "data" / "reviews_sample.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["review_id", "date", "rating", "review_text", "thumbs_up", "app_version"])
        for x in sample:
            w.writerow([x.review_id, x.day.isoformat(), x.rating, x.text, x.thumbs_up, x.app_version])

    a = r["analysis"]
    print(f"{a['counts']['reviews']} reviews, {a['window']['start']} to {a['window']['end']}")
    for i, t in enumerate(a["themes"], 1):
        print(f"  {i}. {t['short']}: {t['issue_reviews']} low-rated ({t['share_of_issues']}%), trend {t['trend_pp']:+} pts, terms {t['top_terms']}")
    print("Fee issue:", r["fee"]["chosen"]["label"], f"({r['fee']['evidence_count']} confused reviews)")
    print("Pulse:", r["pulse"]["words"], "words, mode", r["pulse"]["mode"])
    print("Wrote outputs/ and data/reviews_sample.csv")


if __name__ == "__main__":
    main()
