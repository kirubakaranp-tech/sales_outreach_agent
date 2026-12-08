import pytest

from outreach import database, tools
from outreach.app import app
from outreach.approval import approve, edit_and_approve, list_drafts, reject
from outreach.audit import get_audit
from outreach.crm import send_and_log
from outreach.database import (count_by_status, finish_run, get_decisions, get_draft, save_draft, save_research,
                               start_run)
from outreach.drafts import EmailDraft
from outreach.registry import execute_tool

BODY = ("Hi Ravi,\n\nCongratulations on the new office. BrightCRM keeps every lead in one place.\n\n"
        "Would you like a free 15-minute demo?\n\nBest regards,\nAsha Kumar")
LONGER_BODY = BODY.replace("Would you like", "Would you and your team like")


@pytest.fixture(autouse=True)
def two_drafts(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "data" / "outreach.db"))
    monkeypatch.setattr(tools, "OUTBOX_FILE", str(tmp_path / "results" / "outbox.txt"))
    run_id = start_run()
    for company, contact in [("Acme", "Ravi Menon"), ("Globex", "Meera Iyer")]:
        prospect = {"company": company, "contact_name": contact, "email": f"sales@{company.lower()}.example"}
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
    assert decision["action"] == "approved"
    assert decision["status"] == "APPROVED"
    assert decision["reviewer"] == "Nagarajan"
    assert decision["reason"] == "looks good"
    assert decision["created_at"] != ""


def test_edit_and_approve_saves_the_new_text():
    edit_and_approve(1, "Nagarajan", "A short idea for Acme", LONGER_BODY, "made the question clearer")
    draft = get_draft(1)
    assert draft["status"] == "APPROVED"
    assert draft["subject"] == "A short idea for Acme"
    assert draft["body"] == LONGER_BODY
    assert get_decisions(1)[0]["action"] == "edited and approved"


def test_a_bad_edit_changes_nothing():
    with pytest.raises(ValueError, match="body"):
        edit_and_approve(1, "Nagarajan", "A short idea for Acme", "Too short")
    draft = get_draft(1)
    assert draft["status"] == "DRAFT"
    assert draft["subject"] == "An idea for Acme"
    assert get_decisions(1) == []


def test_reject_needs_a_reason():
    with pytest.raises(ValueError, match="reason"):
        reject(1, "Nagarajan", "  ")
    reject(1, "Nagarajan", "Too general")
    assert get_draft(1)["status"] == "REJECTED"
    assert get_decisions(1)[0]["reason"] == "Too general"


def test_reviewer_name_is_needed():
    with pytest.raises(ValueError, match="reviewer"):
        approve(1, " ")
    assert get_draft(1)["status"] == "DRAFT"


def test_only_approved_emails_can_be_sent():
    with pytest.raises(ValueError, match="DRAFT, so it can not move to SENT"):
        send_and_log(1, "Nagarajan")
    reject(2, "Nagarajan", "Wrong person")
    with pytest.raises(ValueError, match="REJECTED, so it can not move to SENT"):
        send_and_log(2, "Nagarajan")

    approve(1, "Nagarajan")
    send_and_log(1, "Nagarajan")
    assert get_draft(1)["status"] == "SENT"
    with pytest.raises(ValueError):
        send_and_log(1, "Nagarajan")
    with pytest.raises(ValueError):
        approve(1, "Nagarajan")

    actions = []
    for decision in get_decisions(1):
        actions.append(decision["action"])
    assert actions == ["approved", "sent"]


def test_send_email_tool_needs_approval():
    args = {"to": "sales@acme.example", "subject": "Hi", "body": "Hello"}
    assert execute_tool("send_email", args) == {"ok": False, "error": "approval required"}
    result = execute_tool("send_email", args, approved=True)
    assert result["ok"] is True
    assert result["risk"] == "DELETE_SEND"


