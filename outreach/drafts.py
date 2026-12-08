import os
import sys

from pydantic import BaseModel, Field

from outreach.audit import log_step
from outreach.database import delete_drafts, get_drafts, get_research, latest_run_id, save_draft
from outreach.guardrail import find_unsupported_claims
from outreach.llm import ask_llm
from outreach.prospects import load_prospects

MAX_ATTEMPTS = 2
SAMPLES_FILE = os.path.join("results", "sample_drafts.md")

PITCH = ("BrightCRM is a simple CRM for growing sales teams. It keeps every lead in one place, sends automatic "
         "follow-up reminders and gives one view of every customer. Teams can start in one day, and we offer a "
         "free 15-minute demo.")
SENDER = "Asha Kumar, BrightCRM"

SYSTEM_PROMPT = """You write short, personalised sales emails.
Rules:
- Use only facts from the research notes, the contact name, the industry and our pitch.
- Do not add numbers, names, places, dates, awards or results that are not given to you.
- Connect one pain point from the research notes to our pitch.
- Greet the contact by first name, keep the body under 120 words, end with one clear question,
  and sign with the sender's name.
- Use capital letters only at the start of a sentence and for names (no Title Case in the subject).
Reply with only a JSON object:
{"subject": "...", "body": "...", "personalisation_points": ["...", "..."]}
Each personalisation point is one fact from the research notes that you used in the email."""


class EmailDraft(BaseModel):
    subject: str = Field(min_length=5, max_length=90)
    body: str = Field(min_length=80, max_length=1200)
    personalisation_points: list[str] = Field(min_length=1, max_length=4)


def make_prompt(prospect, notes):
    return (f"Company: {prospect['company']}\n"
            f"Contact name: {prospect['contact_name']}\n"
            f"Industry: {prospect['industry']}\n"
            f"Research notes: {notes}\n"
            f"Our pitch: {PITCH}\n"
            f"Sender: {SENDER}")


def read_json(answer):
    start = answer.find("{")
    end = answer.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("the answer has no JSON object")
    return answer[start:end + 1]


def allowed_text(prospect, notes):
    return " ".join([notes, PITCH, SENDER, prospect["company"], prospect["contact_name"], prospect["industry"]])


def draft_one(prospect, notes, llm=ask_llm):
    prompt = make_prompt(prospect, notes)
    feedback = ""
    draft = None
    problems = []
    for attempt in range(MAX_ATTEMPTS):
        answer = llm(SYSTEM_PROMPT, prompt + feedback)
        try:
            draft = EmailDraft.model_validate_json(read_json(answer))
        except ValueError as error:
            draft = None
            problems = [f"the answer is not valid: {str(error)[:200]}"]
            feedback = f"\n\nYour last answer was not valid: {str(error)[:200]}\nReply with the JSON object only."
            continue

        email_text = draft.subject + "\n" + draft.body + "\n" + "\n".join(draft.personalisation_points)
        problems = find_unsupported_claims(email_text, allowed_text(prospect, notes))
        if not problems:
            return draft, "DRAFT", []
        feedback = ("\n\nYour last email had claims that are not in the research notes: " + "; ".join(problems)
                    + ". Write it again without them.")
    return draft, "BLOCKED", problems


def save_samples(run_id, count=3):
    drafts = get_drafts(run_id, status="DRAFT")[:count]
    lines = [f"# Sample drafts ({run_id})", ""]
    for draft in drafts:
        lines += [f"## {draft['company']} - {draft['contact_name']}", "", f"**Subject:** {draft['subject']}", "",
                  draft["body"], "", "**Personalisation points:**"]
        for point in draft["personalisation_points"]:
            lines.append(f"- {point}")
        lines.append("")
    os.makedirs(os.path.dirname(SAMPLES_FILE), exist_ok=True)
    with open(SAMPLES_FILE, "w", encoding="utf-8") as file:
        file.write("\n".join(lines))


def run_drafts(run_id=None, llm=ask_llm):
    if run_id is None:
        run_id = latest_run_id()
    if run_id is None:
        print("No research run found. Run python -m outreach.research first.")
        return None

    prospects = {}
    for prospect in load_prospects()[0]:
        prospects[prospect["company"]] = prospect

    reviewed = []
    for draft in get_drafts(run_id):
        if draft["status"] in ["APPROVED", "REJECTED", "SENT"]:
            reviewed.append(draft["company"])

    delete_drafts(run_id)
    counts = {"DRAFT": 0, "BLOCKED": 0, "NO_RESEARCH": 0}
    for row in get_research(run_id):
        prospect = prospects[row["company"]]
        if prospect["company"] in reviewed:
            print(f"  {prospect['company']:<18} already reviewed, kept")
            continue
        if row["status"] != "researched":
            draft, status, problems = None, "NO_RESEARCH", []
        else:
            draft, status, problems = draft_one(prospect, row["notes"], llm)
        save_draft(run_id, prospect, draft, status, problems)
        log_step(run_id, "draft_email", {"company": prospect["company"], "status": status, "problems": problems})
        counts[status] = counts[status] + 1
        print(f"  {prospect['company']:<18} {status}")
        for problem in problems:
            print(f"      - {problem}")

    save_samples(run_id)
    print(f"Drafted {counts['DRAFT']} emails with status DRAFT "
          f"({counts['BLOCKED']} blocked, {counts['NO_RESEARCH']} skipped: no research)")
    print(f"Run id: {run_id}. 3 sample drafts saved in {SAMPLES_FILE}")
    return counts


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1:
            run_drafts(sys.argv[1])
        else:
            run_drafts()
    except RuntimeError as error:
        print(f"Stopped: {error}")
