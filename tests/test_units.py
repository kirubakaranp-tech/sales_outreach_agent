import pytest

from outreach import llm
from outreach.approval import check_move
from outreach.guardrail import check_csv_file
from outreach.prospects import check_row, load_prospects
from outreach.registry import REGISTRY, execute_tool
from tests.helpers import make_drafts

GOOD_ROW = {"company": "Acme", "contact_name": "Ravi", "email": "ravi@acme.example", "industry": "Robots", "size": "9"}
SEND_ARGS = {"to": "a@b.example", "subject": "Hi", "body": "Hello", "message_id": "x-1"}
ALLOWED_MOVES = [("DRAFT", "APPROVED"), ("DRAFT", "REJECTED"), ("APPROVED", "SENT")]


def test_csv_real_file_has_10_valid_and_1_invalid_row():
    valid, invalid = load_prospects()
    assert len(valid) == 10
    assert invalid[0]["problem"] == "invalid email: nikhil.shah.oscorp.example"


@pytest.mark.parametrize("field, value, problem", [("company", " ", "missing company"),
                                                   ("email", "ravi@acme", "invalid email: ravi@acme"),
                                                   ("size", "many", "size must be a number: many")])
def test_csv_bad_rows(field, value, problem):
    row = dict(GOOD_ROW)
    row[field] = value
    assert check_row(row) == problem
    assert check_row(GOOD_ROW) is None


def test_csv_file_guard(tmp_path):
    bad_file = tmp_path / "bad.csv"
    bad_file.write_text("name,phone\nAcme,123\n")
    assert check_csv_file("data/prospects.csv") is None
    assert check_csv_file("data/companies.json") == "only .csv files are allowed"
    assert "not a valid prospects CSV" in check_csv_file(str(bad_file))


def test_risk_levels(monkeypatch):
    assert execute_tool("search_company", {"name": "Acme"})["risk"] == "READ"
    for approved in [False, "yes", 1]:
        assert execute_tool("send_email", SEND_ARGS, approved=approved) == {"ok": False, "error": "approval required"}
    assert execute_tool("send_email", SEND_ARGS, approved=True)["ok"] is True
    assert execute_tool("search_company", {}) == {"ok": False, "error": "missing argument: name"}
    assert execute_tool("delete_all", {}) == {"ok": False, "error": "unknown tool"}
    monkeypatch.setitem(REGISTRY["search_company"], "risk", "ADMIN")
    assert "no valid risk level" in execute_tool("search_company", {"name": "Acme"})["error"]


@pytest.mark.parametrize("old", ["DRAFT", "APPROVED", "REJECTED", "SENT", "BLOCKED"])
@pytest.mark.parametrize("new", ["APPROVED", "REJECTED", "SENT"])
def test_state_machine(old, new):
    make_drafts(["Acme"], status=old)
    if (old, new) in ALLOWED_MOVES:
        assert check_move(1, new, "Nagarajan")["status"] == old
    else:
        with pytest.raises(ValueError, match="can not move"):
            check_move(1, new, "Nagarajan")


def test_state_machine_needs_a_draft_and_a_reviewer():
    with pytest.raises(ValueError, match="does not exist"):
        check_move(99, "APPROVED", "Nagarajan")
    make_drafts(["Acme"])
    with pytest.raises(ValueError, match="reviewer"):
        check_move(1, "APPROVED", None)


class FakeUsage:
    prompt_tokens = 1000
    completion_tokens = 500
    total_tokens = 1500


class FakeResponse:
    usage = FakeUsage()


def test_llm_cost_and_missing_key(monkeypatch):
    monkeypatch.setattr(llm, "INPUT_PRICE", 0.15)
    monkeypatch.setattr(llm, "OUTPUT_PRICE", 0.60)
    assert llm.get_usage(FakeResponse()) == {"tokens": 1500, "cost": 0.00045}
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY is missing"):
        llm.ask_llm("system", "user")
