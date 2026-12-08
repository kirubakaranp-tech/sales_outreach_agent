import pytest

from outreach import crm, database, tools
from outreach.approval import approve, edit_and_approve, reject
from outreach.audit import get_audit
from outreach.crm import crm_summary, log_to_crm, send_and_log, send_approved
from outreach.database import (finish_run, get_crm_activities, get_crm_activity, get_draft, save_draft,
                               save_research, start_run)
from outreach.drafts import EmailDraft

BODY = ("Hi there,\n\nCongratulations on the new office. BrightCRM keeps every lead in one place.\n\n"
        "Would you like a free 15-minute demo?\n\nBest regards,\nAsha Kumar")
EDITED_BODY = BODY.replace("Would you like", "Would you and your team like")
COMPANIES = ["Acme", "Globex", "Initech", "Umbrella Foods", "Stark Textiles"]


@pytest.fixture(autouse=True)
def run_id(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "data" / "outreach.db"))
    monkeypatch.setattr(tools, "OUTBOX_FILE", str(tmp_path / "results" / "outbox.txt"))
    new_run = start_run()
    for company in COMPANIES:
        email = "sales@" + company.lower().replace(" ", "") + ".example"
        prospect = {"company": company, "contact_name": "Test Person", "email": email}
        save_research(new_run, prospect, "researched", f"News: {company} opened a new office.")
        draft = EmailDraft(subject=f"An idea for {company}", body=BODY, personalisation_points=["new office"])
        save_draft(new_run, prospect, draft, "DRAFT", [])
    finish_run(new_run, 5, 0)
    return new_run


def review_five():
    approve(1, "Nagarajan")
    approve(2, "Nagarajan")
    approve(3, "Nagarajan")
    reject(4, "Nagarajan", "Too general")
    edit_and_approve(5, "Nagarajan", "A short idea for Stark Textiles", EDITED_BODY, "clearer question")


def read_outbox():
    with open(tools.OUTBOX_FILE, encoding="utf-8") as file:
        return file.read()


def test_3_approved_1_rejected_1_edited(run_id):
    review_five()
    assert len(send_approved(run_id)) == 4
    assert crm_summary(run_id) == [
        "Approved 3 -> sent + logged 3 rows",
        "Rejected 1 -> no CRM row",
        "Edited 1 -> logged with edited body",
    ]
    assert len(get_crm_activities(run_id)) == 4
    assert get_crm_activity(run_id, "sales@umbrellafoods.example") is None

    edited = get_crm_activity(run_id, "sales@starktextiles.example")
    assert edited["body"] == EDITED_BODY
    assert edited["email_subject"] == "A short idea for Stark Textiles"
    assert get_draft(4)["status"] == "REJECTED"
    for draft_id in [1, 2, 3, 5]:
        assert get_draft(draft_id)["status"] == "SENT"


def test_approving_twice_does_not_create_two_rows(run_id):
    approve(1, "Nagarajan")
    with pytest.raises(ValueError):
        approve(1, "Nagarajan")
    send_approved(run_id)
    send_approved(run_id)
    with pytest.raises(ValueError):
        send_and_log(1, "Nagarajan")
    assert len(get_crm_activities(run_id)) == 1
    assert read_outbox().count("Subject: An idea for Acme") == 1


def test_the_crm_table_ignores_a_second_row(run_id):
    draft = get_draft(1)
    assert log_to_crm(draft) == 1
    assert log_to_crm(draft) is None
    assert len(get_crm_activities(run_id)) == 1


def test_a_rejected_email_can_not_be_sent(run_id):
    reject(4, "Nagarajan", "Too general")
    with pytest.raises(ValueError, match="REJECTED, so it can not move to SENT"):
        send_and_log(4, "Nagarajan")
    assert get_crm_activities(run_id) == []


def test_mock_sender_saves_the_emails_in_a_file(run_id):
    review_five()
    send_approved(run_id)
    outbox = read_outbox()
    assert outbox.count("Subject: ") == 4
    assert "To: sales@acme.example" in outbox
    assert EDITED_BODY in outbox
    assert "Subject: An idea for Umbrella Foods" not in outbox


def test_crm_rows_are_linked_to_the_audit_trail(run_id):
    review_five()
    send_approved(run_id)
    crm_steps = []
    for step in get_audit(run_id):
        if step["step"] == "crm_logged":
            crm_steps.append(step["detail"])
    rows = get_crm_activities(run_id)
    assert len(crm_steps) == 4
    for row, detail in zip(rows, crm_steps):
        assert row["run_id"] == run_id
        assert detail["crm_id"] == row["id"]
    assert crm_steps[3] == {"company": "Stark Textiles", "crm_id": 4}


def test_command_output_and_running_it_again(run_id, capsys):
    review_five()
    crm.main(run_id)
    output = capsys.readouterr().out
    assert ("Approved 3 -> sent + logged 3 rows\nRejected 1 -> no CRM row\n"
            "Edited 1 -> logged with edited body\n") in output
    assert "Acme               sent (mock) and logged as CRM row 1" in output

    crm.main(run_id)
    output = capsys.readouterr().out
    assert "Nothing new to send." in output
    assert "Approved 3 -> sent + logged 3 rows" in output
    assert len(get_crm_activities(run_id)) == 4
