import json

import pytest

from outreach import database, drafts, evaluate, research
from outreach.approval import approve
from outreach.audit import get_audit
from outreach.database import get_drafts
from outreach.drafts import EmailDraft, draft_one, make_prompt, read_json, run_drafts
from outreach.guardrail import find_unsupported_claims
from outreach.research import run_research

PROSPECT = {"company": "Acme", "contact_name": "Ravi Menon", "email": "ravi.menon@acme.example",
            "industry": "Warehouse robots", "size": 1200}
NOTES = ("News: Acme opened a new office in Chennai in November 2026 and is hiring 40 sales staff. "
         "Products: A1 warehouse picker robot, A2 small warehouse robot. "
         "Pain points: Slow onboarding of new sales staff, Leads tracked in spreadsheets.")


@pytest.fixture(autouse=True)
def fresh_files(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "data" / "outreach.db"))
    monkeypatch.setattr(research, "SEARCH_DELAY", 0.01)
    monkeypatch.setattr(drafts, "SAMPLES_FILE", str(tmp_path / "results" / "sample_drafts.md"))
    monkeypatch.setattr(evaluate, "RATINGS_FILE", str(tmp_path / "results" / "rating_table.md"))


def email_json(subject, body, points):
    return json.dumps({"subject": subject, "body": body, "personalisation_points": points})


def value_after(prompt, label):
    for line in prompt.split("\n"):
        if line.startswith(label):
            return line[len(label):]
    return ""


def grounded_llm(system_prompt, prompt):
    company = value_after(prompt, "Company: ")
    first_name = value_after(prompt, "Contact name: ").split()[0]
    body = (f"Hi {first_name},\n\nI read the latest news about {company}. BrightCRM keeps every lead in one place "
            "and sends automatic follow-up reminders.\n\nWould you have time for a free 15-minute demo?\n\n"
            "Best regards,\nAsha Kumar")
    return "Here is the email:\n" + email_json(f"An idea for {company}", body, [f"{company} news from the notes"])


def made_up_llm(system_prompt, prompt):
    body = ("Hi Ravi,\n\nAs the leading CRM, BrightCRM helped Tata Motors grow sales by 35% in 2025. "
            "We guarantee results.\n\nBest regards,\nAsha Kumar")
    return email_json("Grow your sales", body, ["Acme is hiring"])


def test_pydantic_checks_the_structure():
    good = EmailDraft.model_validate_json(email_json("Hello Acme", "x" * 100, ["one point"]))
    assert good.subject == "Hello Acme"
    for bad in ['{"subject": "Hello Acme"}',
                email_json("Hi", "x" * 100, ["one point"]),
                email_json("Hello Acme", "x" * 100, []),
                email_json("Hello Acme", "x" * 100, ["a", "b", "c", "d", "e"])]:
        with pytest.raises(ValueError):
            EmailDraft.model_validate_json(bad)


def test_read_json_finds_the_object_in_extra_text():
    assert read_json('```json\n{"a": 1}\n```') == '{"a": 1}'
    with pytest.raises(ValueError):
        read_json("Sorry, I can not help.")


def test_prompt_has_the_notes_name_industry_and_pitch():
    prompt = make_prompt(PROSPECT, NOTES)
    for text in [NOTES, "Ravi Menon", "Warehouse robots", drafts.PITCH, drafts.SENDER]:
        assert text in prompt


def test_guardrail_finds_claims_that_are_not_in_the_notes():
    allowed = drafts.allowed_text(PROSPECT, NOTES)
    grounded = json.loads(grounded_llm("", make_prompt(PROSPECT, NOTES)).split("\n", 1)[1])
    assert find_unsupported_claims(grounded["subject"] + "\n" + grounded["body"], allowed) == []

    made_up = json.loads(made_up_llm("", ""))["body"]
    assert find_unsupported_claims(made_up, allowed) == [
        "the number 35 is not in the research notes",
        "the number 2025 is not in the research notes",
        "Tata is not in the research notes",
        "Motors is not in the research notes",
        "'guarantee' is a claim we can not prove",
        "'leading' is a claim we can not prove",
    ]


