from pydantic import ValidationError

from outreach.audit import log_step
from outreach.database import (get_crm_activity, get_decisions, get_draft, get_drafts_by_status, save_decision,
                               update_email)
from outreach.drafts import EmailDraft

STATUSES = ["DRAFT", "APPROVED", "REJECTED", "SENT"]

NEXT_STATUS = {
    "DRAFT": ["APPROVED", "REJECTED"],
    "APPROVED": ["SENT"],
    "REJECTED": [],
    "SENT": [],
}


def check_move(draft_id, new_status, reviewer):
    draft = get_draft(draft_id)
    if draft is None:
        raise ValueError(f"draft {draft_id} does not exist")
    if not reviewer or not reviewer.strip():
        raise ValueError("please enter the reviewer name")
    if new_status not in NEXT_STATUS.get(draft["status"], []):
        raise ValueError(f"{draft['company']}: the email is {draft['status']}, so it can not move to {new_status}")
    return draft


def move(draft_id, new_status, action, reviewer, reason=""):
    draft = check_move(draft_id, new_status, reviewer)
    save_decision(draft, action, new_status, reviewer, reason)
    log_step(draft["run_id"], "status_change", f"Move the email for {draft['company']} to {new_status}.", action,
             {"company": draft["company"], "reviewer": reviewer, "reason": reason},
             {"from": draft["status"], "to": new_status})
    return draft


def approve(draft_id, reviewer, reason=""):
    return move(draft_id, "APPROVED", "approved", reviewer, reason)


def edit_and_approve(draft_id, reviewer, subject, body, reason=""):
    draft = check_move(draft_id, "APPROVED", reviewer)
    try:
        EmailDraft(subject=subject, body=body, personalisation_points=draft["personalisation_points"])
    except ValidationError:
        raise ValueError("the subject needs 5 to 90 characters and the body needs 80 to 1200 characters")
    update_email(draft_id, subject, body)
    return move(draft_id, "APPROVED", "edited and approved", reviewer, reason)


def reject(draft_id, reviewer, reason):
    if not reason.strip():
        raise ValueError("please write a reason to reject")
    return move(draft_id, "REJECTED", "rejected", reviewer, reason)


def list_drafts(status, run_id):
    drafts = get_drafts_by_status(run_id, status)
    for draft in drafts:
        draft["decisions"] = get_decisions(draft["id"])
        draft["crm"] = get_crm_activity(draft["run_id"], draft["email"])
    return drafts
