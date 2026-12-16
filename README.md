# Review Pulse: Groww reviews to a weekly pulse and a fee explainer

A small workflow that reads recent public Groww Play Store reviews, finds the main product issues and the fee users
misunderstand most, writes an internal **weekly product pulse** and a **fee explainer** for support, and then, only
after a person approves, logs both to a **Google Doc** and creates a **Gmail draft** through an MCP server.

NextLeap milestone: *Review intelligence + MCP workflow*. Product: **Groww** (same as the Milestone 4 FAQ assistant).

- **Live app:** https://milestone5-cp4w.vercel.app (MCP endpoint: `https://milestone5-cp4w.vercel.app/api/mcp`)
- **Code:** https://github.com/sarathk31/milestone_5
- **Outputs from the real run:** [`outputs/weekly_pulse.md`](outputs/weekly_pulse.md) · [`outputs/fee_explainer.md`](outputs/fee_explainer.md) · [`outputs/doc_entry.json`](outputs/doc_entry.json) · [`outputs/email_draft.txt`](outputs/email_draft.txt)
- **Reviews:** [`data/reviews_raw.csv`](data/reviews_raw.csv) (full, 11,059 rows) · [`data/reviews_sample.csv`](data/reviews_sample.csv) (sample)
- **Approved actions:** [Google Doc entry](docs/doc_entry_screenshot.png) · [Gmail draft](docs/email_draft_screenshot.png) (created after approval, not sent)
- **Sources:** [`docs/sources.md`](docs/sources.md) · **Google setup:** [`docs/google_setup.md`](docs/google_setup.md)

## What the run found (7 Sep to 29 Nov 2026)

11,059 reviews (average 4.42★). 2,720 have five or more words; 1,105 of those are rated 1-3★ and drive the ranking.

| # | Theme | Low-rated reviews | Share | This week vs before |
|---|---|---|---|---|
| 1 | Customer support and account servicing | 198 | 17.9% | -4.5 pts |
| 2 | Trading reliability: lag, glitches and order execution | 178 | 16.1% | -2.6 pts |
| 3 | Charges and brokerage transparency | 132 | 11.9% | +3.4 pts |
| 4 | App experience and feature requests | 122 | 11.0% | +7.2 pts |
| 5 | Money movement: withdrawals, deposits and US stocks | 90 | 8.1% | +3.1 pts |

About a third of low-rated reviews match no theme (one-line "worst app" reviews, non-English text, and one-off
topics such as privacy or IPO refunds). They are counted and shown, not forced into a theme.

