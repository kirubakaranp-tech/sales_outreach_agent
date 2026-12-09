import json

from outreach.database import finish_run, save_draft, save_research, start_run
from outreach.drafts import EmailDraft

BODY = ("Hi there,\n\nCongratulations on the new office. BrightCRM keeps every lead in one place.\n\n"
        "Would you like a free 15-minute demo?\n\nBest regards,\nAsha Kumar")
GOOD_EMAIL = {"subject": "An idea for your sales team", "personalisation_points": ["the latest news"],
              "body": "Hello,\n\nI read your latest news. BrightCRM keeps every lead in one place and sends "
                      "automatic follow-up reminders.\n\nWould you have time for a free 15-minute demo?\n\n"
                      "Best regards,\nAsha Kumar"}


def good_llm(system_prompt, prompt):
    return json.dumps(GOOD_EMAIL), {"tokens": 150, "cost": 0.0001}


def make_drafts(companies, status="DRAFT"):
    run_id = start_run()
    for company in companies:
        prospect = {"company": company, "contact_name": "Test Person", "email": f"sales@{company.lower()}.example"}
        save_research(run_id, prospect, "researched", f"News: {company} opened a new office.")
        draft = EmailDraft(subject=f"An idea for {company}", body=BODY, personalisation_points=["new office"])
        save_draft(run_id, prospect, draft, status, [])
    finish_run(run_id, len(companies), 0)
    return run_id
