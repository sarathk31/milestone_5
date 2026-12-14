import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pulse import approval, fees, mcp_server, orchestrator, themes, workflow, writer  # noqa: E402
from pulse.reviews import load_csv, parse_csv  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "reviews_small.csv"


@pytest.fixture(autouse=True)
def no_secrets(monkeypatch):
    for k in ("GROQ_API_KEY", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN", "GOOGLE_DOC_ID",
              "APPROVAL_SECRET", "APPROVAL_PASSCODE"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture
def result():
    return workflow.run(load_csv(FIXTURE))


# ---------- Step 1: review intelligence ----------
def test_csv_requires_columns():
    with pytest.raises(ValueError):
        parse_csv("id,text\n1,hello")


def test_duplicates_and_empty_rows_dropped():
    rows = parse_csv("review_id,date,rating,review_text\na,2026-11-01,1,slow app lag\na,2026-11-01,1,slow app lag\nb,2026-11-01,5,\n")
    assert len(rows) == 1


def test_at_most_five_themes_and_three_top(result):
    assert len(result["analysis"]["themes"]) <= 5
    top = result["analysis"]["themes"][:3]
    assert [t["issue_reviews"] for t in top] == sorted([t["issue_reviews"] for t in top], reverse=True)


@pytest.mark.parametrize("text,theme", [
    ("the app lags and my order was not executed in time", "reliability"),
    ("brokerage charges are too high and hidden", "charges"),
    ("withdrawal takes 5 days to reach my bank account", "money"),
    ("customer care never responds to my ticket", "support"),
    ("please add more indicators to the chart", "experience"),
    ("brokrage bahut jyada hai", "charges"),
])
def test_theme_assignment(text, theme):
    assert themes.assign(text)[0] == theme


def test_three_real_quotes_verbatim(result):
    source = {r.text for r in load_csv(FIXTURE)}
    assert len(result["quotes"]) == 3
    for q in result["quotes"]:
        assert q["text"] in source and q["rating"] <= 3


def test_quotes_exclude_personal_data():
    r = parse_csv("review_id,date,rating,review_text\nx,2026-11-01,1,"
                  "my ticket number 27954064 is still open and customer support has not replied to me for weeks now\n")[0]
    assert r.has_pii and not themes.is_quotable(r)


# ---------- Fee detection ----------
def test_fee_issue_comes_from_reviews(result):
    assert result["fee"]["chosen"]["key"] == "trade_charges"
    assert result["fee"]["evidence_count"] >= 5


def test_price_complaint_is_not_confusion():
    rows = parse_csv("review_id,date,rating,review_text\n" + "\n".join(
        f"r{i},2026-11-01,1,brokerage is too high compared to other apps" for i in range(10)))
    out = fees.detect(rows)
    assert out["chosen"] is None   # complaints without a confusion signal don't count


# ---------- Step 2: weekly pulse ----------
def test_pulse_within_250_words_with_sections(result):
    md = result["pulse"]["markdown"]
    assert writer.count_words(md) <= 250
    for h in ("Top themes", "What users say", "Key observation", "Action ideas"):
        assert h in md
    assert len(result["pulse"]["ideas"]) == 3


def test_validator_rejects_invented_numbers_and_changed_quotes(result):
    md, quotes = result["pulse"]["markdown"], result["quotes"]
    assert writer.validate_pulse(md, md, quotes) == []
    assert any("numbers" in p for p in writer.validate_pulse(md + "\nChurn rose 37%.", md, quotes))
    assert any("quote" in p for p in writer.validate_pulse(md.replace(quotes[0]["text"][:20], "Users said"), md, quotes))


# ---------- Step 3: fee explainer ----------
def test_explainer_rules(result):
    e = result["explainer"]
    assert 1 <= len(e["bullets"]) <= 6
    assert len(e["sources"]) == 2
    assert all(s["url"].startswith(("https://groww.in/", "https://www.cdslindia.com/")) for s in e["sources"])
    assert "Last checked:" in result["explainer_markdown"]
    assert not any(w in " ".join(e["bullets"]).lower() for w in ("should invest", "recommend", "best"))


# ---------- MCP + approval gating ----------
def test_doc_entry_has_required_fields(result):
    assert set(result["doc_entry"]) >= {"date", "top_themes", "weekly_pulse", "identified_fee_issue",
                                        "explanation_bullets", "source_links"}


def test_email_subject_and_no_send(result):
    assert result["email"]["subject"].startswith("Weekly Product Pulse + Customer Clarification — ")
    assert "not been sent" in result["email"]["body"]


def test_tools_refuse_without_approval(result):
    out = orchestrator.publish(result["doc_entry"], result["email"], {})
    assert out["doc"]["status"] == "approval_required" and out["email"]["status"] == "approval_required"


def test_tools_run_after_approval_dry_run(result):
    tok = orchestrator.approve(result["doc_entry"], result["email"], "tester")
    out = orchestrator.publish(result["doc_entry"], result["email"], tok)
    assert out["doc"]["status"] == "dry_run" and out["email"]["status"] == "dry_run"
    log = json.dumps(out["mcp_log"], ensure_ascii=False)
    assert tok["append_to_doc"] not in log and tok["create_email_draft"] not in log   # tokens are redacted


def test_edit_after_approval_is_refused(result):
    tok = orchestrator.approve(result["doc_entry"], result["email"], "tester")
    edited = {**result["email"], "body": result["email"]["body"] + " PS"}
    out = orchestrator.publish(result["doc_entry"], edited, tok)
    assert out["email"]["status"] == "approval_required"


def test_token_for_one_tool_cannot_be_used_for_another(result):
    tok = orchestrator.approve(result["doc_entry"], result["email"], "tester")
    swapped = {"append_to_doc": tok["create_email_draft"], "create_email_draft": tok["append_to_doc"]}
    out = orchestrator.publish(result["doc_entry"], result["email"], swapped)
    assert out["doc"]["status"] == "approval_required"


def test_mcp_protocol_basics():
    init = mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["capabilities"]["tools"] is not None
    names = {t["name"] for t in mcp_server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]}
    assert names == {"append_to_doc", "create_email_draft"}
    assert mcp_server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert mcp_server.handle({"jsonrpc": "2.0", "id": 3, "method": "nope"})["error"]["code"] == -32601


def test_passcode_required_when_google_connected(monkeypatch):
    for k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN", "GOOGLE_DOC_ID"):
        monkeypatch.setenv(k, "x")
    assert approval.passcode_ok("")[0] is False
    monkeypatch.setenv("APPROVAL_PASSCODE", "1234")
    assert approval.passcode_ok("1234")[0] is True and approval.passcode_ok("0000")[0] is False
