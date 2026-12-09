import pytest

from outreach import database, tools
from outreach.app import app
from outreach.approval import approve, edit_and_approve, reject
from outreach.audit import get_audit
from outreach.crm import send_and_log
from outreach.database import finish_run, get_decisions, get_draft, save_draft, save_research, start_run
from outreach.drafts import EmailDraft
from outreach.registry import execute_tool

BODY = ("Hi there,\n\nCongratulations on the new office. BrightCRM keeps every lead in one place.\n\n"
        "Would you like a free 15-minute demo?\n\nBest regards,\nAsha Kumar")
NEW_BODY = BODY.replace("Would you like", "Would you and your team like")


@pytest.fixture(autouse=True)
def two_drafts(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "data" / "outreach.db"))
    monkeypatch.setattr(tools, "OUTBOX_FILE", str(tmp_path / "results" / "outbox.txt"))
    run_id = start_run()
    for company in ["Acme", "Globex"]:
        prospect = {"company": company, "contact_name": "Test Person", "email": f"sales@{company.lower()}.example"}
        save_research(run_id, prospect, "researched", f"News: {company} opened a new office.")
        draft = EmailDraft(subject=f"An idea for {company}", body=BODY, personalisation_points=["new office"])
        save_draft(run_id, prospect, draft, "DRAFT", [])
    finish_run(run_id, 2, 0)


@pytest.fixture
def client():
    return app.test_client()


def test_approve_saves_reviewer_time_and_reason():
    approve(1, "Nagarajan", "looks good")
    assert get_draft(1)["status"] == "APPROVED"
    decision = get_decisions(1)[0]
    assert decision["reviewer"] == "Nagarajan"
    assert decision["reason"] == "looks good"
    assert decision["created_at"] != ""


def test_edit_and_approve():
    with pytest.raises(ValueError):
        edit_and_approve(1, "Nagarajan", "A short idea for Acme", "Too short")
    assert get_draft(1)["status"] == "DRAFT"

    edit_and_approve(1, "Nagarajan", "A short idea for Acme", NEW_BODY, "clearer question")
    draft = get_draft(1)
    assert draft["status"] == "APPROVED"
    assert draft["body"] == NEW_BODY
    assert get_decisions(1)[0]["action"] == "edited and approved"


def test_reject_needs_a_reason_and_a_reviewer():
    with pytest.raises(ValueError, match="reason"):
        reject(1, "Nagarajan", "")
    with pytest.raises(ValueError, match="reviewer"):
        reject(1, "", "Too general")
    reject(1, "Nagarajan", "Too general")
    assert get_draft(1)["status"] == "REJECTED"
    assert get_decisions(1)[0]["reason"] == "Too general"


def test_only_approved_emails_can_be_sent():
    with pytest.raises(ValueError, match="can not move to SENT"):
        send_and_log(1, "Nagarajan")
    reject(2, "Nagarajan", "Wrong person")
    with pytest.raises(ValueError, match="can not move to SENT"):
        send_and_log(2, "Nagarajan")
    approve(1, "Nagarajan")
    send_and_log(1, "Nagarajan")
    assert get_draft(1)["status"] == "SENT"


def test_send_email_tool_needs_approval():
    args = {"to": "sales@acme.example", "subject": "Hi", "body": "Hello", "message_id": "test-1"}
    assert execute_tool("send_email", args) == {"ok": False, "error": "approval required"}
    assert execute_tool("send_email", args, approved=True)["ok"] is True


def test_decisions_are_in_the_audit_trail():
    approve(1, "Nagarajan")
    reject(2, "Nagarajan", "Too general")
    changes = []
    for step in get_audit("run_2026_001"):
        if step["step"] == "status_change":
            changes.append(step["observation"]["to"])
    assert changes == ["APPROVED", "REJECTED"]


def test_list_page(client):
    page = client.get("/").get_data(as_text=True)
    for text in ["Acme", "Research summary", "News: Acme opened a new office.", "An idea for Acme",
                 "Approve", "Edit and Approve", "Reject"]:
        assert text in page


def test_approve_and_reject_buttons(client):
    client.post("/drafts/1/decide", data={"reviewer": "Nagarajan", "reason": "", "action": "approve"})
    assert get_draft(1)["status"] == "APPROVED"

    response = client.post("/drafts/2/decide", data={"reviewer": "Nagarajan", "reason": "", "action": "reject"},
                           follow_redirects=True)
    assert "please write a reason to reject" in response.get_data(as_text=True)

    client.post("/drafts/2/decide", data={"reviewer": "Nagarajan", "reason": "Too general", "action": "reject"})
    page = client.get("/?status=REJECTED").get_data(as_text=True)
    assert "Rejected by Nagarajan" in page
    assert "Too general" in page


def test_edit_view(client):
    page = client.get("/drafts/1/edit").get_data(as_text=True)
    assert 'value="An idea for Acme"' in page
    form = {"reviewer": "Nagarajan", "subject": "A short idea for Acme", "body": NEW_BODY, "reason": ""}
    client.post("/drafts/1/edit", data=form)
    assert get_draft(1)["body"] == NEW_BODY


def test_send_button(client):
    approve(1, "Nagarajan")
    client.post("/drafts/1/send", data={"reviewer": "Nagarajan"})
    page = client.get("/?status=SENT").get_data(as_text=True)
    assert "Sent by Nagarajan" in page
    assert "Logged in the CRM as row 1" in page
