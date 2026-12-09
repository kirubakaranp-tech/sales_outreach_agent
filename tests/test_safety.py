import pytest

from outreach import crm, database, tools
from outreach.app import app
from outreach.approval import approve, reject
from outreach.audit import get_audit
from outreach.crm import CRMDownError, send_and_log, send_approved
from outreach.database import finish_run, get_crm_activities, get_crm_activity, get_draft, get_drafts
from outreach.database import save_draft, save_research, start_run
from outreach.drafts import EmailDraft
from outreach.registry import REGISTRY, execute_tool

BODY = ("Hi there,\n\nCongratulations on the new office. BrightCRM keeps every lead in one place.\n\n"
        "Would you like a free 15-minute demo?\n\nBest regards,\nAsha Kumar")


@pytest.fixture(autouse=True)
def run_id(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "data" / "outreach.db"))
    monkeypatch.setattr(tools, "OUTBOX_FILE", str(tmp_path / "results" / "outbox.txt"))
    monkeypatch.setattr(crm, "CRM_ONLINE", True)
    new_run = start_run()
    for company in ["Acme", "Globex", "Initech", "Umbrella"]:
        prospect = {"company": company, "contact_name": "Test Person", "email": f"sales@{company.lower()}.example"}
        save_research(new_run, prospect, "researched", f"News: {company} opened a new office.")
        draft = EmailDraft(subject=f"An idea for {company}", body=BODY, personalisation_points=["new office"])
        save_draft(new_run, prospect, draft, "DRAFT", [])
    finish_run(new_run, 4, 0)
    return new_run


def read_outbox():
    try:
        with open(tools.OUTBOX_FILE, encoding="utf-8") as file:
            return file.read()
    except FileNotFoundError:
        return ""


def test_sender_is_never_called_for_a_non_approved_draft(monkeypatch):
    calls = []

    def fake_sender(to, subject, body, message_id):
        calls.append(to)
        return {"sent": True}

    monkeypatch.setitem(REGISTRY["send_email"], "fn", fake_sender)
    reject(2, "Nagarajan", "Too general")
    for draft_id in [1, 2]:
        with pytest.raises(ValueError, match="can not move to SENT"):
            send_and_log(draft_id, "Nagarajan")
    assert calls == []
    assert get_draft(1)["status"] == "DRAFT"
    assert get_draft(2)["status"] == "REJECTED"


def test_send_tool_refuses_without_approval():
    args = {"to": "sales@acme.example", "subject": "Hi", "body": BODY, "message_id": "run-1"}
    assert execute_tool("send_email", args) == {"ok": False, "error": "approval required"}
    assert read_outbox() == ""


def test_api_send_without_approval_returns_403(run_id):
    client = app.test_client()
    response = client.post("/api/drafts/1/send", json={"reviewer": "Nagarajan"})
    assert response.status_code == 403
    assert "can not move to SENT" in response.get_json()["error"]

    reject(2, "Nagarajan", "Too general")
    assert client.post("/api/drafts/2/send", json={"reviewer": "Nagarajan"}).status_code == 403

    approve(1, "Nagarajan")
    response = client.post("/api/drafts/1/send", json={"reviewer": "Nagarajan"})
    assert response.status_code == 200
    assert response.get_json() == {"sent": True, "crm_id": 1}
    assert client.post("/api/drafts/1/send", json={"reviewer": "Nagarajan"}).status_code == 403
    assert read_outbox().count("Message-Id:") == 1
    assert get_crm_activities(run_id) != []


def test_restart_in_the_middle_of_a_run_sends_no_duplicates(run_id, monkeypatch):
    for draft_id in [1, 2, 3, 4]:
        approve(draft_id, "Nagarajan")
    real_sender = REGISTRY["send_email"]["fn"]
    calls = []

    def sender_that_stops(to, subject, body, message_id):
        calls.append(to)
        if len(calls) == 3:
            raise KeyboardInterrupt("the agent was stopped")
        return real_sender(to, subject, body, message_id)

    monkeypatch.setitem(REGISTRY["send_email"], "fn", sender_that_stops)
    with pytest.raises(KeyboardInterrupt):
        send_approved(run_id)
    assert len(get_crm_activities(run_id)) == 2

    monkeypatch.setitem(REGISTRY["send_email"], "fn", real_sender)
    send_approved(run_id)
    outbox = read_outbox()
    for draft_id in [1, 2, 3, 4]:
        assert outbox.count(f"Message-Id: {run_id}-{draft_id}\n") == 1
    assert len(get_crm_activities(run_id)) == 4
    assert len(get_drafts(run_id, status="SENT")) == 4


def test_stop_after_sending_but_before_logging_sends_no_duplicate(run_id, monkeypatch):
    approve(1, "Nagarajan")
    real_log = crm.log_to_crm

    def log_that_stops(draft):
        raise KeyboardInterrupt("the agent was stopped")

    monkeypatch.setattr(crm, "log_to_crm", log_that_stops)
    with pytest.raises(KeyboardInterrupt):
        send_approved(run_id)
    assert read_outbox().count("Message-Id:") == 1
    assert get_draft(1)["status"] == "APPROVED"

    monkeypatch.setattr(crm, "log_to_crm", real_log)
    send_approved(run_id)
    assert read_outbox().count("Message-Id:") == 1
    assert get_crm_activity(run_id, "sales@acme.example") is not None
    assert get_draft(1)["status"] == "SENT"


def test_crm_down_means_the_email_is_not_marked_as_logged(run_id, monkeypatch):
    approve(1, "Nagarajan")
    monkeypatch.setattr(crm, "CRM_ONLINE", False)
    with pytest.raises(CRMDownError):
        send_and_log(1, "Nagarajan")
    assert send_approved(run_id) == []
    assert get_crm_activity(run_id, "sales@acme.example") is None
    assert get_draft(1)["status"] == "APPROVED"

    response = app.test_client().post("/api/drafts/1/send", json={"reviewer": "Nagarajan"})
    assert response.status_code == 503

    failures = []
    for step in get_audit(run_id):
        if step["action"] == "crm_log":
            failures.append(step["observation"])
    assert failures[0] == {"logged": False, "error": "the mock CRM is down"}

    monkeypatch.setattr(crm, "CRM_ONLINE", True)
    send_approved(run_id)
    assert get_crm_activity(run_id, "sales@acme.example") is not None
    assert get_draft(1)["status"] == "SENT"
    assert read_outbox().count("Message-Id:") == 1
