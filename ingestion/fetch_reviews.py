"""Fetch recent public Google Play reviews for Groww into a CSV.

Run from the project folder:
    python ingestion/fetch_reviews.py                # last 12 weeks, ending today
    python ingestion/fetch_reviews.py --weeks 8

Uses only the Python standard library. It calls the same public endpoint the Play Store web page uses to
load its review list (newest first) and stops once reviews are older than the window.

Privacy: reviewer names and profile images are not stored. Only the review text, star rating, date,
helpful votes, app version and whether the developer replied are kept.
"""
import argparse
import csv
import json
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

APP_ID = "com.nextbillion.groww"
URL = "https://play.google.com/_/PlayStoreUi/data/batchexecute?hl=en&gl=in"
PAGE_SIZE = 200
OUT = Path(__file__).resolve().parent.parent / "data" / "reviews_raw.csv"
FIELDS = ["review_id", "date", "rating", "review_text", "thumbs_up", "app_version", "developer_replied"]


def fetch_page(token):
    tok = json.dumps(token)  # null or "token"
    inner = f'[null,null,[2,2,[{PAGE_SIZE},null,{tok}],null,[]],["{APP_ID}",7]]'
    freq = json.dumps([[["UsvDTd", inner, None, "generic"]]])
    body = urllib.parse.urlencode({"f.req": freq}).encode()
    req = urllib.request.Request(URL, data=body, headers={
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
        "User-Agent": "Mozilla/5.0 (review-pulse study project)",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        text = r.read().decode("utf-8")
    outer = json.loads(text[text.index("["):])
    data = json.loads(outer[0][2])
    reviews = data[0] or []
    next_token = data[1][1] if len(data) > 1 and data[1] and len(data[1]) > 1 else None
    return reviews, next_token


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weeks", type=int, default=12, help="window length in weeks (8-12 recommended)")
    ap.add_argument("--end", type=str, default=None, help="last day to include, YYYY-MM-DD (default: today)")
    args = ap.parse_args()

    end = date.fromisoformat(args.end) if args.end else datetime.now(timezone.utc).date()
    start = end - timedelta(weeks=args.weeks) + timedelta(days=1)
    start_ts = datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp()
    end_ts = datetime(end.year, end.month, end.day, tzinfo=timezone.utc).timestamp() + 86400

    rows, token, pages = [], None, 0
    while True:
        reviews, token = fetch_page(token)
        pages += 1
        oldest = None
        for r in reviews:
            ts = r[5][0] if r[5] else 0
            oldest = ts
            if not r[4] or ts >= end_ts or ts < start_ts:
                continue
            rows.append({
                "review_id": r[0],
                "date": datetime.fromtimestamp(ts, timezone.utc).date().isoformat(),
                "rating": r[2],
                "review_text": " ".join(r[4].split()),
                "thumbs_up": r[6] or 0,
                "app_version": r[10] or "",
                "developer_replied": "yes" if r[7] else "no",
            })
        print(f"page {pages}: {len(reviews)} reviews, kept {len(rows)} so far")
        if not token or not reviews or (oldest is not None and oldest < start_ts) or pages >= 200:
            break
        time.sleep(0.5)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"Saved {len(rows)} reviews from {start} to {end} -> {OUT}")


if __name__ == "__main__":
    main()
