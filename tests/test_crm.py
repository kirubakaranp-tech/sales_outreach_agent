import pytest

from outreach import crm, database, tools
from outreach.approval import approve, edit_and_approve, reject
from outreach.audit import get_audit
from outreach.crm import crm_summary, log_to_crm, send_and_log, send_approved
from outreach.database import finish_run, get_crm_activities, get_crm_activity, get_draft
from outreach.database import save_draft, save_research, start_run
from outreach.drafts import EmailDraft

BODY = ("Hi there,\n\nCongratulations on the new office. BrightCRM keeps every lead in one place.\n\n"
        "Would you like a free 15-minute demo?\n\nBest regards,\nAsha Kumar")
EDITED_BODY = BODY.replace("Would you like", "Would you and your team like")


@pytest.fixture(autouse=True)
def run_id(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "data" / "outreach.db"))
    monkeypatch.setattr(tools, "OUTBOX_FILE", str(tmp_path / "results" / "outbox.txt"))
    new_run = start_run()
    for company in ["Acme", "Globex", "Initech", "Umbrella", "Stark"]:
        prospect = {"company": company, "contact_name": "Test Person", "email": f"sales@{company.lower()}.example"}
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
    edit_and_approve(5, "Nagarajan", "A short idea for Stark", EDITED_BODY, "clearer question")


def test_3_approved_1_rejected_1_edited(run_id):
    review_five()
    send_approved(run_id)
    assert crm_summary(run_id) == [
        "Approved 3 -> sent + logged 3 rows",
        "Rejected 1 -> no CRM row",
        "Edited 1 -> logged with edited body",
    ]
    assert len(get_crm_activities(run_id)) == 4
    assert get_crm_activity(run_id, "sales@umbrella.example") is None
    assert get_crm_activity(run_id, "sales@stark.example")["body"] == EDITED_BODY


def test_approving_twice_does_not_create_two_rows(run_id):
    approve(1, "Nagarajan")
    with pytest.raises(ValueError):
        approve(1, "Nagarajan")
    send_approved(run_id)
    send_approved(run_id)
    with pytest.raises(ValueError):
        send_and_log(1, "Nagarajan")
    assert log_to_crm(get_draft(1)) is None
    assert len(get_crm_activities(run_id)) == 1


def test_mock_sender_saves_the_emails_in_a_file(run_id):
    review_five()
    send_approved(run_id)
    with open(tools.OUTBOX_FILE, encoding="utf-8") as file:
        outbox = file.read()
    assert outbox.count("Subject: ") == 4
    assert EDITED_BODY in outbox
    assert "An idea for Umbrella" not in outbox


def test_crm_rows_are_linked_to_the_audit_trail(run_id):
    review_five()
    send_approved(run_id)
    crm_ids = []
    for step in get_audit(run_id):
        if step["action"] == "send_email":
            crm_ids.append(step["observation"]["crm_id"])
    assert crm_ids == [1, 2, 3, 4]
    for row in get_crm_activities(run_id):
        assert row["run_id"] == run_id


def test_command_output_and_running_it_again(run_id, capsys):
    review_five()
    crm.main(run_id)
    output = capsys.readouterr().out
    assert "Approved 3 -> sent + logged 3 rows" in output
    assert "Rejected 1 -> no CRM row" in output
    assert "Edited 1 -> logged with edited body" in output

    crm.main(run_id)
    assert "Nothing new to send." in capsys.readouterr().out
    assert len(get_crm_activities(run_id)) == 4
