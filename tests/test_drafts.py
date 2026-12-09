import json

import pytest

from outreach import database, drafts, evaluate, research
from outreach.approval import approve
from outreach.database import get_drafts
from outreach.drafts import EmailDraft, draft_one, make_prompt, run_drafts
from outreach.guardrail import find_unsupported_claims
from outreach.research import run_research

PROSPECT = {"company": "Acme", "contact_name": "Ravi Menon", "email": "ravi.menon@acme.example",
            "industry": "Warehouse robots", "size": 1200}
NOTES = ("News: Acme opened a new office in Chennai in November 2026 and is hiring 40 sales staff. "
         "Products: A1 warehouse picker robot, A2 small warehouse robot. "
         "Pain points: Slow onboarding of new sales staff, Leads tracked in spreadsheets.")
GOOD_EMAIL = {
    "subject": "An idea for your sales team",
    "body": "Hello,\n\nI read your latest news. BrightCRM keeps every lead in one place and sends automatic "
            "follow-up reminders.\n\nWould you have time for a free 15-minute demo?\n\nBest regards,\nAsha Kumar",
    "personalisation_points": ["the latest news"],
}
MADE_UP_EMAIL = {
    "subject": "Grow your sales",
    "body": "Hi Ravi,\n\nAs the leading CRM, BrightCRM helped Tata Motors grow sales by 35% in 2025. "
            "We guarantee results.\n\nBest regards,\nAsha Kumar",
    "personalisation_points": ["Acme is hiring"],
}


@pytest.fixture(autouse=True)
def fresh_files(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "data" / "outreach.db"))
    monkeypatch.setattr(research, "SEARCH_DELAY", 0.01)
    monkeypatch.setattr(drafts, "SAMPLES_FILE", str(tmp_path / "results" / "sample_drafts.md"))
    monkeypatch.setattr(evaluate, "RATINGS_FILE", str(tmp_path / "results" / "rating_table.md"))


def good_llm(system_prompt, prompt):
    return "Here is the email:\n" + json.dumps(GOOD_EMAIL), {"tokens": 120, "cost": 0.0001}


def test_pydantic_checks_the_structure():
    draft = EmailDraft.model_validate_json(json.dumps(GOOD_EMAIL))
    assert draft.subject == "An idea for your sales team"
    with pytest.raises(ValueError):
        EmailDraft.model_validate_json('{"subject": "Hello Acme"}')
    with pytest.raises(ValueError):
        EmailDraft(subject="Hi", body=GOOD_EMAIL["body"], personalisation_points=["one point"])


def test_prompt_has_the_notes_name_industry_and_pitch():
    prompt = make_prompt(PROSPECT, NOTES)
    for text in [NOTES, "Ravi Menon", "Warehouse robots", drafts.PITCH]:
        assert text in prompt


def test_guardrail():
    allowed = drafts.allowed_text(PROSPECT, NOTES)
    good_text = "Hi Ravi, I'd like to show Acme's Chennai team a free 15-minute demo."
    assert find_unsupported_claims(good_text, allowed) == []

    problems = find_unsupported_claims(MADE_UP_EMAIL["body"], allowed)
    assert "the number 35 is not in the research notes" in problems
    assert "Tata is not in the research notes" in problems
    assert "'guarantee' is a claim we can not prove" in problems


def test_good_email_is_a_draft_and_made_up_email_is_blocked():
    result = draft_one(PROSPECT, NOTES, good_llm)
    assert result["status"] == "DRAFT"
    assert result["problems"] == []
    assert result["tokens"] == 120

    prompts = []

    def made_up_llm(system_prompt, prompt):
        prompts.append(prompt)
        return json.dumps(MADE_UP_EMAIL), {"tokens": 100, "cost": 0.0001}

    result = draft_one(PROSPECT, NOTES, made_up_llm)
    assert result["status"] == "BLOCKED"
    assert result["guard"] == "output_guard"
    assert result["tokens"] == 200
    assert len(prompts) == 2
    assert "Your last email broke these rules" in prompts[1]


def test_invalid_answer_gets_one_more_try():
    answers = ["Sorry, no JSON here.", json.dumps(GOOD_EMAIL)]

    def llm(system_prompt, prompt):
        return answers.pop(0), {"tokens": 50, "cost": 0.0001}

    result = draft_one(PROSPECT, NOTES, llm)
    assert result["status"] == "DRAFT"


def test_every_prospect_gets_a_stored_draft():
    run_id = run_research()["run_id"]
    counts = run_drafts(run_id, good_llm)
    assert counts == {"DRAFT": 8, "BLOCKED": 1, "NO_RESEARCH": 1}
    stored = get_drafts(run_id)
    assert len(stored) == 10
    assert stored[0]["status"] == "DRAFT"
    assert stored[0]["run_id"] == run_id
    with open(drafts.SAMPLES_FILE, encoding="utf-8") as file:
        assert file.read().count("**Subject:**") == 3


def test_drafting_again_keeps_reviewed_drafts():
    run_id = run_research()["run_id"]
    run_drafts(run_id, good_llm)
    approve(1, "Nagarajan")
    run_drafts(run_id, good_llm)
    assert len(get_drafts(run_id)) == 10
    assert get_drafts(run_id, status="APPROVED")[0]["id"] == 1


def test_rating_5_drafts(monkeypatch):
    run_id = run_research()["run_id"]
    run_drafts(run_id, good_llm)
    answers = ["7", "4", "5", "4", "nice opening"] + ["3", "4", "5", ""] * 4

    def fake_input(question):
        return answers.pop(0)

    monkeypatch.setattr("builtins.input", fake_input)
    rows = evaluate.main(run_id)
    assert len(rows) == 5
    with open(evaluate.RATINGS_FILE, encoding="utf-8") as file:
        table = file.read()
    assert "| 1 | Acme | 4 | 5 | 4 | nice opening |" in table
    assert "| | **Average** | 3.2 | 4.2 | 4.8 | |" in table