### Fee issue identified from the reviews
**Brokerage, DP and other charges deducted on stock trades.** 96 low-rated reviews mention these charges, and 17 of
them pair the charge with a confusion signal ("hidden", "not clearly displayed", "deducted", "realised", "contract
note"). The pattern: users see brokerage, the DP charge on selling, and taxes only after the trade, in the end-of-day
bill or contract note, so small profits shrink or turn into losses. For example (3★, 9 Nov 2026):

> "Whenever I sell stocks, the per-order charges and other deductions are not clearly displayed. Customers should be
> able to see the complete brokerage, transaction charges, taxes, and total deductions before confirming every order."

The explainer states what is charged (brokerage ₹20 or 0.1%, DP charge ₹20 per sell order, STT, stamp duty, GST)
and where to see it, using only Groww's pricing and help pages and the CDSL tariff page, checked on 30 Nov 2026.

## How it works

```
reviews CSV ──► clean ──► themes (≤5, seeded patterns) ──► rank by 1-3★ volume ──► top 3 + quotes
                     └──► fee detection (fee terms × confusion signals, 1-3★ only)
                                    │
                                    ▼
             weekly pulse (≤250 words)   +   fee explainer (≤6 bullets, 2 official links, "Last checked")
                                    │
                                    ▼
                       doc entry {date, top_themes, weekly_pulse, identified_fee_issue,
                                  explanation_bullets, source_links} + email draft
                                    │
                    ┌───────────────┴──── APPROVAL GATE (human) ────┐
                    ▼                                               ▼
     MCP tools/call append_to_doc (Google Docs)      MCP tools/call create_email_draft (Gmail, no send)
```

| Step | Code | Notes |
|---|---|---|
| Fetch reviews | `ingestion/fetch_reviews.py` | Public Play Store endpoint, newest first, 8-12 week window. No reviewer names stored. |
| Themes | `pulse/themes.py` | Seed patterns (English and common Hinglish spellings) chosen after reading 300 random reviews; each review goes to its best-matching theme; distinctive words per theme (log-odds) are shown so the clusters can be checked. |
| Quotes | `pulse/themes.py` | Verbatim, 1-3★, 12-45 words, mostly English, no personal data; ranked by helpful votes. One per top theme. |
| Fee issue | `pulse/fees.py` | Counts only 1-3★ reviews where a fee term and a confusion signal appear together, so price complaints and praise ("no hidden fees") don't count. |
| Pulse | `pulse/writer.py` | Template always works. With `GROQ_API_KEY`, an LLM may reword it, but the result is used only if it stays ≤250 words, keeps all quotes word for word and adds no new numbers or links. |
| Explainer | `pulse/fees.py` | Facts from official pages only. Reviews choose the topic; they never supply facts. |
| MCP server | `pulse/mcp_server.py`, `api/mcp.py` | JSON-RPC 2.0 (`initialize`, `tools/list`, `tools/call`) over Streamable HTTP at `/api/mcp`. Tools: `append_to_doc`, `create_email_draft`. |
| MCP client | `pulse/orchestrator.py` | After approval, calls the tools with the same JSON-RPC messages; the exchange is shown in the app with tokens redacted. |
| Google | `pulse/google_tools.py` | Docs API append and Gmail API draft over REST (standard library). Scopes: `documents`, `gmail.compose`. |

## Where the MCP approval happens

Step 5 of the app, **Approve & publish**:

1. The app shows both pending actions and their exact payloads (step 4 has the pulse, explainer, doc entry and email).
2. The reviewer enters their name, ticks "I reviewed…", enters the approval passcode (required when Google is
   connected) and clicks **Approve and run MCP actions**.
3. `/api/approve` issues one signed token per tool, bound to the SHA-256 of that tool's exact arguments and valid for
   10 minutes (`pulse/approval.py`).
4. The orchestrator calls `tools/call` with each token. The MCP server checks the token before doing anything.

The MCP server refuses a write without a valid token, with an edited payload, with a token issued for the other
tool, or after expiry. **Test the gate** in the app calls both tools without approval and shows the refusal. The
email is only ever a draft; nothing is sent.

Without Google credentials the app runs in **dry run**: the same approval and MCP calls happen, and the tools return
a preview of what they would write.

## Run locally

Python 3.10+; no packages are needed to run the app.

```bash
python ingestion/fetch_reviews.py --end 2026-11-29   # optional: refresh data/reviews_raw.csv
python export_outputs.py                             # writes outputs/ and data/reviews_sample.csv
python dev_server.py                                 # open http://localhost:8000
pip install pytest && python -m pytest -q            # 24 tests
```

To connect Google Docs and Gmail, follow [`docs/google_setup.md`](docs/google_setup.md) and put the values in a `.env`
file (see `.env.example`).

## Deploy to Vercel
Push this folder to GitHub, import it in Vercel with Framework Preset **Other**, and add the environment variables
from `docs/google_setup.md` (`GROQ_API_KEY` is optional). `vercel.json` already sets `"framework": null`.

## Privacy and safety
- Reviewer names are not collected. Quotes containing phone numbers, emails, PAN, Aadhaar-like or long account numbers are excluded.
- Uploaded CSVs are processed in memory and not stored. No request logging.
- Secrets are read from environment variables only. Approval tokens never appear in the app's MCP log.
- The Google scopes are limited to Docs and Gmail drafts; the app has no code path that sends email.

## Limitations
- Theme rules are hand-built from a sample, so new topics (for example a new product launch) need new patterns. About a third of low-rated reviews stay unclassified.
- Hindi and other non-English reviews are partly matched through common Hinglish spellings only.
- "This week" is the last 7 days of the window (723 reviews), so week-on-week moves are noisy.
- Fee facts were checked on 30 Nov 2026 and do not update automatically.
- Play Store reviews are a skewed sample: unhappy users write longer reviews, and most 5★ reviews are one-liners.

This is an independent study prototype. It is not affiliated with Groww and has no access to any Groww account.