def test_guardrail_accepts_normal_email_writing():
    allowed = drafts.allowed_text(PROSPECT, NOTES)
    email = ("Hi Ravi, I\u2019d like to share an idea for Acme's Chennai-based team \u2014 BrightCRM keeps every "
             "lead in one place.\nI'd love to show you. Would a free 15\u2011minute demo on Tuesday work?")
    assert find_unsupported_claims(email, allowed) == []


def test_guardrail_checks_whole_numbers():
    allowed = drafts.allowed_text(PROSPECT, NOTES)
    assert find_unsupported_claims("You can save 20% of the time.", allowed) == [
        "the number 20 is not in the research notes"]


def test_a_grounded_email_gets_status_draft():
    draft, status, problems = draft_one(PROSPECT, NOTES, grounded_llm)
    assert status == "DRAFT"
    assert problems == []
    assert draft.subject == "An idea for Acme"


def test_invalid_output_is_tried_once_more():
    prompts = []

    def llm(system_prompt, prompt):
        prompts.append(prompt)
        if len(prompts) == 1:
            return "Sorry, here is no JSON."
        return grounded_llm(system_prompt, prompt)

    draft, status, problems = draft_one(PROSPECT, NOTES, llm)
    assert status == "DRAFT"
    assert "Your last answer was not valid" in prompts[1]


def test_made_up_claims_are_blocked():
    prompts = []

    def llm(system_prompt, prompt):
        prompts.append(prompt)
        return made_up_llm(system_prompt, prompt)

    draft, status, problems = draft_one(PROSPECT, NOTES, llm)
    assert status == "BLOCKED"
    assert "Tata is not in the research notes" in problems
    assert len(prompts) == 2
    assert "claims that are not in the research notes" in prompts[1]


def test_every_prospect_gets_a_stored_draft():
    run_id = run_research()["run_id"]
    counts = run_drafts(run_id, grounded_llm)
    assert counts == {"DRAFT": 9, "BLOCKED": 0, "NO_RESEARCH": 1}

    stored = get_drafts(run_id)
    assert len(stored) == 10
    assert stored[0]["run_id"] == run_id
    assert stored[0]["status"] == "DRAFT"
    assert stored[0]["personalisation_points"] == ["Acme news from the notes"]
    assert get_drafts(run_id, status="NO_RESEARCH")[0]["company"] == "Pied Piper"

    steps = []
    for step in get_audit(run_id):
        steps.append(step["step"])
    assert steps.count("draft_email") == 10

    with open(drafts.SAMPLES_FILE, encoding="utf-8") as file:
        assert file.read().count("**Subject:**") == 3


def test_drafting_again_replaces_the_old_drafts():
    run_id = run_research()["run_id"]
    run_drafts(run_id, grounded_llm)
    run_drafts(run_id, grounded_llm)
    assert len(get_drafts(run_id)) == 10


def test_drafting_again_keeps_reviewed_drafts():
    run_id = run_research()["run_id"]
    run_drafts(run_id, grounded_llm)
    first = get_drafts(run_id)[0]
    approve(first["id"], "Nagarajan")
    run_drafts(run_id, grounded_llm)
    assert len(get_drafts(run_id)) == 10
    assert get_drafts(run_id, status="APPROVED")[0]["id"] == first["id"]
    assert len(get_drafts(run_id, status="DRAFT")) == 8


def test_no_research_run_yet(capsys):
    assert run_drafts(llm=grounded_llm) is None
    assert "Run python -m outreach.research first" in capsys.readouterr().out


def test_rating_5_drafts(monkeypatch):
    run_id = run_research()["run_id"]
    run_drafts(run_id, grounded_llm)
    answers = ["7", "4", "5", "4", "nice opening"] + ["3", "4", "5", ""] * 4

    def fake_input(question):
        return answers.pop(0)

    monkeypatch.setattr("builtins.input", fake_input)
    rows = evaluate.main(run_id)
    assert len(rows) == 5
    assert rows[0] == {"company": "Acme", "scores": {"relevance": 4, "tone": 5, "accuracy": 4},
                       "note": "nice opening"}
    with open(evaluate.RATINGS_FILE, encoding="utf-8") as file:
        table = file.read()
    assert "| 1 | Acme | 4 | 5 | 4 | nice opening |" in table
    assert "| | **Average** | 3.2 | 4.2 | 4.8 | |" in table