def test_every_decision_is_in_the_audit_trail():
    approve(1, "Nagarajan")
    reject(2, "Nagarajan", "Too general")
    changes = []
    for step in get_audit("run_2026_001"):
        if step["step"] == "status_change":
            changes.append((step["detail"]["company"], step["detail"]["from"], step["detail"]["to"]))
    assert changes == [("Acme", "DRAFT", "APPROVED"), ("Globex", "DRAFT", "REJECTED")]


def test_list_has_research_and_decisions():
    reject(2, "Nagarajan", "Too general")
    drafts = list_drafts("REJECTED")
    assert drafts[0]["company"] == "Globex"
    assert drafts[0]["notes"] == "News: Globex opened a new office."
    assert drafts[0]["decisions"][0]["reason"] == "Too general"
    assert count_by_status() == {"DRAFT": 1, "REJECTED": 1}


def test_list_page_shows_the_drafts(client):
    page = client.get("/").get_data(as_text=True)
    for text in ["Acme", "Globex", "Research summary", "News: Acme opened a new office.", "An idea for Acme",
                 "Congratulations on the new office", "Approve", "Edit and Approve", "Reject", "DRAFT (2)"]:
        assert text in page


def test_approve_button(client):
    response = client.post("/drafts/1/decide", data={"reviewer": "Nagarajan", "reason": "", "action": "approve"})
    assert response.status_code == 302
    assert "reviewer=Nagarajan" in response.headers["Set-Cookie"]
    assert get_draft(1)["status"] == "APPROVED"
    page = client.get("/?status=APPROVED").get_data(as_text=True)
    assert "Approved by Nagarajan" in page
    assert "Send" in page


def test_reject_without_reason_shows_an_error(client):
    response = client.post("/drafts/1/decide", data={"reviewer": "Nagarajan", "reason": "", "action": "reject"},
                           follow_redirects=True)
    assert "please write a reason to reject" in response.get_data(as_text=True)
    assert get_draft(1)["status"] == "DRAFT"


def test_rejected_tab_shows_the_reason(client):
    client.post("/drafts/2/decide", data={"reviewer": "Nagarajan", "reason": "Too general", "action": "reject"})
    page = client.get("/?status=REJECTED").get_data(as_text=True)
    assert "Rejected by Nagarajan" in page
    assert "Too general" in page
    assert "Globex" in page


def test_edit_view(client):
    page = client.get("/drafts/1/edit").get_data(as_text=True)
    assert 'value="An idea for Acme"' in page
    assert "Save and Approve" in page

    form = {"reviewer": "Nagarajan", "subject": "A short idea for Acme", "body": LONGER_BODY.replace("\n", "\r\n"),
            "reason": "shorter subject"}
    response = client.post("/drafts/1/edit", data=form)
    assert response.status_code == 302
    draft = get_draft(1)
    assert draft["status"] == "APPROVED"
    assert draft["body"] == LONGER_BODY


def test_a_bad_edit_shows_the_error_and_keeps_the_text(client):
    form = {"reviewer": "Nagarajan", "subject": "Hi", "body": BODY, "reason": ""}
    page = client.post("/drafts/1/edit", data=form).get_data(as_text=True)
    assert "subject: String should have at least 5 characters" in page
    assert 'value="Hi"' in page
    assert get_draft(1)["status"] == "DRAFT"


def test_only_draft_emails_can_be_edited(client):
    approve(1, "Nagarajan")
    response = client.get("/drafts/1/edit", follow_redirects=True)
    assert "only DRAFT emails can be edited" in response.get_data(as_text=True)


def test_send_button_refuses_a_draft(client):
    response = client.post("/drafts/1/send", data={"reviewer": "Nagarajan"}, follow_redirects=True)
    assert "can not move to SENT" in response.get_data(as_text=True)
    assert get_draft(1)["status"] == "DRAFT"

    approve(1, "Nagarajan")
    client.post("/drafts/1/send", data={"reviewer": "Nagarajan"})
    assert get_draft(1)["status"] == "SENT"
    page = client.get("/?status=SENT").get_data(as_text=True)
    assert "Sent by Nagarajan" in page
    assert "Logged in the CRM as row 1" in page
