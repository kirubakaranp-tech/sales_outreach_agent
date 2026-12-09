import pytest

from outreach import audit, crm, prospects, registry, report, tools
from outreach.app import app
from outreach.approval import approve, edit_and_approve, reject
from outreach.audit import get_audit
from outreach.crm import CRMDownError, crm_summary, log_to_crm, send_and_log, send_approved
from outreach.database import get_crm_activities, get_crm_activity, get_draft, get_drafts
from outreach.drafts import run_drafts
from outreach.registry import REGISTRY
from outreach.research import run_research
from tests.helpers import BODY, good_llm, make_drafts

COMPANIES = ["Acme", "Globex", "Initech", "Umbrella", "Stark"]


def outbox():
    try:
        with open(tools.OUTBOX_FILE, encoding="utf-8") as file:
            return file.read()
    except FileNotFoundError:
        return ""


def test_sender_is_never_called_for_a_non_approved_draft(monkeypatch):
    calls = []
    monkeypatch.setitem(REGISTRY["send_email"], "fn", lambda **args: calls.append(args))
    make_drafts(["Acme", "Globex"])
    reject(2, "Nagarajan", "Too general")
    for draft_id in [1, 2]:
        with pytest.raises(ValueError, match="can not move to SENT"):
            send_and_log(draft_id, "Nagarajan")
    assert calls == []


def test_api_send_without_approval_returns_403():
    make_drafts(["Acme"])
    client = app.test_client()
    response = client.post("/api/drafts/1/send", json={"reviewer": "Nagarajan"})
    assert response.status_code == 403
    assert client.post("/api/drafts/1/send", json={"reviewer": None}).status_code == 403
    approve(1, "Nagarajan")
    assert client.post("/api/drafts/1/send", json={"reviewer": "Nagarajan"}).get_json() == {"sent": True, "crm_id": 1}
    assert client.post("/api/drafts/1/send", json={"reviewer": "Nagarajan"}).status_code == 403
    assert outbox().count("Message-Id:") == 1


def test_restart_in_the_middle_of_a_run_sends_no_duplicates(monkeypatch):
    run_id = make_drafts(COMPANIES[:4])
    for draft_id in [1, 2, 3, 4]:
        approve(draft_id, "Nagarajan")
    real_sender = REGISTRY["send_email"]["fn"]

    def sender_that_stops(**args):
        if "sales@initech" in args["to"]:
            raise KeyboardInterrupt("the agent was stopped")
        return real_sender(**args)

    monkeypatch.setitem(REGISTRY["send_email"], "fn", sender_that_stops)
    with pytest.raises(KeyboardInterrupt):
        send_approved(run_id)
    monkeypatch.setitem(REGISTRY["send_email"], "fn", real_sender)
    send_approved(run_id)
    for draft_id in [1, 2, 3, 4]:
        assert outbox().count(f"Message-Id: {run_id}-{draft_id}\n") == 1
    assert len(get_drafts(run_id, status="SENT")) == 4


def test_stop_after_sending_but_before_logging_sends_no_duplicate(monkeypatch):
    run_id = make_drafts(["Acme"])
    approve(1, "Nagarajan")
    real_log = crm.log_to_crm

    def log_that_stops(draft):
        raise KeyboardInterrupt("the agent was stopped")

    monkeypatch.setattr(crm, "log_to_crm", log_that_stops)
    with pytest.raises(KeyboardInterrupt):
        send_approved(run_id)
    monkeypatch.setattr(crm, "log_to_crm", real_log)
    send_approved(run_id)
    assert outbox().count("Message-Id:") == 1
    assert get_draft(1)["status"] == "SENT"


def test_crm_down_means_the_email_is_not_marked_as_logged(monkeypatch):
    run_id = make_drafts(["Acme"])
    approve(1, "Nagarajan")
    monkeypatch.setattr(crm, "CRM_ONLINE", False)
    with pytest.raises(CRMDownError):
        send_and_log(1, "Nagarajan")
    assert app.test_client().post("/api/drafts/1/send", json={"reviewer": "Nagarajan"}).status_code == 503
    assert get_crm_activity(run_id, "sales@acme.example") is None
    assert get_draft(1)["status"] == "APPROVED"
    assert [step["action"] for step in get_audit(run_id)].count("crm_log") == 2

    monkeypatch.setattr(crm, "CRM_ONLINE", True)
    send_approved(run_id)
    assert get_draft(1)["status"] == "SENT"
    assert outbox().count("Message-Id:") == 1


def test_crm_3_approved_1_rejected_1_edited_and_no_duplicates():
    run_id = make_drafts(COMPANIES)
    for draft_id in [1, 2, 3]:
        approve(draft_id, "Nagarajan")
    reject(4, "Nagarajan", "Too general")
    edited_body = BODY.replace("Would you like", "Would you and your team like")
    edit_and_approve(5, "Nagarajan", "A short idea for Stark", edited_body)
    send_approved(run_id)
    send_approved(run_id)
    assert crm_summary(run_id) == ["Approved 3 -> sent + logged 3 rows", "Rejected 1 -> no CRM row",
                                   "Edited 1 -> logged with edited body"]
    assert log_to_crm(get_draft(1)) is None
    assert len(get_crm_activities(run_id)) == 4
    assert get_crm_activity(run_id, "sales@stark.example")["body"] == edited_body
    crm_ids = [step["observation"]["crm_id"] for step in get_audit(run_id) if step["action"] == "send_email"]
    assert crm_ids == [1, 2, 3, 4]


def test_rate_limit_per_user(capsys):
    for number in range(3):
        assert run_research("asha") is not None
    assert run_research("asha") is None
    assert "Rate limit: asha already started 3 runs" in capsys.readouterr().out
    assert run_research("ravi") is not None
    assert get_audit("rate_limited")[0]["observation"] == {"allowed": False, "recent_runs": 3}


def test_run_summary_report():
    run_id = run_research("asha")["run_id"]
    run_drafts(run_id, good_llm)
    approve(1, "Nagarajan")
    send_approved(run_id)
    text = report.main(run_id)
    for row in ["| Prospects | 10 |", "| Researched | 9 |", "| LLM calls | 8 |", "| Tokens | 1200 |",
                "| Cost (USD) | $0.0008 |", "| Drafts written | 8 |", "| Drafts blocked by guards | 1 |",
                "| Approved | 1 |", "| Sent (mock) | 1 |", "| CRM rows | 1 |"]:
        assert row in text


def test_command_line_outputs(capsys):
    prospects.main()
    registry.main()
    run_id = make_drafts(["Acme"])
    approve(1, "Nagarajan")
    crm.main(run_id)
    crm.main(run_id)
    audit.main(run_id)
    output = capsys.readouterr().out
    for text in ["Loaded 10 prospects (1 invalid row skipped)", "search_company('Acme') -> {'news':",
                 "Approved 1 -> sent + logged 1 rows", "Nothing new to send.", "Saved the audit trail"]:
        assert text in output
