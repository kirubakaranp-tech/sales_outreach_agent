import pytest

from outreach import approval, crm, database, llm, report, tools
from outreach.app import app
from outreach.approval import check_move
from outreach.database import finish_run, get_crm_activities, get_draft, save_draft, save_research, start_run
from outreach.drafts import EmailDraft
from outreach.guardrail import check_csv_file
from outreach.prospects import check_row
from outreach.registry import REGISTRY, execute_tool

BODY = ("Hi there,\n\nCongratulations on the new office. BrightCRM keeps every lead in one place.\n\n"
        "Would you like a free 15-minute demo?\n\nBest regards,\nAsha Kumar")
STATUSES = ["DRAFT", "APPROVED", "REJECTED", "SENT", "BLOCKED", "NO_RESEARCH"]
ALLOWED_MOVES = [("DRAFT", "APPROVED"), ("DRAFT", "REJECTED"), ("APPROVED", "SENT")]
GOOD_ROW = {"company": "Acme", "contact_name": "Ravi", "email": "ravi@acme.example", "industry": "Robots",
            "size": "10"}


@pytest.fixture(autouse=True)
def fresh_files(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "data" / "outreach.db"))
    monkeypatch.setattr(tools, "OUTBOX_FILE", str(tmp_path / "results" / "outbox.txt"))


def make_draft(status):
    run_id = start_run()
    prospect = {"company": "Acme", "contact_name": "Ravi", "email": "ravi@acme.example"}
    save_research(run_id, prospect, "researched", "News: Acme opened a new office.")
    draft = EmailDraft(subject="An idea for Acme", body=BODY, personalisation_points=["new office"])
    save_draft(run_id, prospect, draft, status, [])
    finish_run(run_id, 1, 0)
    return get_draft(1)


@pytest.mark.parametrize("field", ["company", "contact_name", "email", "industry", "size"])
def test_csv_every_field_is_required(field):
    row = dict(GOOD_ROW)
    row[field] = "   "
    assert check_row(row) == f"missing {field}"


@pytest.mark.parametrize("email", ["ravi", "ravi@", "@acme.example", "ravi@acme", "ravi acme@x.com"])
def test_csv_bad_emails(email):
    row = dict(GOOD_ROW)
    row["email"] = email
    assert check_row(row).startswith("invalid email")


def test_csv_good_row_and_bad_size():
    assert check_row(GOOD_ROW) is None
    row = dict(GOOD_ROW)
    row["size"] = "-5"
    assert check_row(row) == "size must be a number: -5"


def test_csv_file_that_is_not_text(tmp_path):
    binary = tmp_path / "picture.csv"
    binary.write_bytes(b"\xff\xd8\xff\xe0 not a csv")
    assert "not a valid prospects CSV" in check_csv_file(str(binary))


def test_risk_read_tool_runs_without_approval():
    result = execute_tool("search_company", {"name": "Acme"})
    assert result["ok"] is True
    assert result["risk"] == "READ"


@pytest.mark.parametrize("approved", [False, None, "yes", 1])
def test_risk_send_tool_needs_approved_true(approved):
    args = {"to": "a@b.example", "subject": "Hi", "body": "Hello", "message_id": "x-1"}
    assert execute_tool("send_email", args, approved=approved) == {"ok": False, "error": "approval required"}


def test_risk_send_tool_runs_with_approval():
    args = {"to": "a@b.example", "subject": "Hi", "body": "Hello", "message_id": "x-1"}
    result = execute_tool("send_email", args, approved=True)
    assert result["ok"] is True
    assert result["risk"] == "DELETE_SEND"


def test_risk_unknown_level_or_tool_is_blocked(monkeypatch):
    monkeypatch.setitem(REGISTRY["search_company"], "risk", "ADMIN")
    result = execute_tool("search_company", {"name": "Acme"})
    assert result == {"ok": False, "error": "this tool has no valid risk level, so it is blocked"}
    assert execute_tool("delete_everything", {}) == {"ok": False, "error": "unknown tool"}


def test_risk_tool_error_is_returned_not_raised(monkeypatch):
    def broken(name):
        raise OSError("disk is full")

    monkeypatch.setitem(REGISTRY["search_company"], "fn", broken)
    assert execute_tool("search_company", {"name": "Acme"}) == {"ok": False, "error": "disk is full"}


@pytest.mark.parametrize("old", STATUSES)
@pytest.mark.parametrize("new", ["APPROVED", "REJECTED", "SENT"])
def test_state_machine_every_move(old, new):
    make_draft(old)
    if (old, new) in ALLOWED_MOVES:
        assert check_move(1, new, "Nagarajan")["status"] == old
    else:
        with pytest.raises(ValueError, match="can not move"):
            check_move(1, new, "Nagarajan")


def test_state_machine_missing_draft_and_missing_reviewer():
    with pytest.raises(ValueError, match="does not exist"):
        check_move(99, "APPROVED", "Nagarajan")
    make_draft("DRAFT")
    for reviewer in ["", "   ", None]:
        with pytest.raises(ValueError, match="reviewer"):
            check_move(1, "APPROVED", reviewer)


def test_api_with_empty_reviewer_is_refused_not_crashed():
    make_draft("APPROVED")
    response = app.test_client().post("/api/drafts/1/send", json={"reviewer": None})
    assert response.status_code == 403


def test_send_fails_when_the_sender_fails(monkeypatch):
    def broken_sender(to, subject, body, message_id):
        raise OSError("mail server is down")

    make_draft("APPROVED")
    monkeypatch.setitem(REGISTRY["send_email"], "fn", broken_sender)
    with pytest.raises(ValueError, match="mail server is down"):
        crm.send_and_log(1, "Nagarajan")
    assert get_draft(1)["status"] == "APPROVED"
    assert get_crm_activities(get_draft(1)["run_id"]) == []


class FakeUsage:
    prompt_tokens = 1000
    completion_tokens = 500
    total_tokens = 1500


class FakeResponse:
    usage = FakeUsage()


def test_llm_cost_is_counted_from_input_and_output_tokens(monkeypatch):
    monkeypatch.setattr(llm, "INPUT_PRICE", 0.15)
    monkeypatch.setattr(llm, "OUTPUT_PRICE", 0.60)
    usage = llm.get_usage(FakeResponse())
    assert usage["tokens"] == 1500
    assert round(usage["cost"], 6) == 0.00045


def test_llm_needs_an_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY is missing"):
        llm.ask_llm("system", "user")


def test_report_needs_a_run(capsys):
    assert report.main() is None
    assert "No run found" in capsys.readouterr().out
    assert approval.NEXT_STATUS["SENT"] == []
