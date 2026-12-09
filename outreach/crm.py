import sys

from outreach import tools
from outreach.approval import check_move, move
from outreach.audit import log_step
from outreach.database import (get_crm_activities, get_crm_activity, get_decisions, get_drafts, latest_run_id,
                               save_crm_activity)
from outreach.registry import execute_tool

CRM_ONLINE = True


class CRMDownError(Exception):
    pass


def log_to_crm(draft):
    if not CRM_ONLINE:
        log_step(draft["run_id"], "send", "The email was sent, now log it in the CRM.", "crm_log",
                 {"company": draft["company"]}, {"logged": False, "error": "the mock CRM is down"})
        raise CRMDownError(f"{draft['company']}: the mock CRM is down, so the email is not marked as logged")
    crm_id = save_crm_activity(draft["email"], draft["subject"], draft["body"], draft["run_id"])
    if crm_id is not None:
        log_step(draft["run_id"], "send", f"Send the approved email to {draft['company']} and log it in the CRM.",
                 "send_email", {"company": draft["company"], "to": draft["email"], "subject": draft["subject"]},
                 {"sent": True, "crm_id": crm_id})
    return crm_id


def send_and_log(draft_id, reviewer):
    draft = check_move(draft_id, "SENT", reviewer)
    crm_id = None
    if get_crm_activity(draft["run_id"], draft["email"]) is None:
        message_id = f"{draft['run_id']}-{draft['id']}"
        args = {"to": draft["email"], "subject": draft["subject"], "body": draft["body"], "message_id": message_id}
        result = execute_tool("send_email", args, approved=draft["status"] == "APPROVED")
        if not result["ok"]:
            raise ValueError(result["error"])
        crm_id = log_to_crm(draft)
    move(draft_id, "SENT", "sent", reviewer)
    return crm_id


def send_approved(run_id):
    sent = []
    for draft in get_drafts(run_id, status="APPROVED"):
        try:
            crm_id = send_and_log(draft["id"], "agent")
        except CRMDownError as error:
            print(f"  stopped: {error}. Run it again when the CRM is back.")
            continue
        sent.append((draft["company"], crm_id))
    return sent


def crm_summary(run_id):
    approved = 0
    approved_rows = 0
    rejected = 0
    rejected_rows = 0
    edited = 0
    edited_rows = 0
    for draft in get_drafts(run_id):
        row = get_crm_activity(run_id, draft["email"])
        for decision in get_decisions(draft["id"]):
            if decision["action"] == "approved":
                approved = approved + 1
                if row is not None:
                    approved_rows = approved_rows + 1
            if decision["action"] == "rejected":
                rejected = rejected + 1
                if row is not None:
                    rejected_rows = rejected_rows + 1
            if decision["action"] == "edited and approved":
                edited = edited + 1
                if row is not None and row["body"] == draft["body"]:
                    edited_rows = edited_rows + 1

    lines = [f"Approved {approved} -> sent + logged {approved_rows} rows"]
    if rejected_rows == 0:
        lines.append(f"Rejected {rejected} -> no CRM row")
    else:
        lines.append(f"Rejected {rejected} -> {rejected_rows} CRM rows (this is wrong)")
    if edited_rows == edited:
        lines.append(f"Edited {edited} -> logged with edited body")
    else:
        lines.append(f"Edited {edited} -> only {edited_rows} logged with edited body")
    return lines


def main(run_id=None):
    if run_id is None:
        run_id = latest_run_id()
    if run_id is None:
        print("No research run found. Run python -m outreach.research first.")
        return None

    print(f"Run id: {run_id}")
    sent = send_approved(run_id)
    for company, crm_id in sent:
        print(f"  {company:<18} sent (mock) and logged as CRM row {crm_id}")
    if not sent:
        print("  Nothing new to send.")

    lines = crm_summary(run_id)
    for line in lines:
        print(line)

    print("CRM rows:")
    for row in get_crm_activities(run_id):
        print(f"  {row['id']} | {row['prospect_id']} | {row['email_subject']} | {row['sent_at']} | {row['run_id']}")
    print(f"Mock emails are in {tools.OUTBOX_FILE}. Audit trail: python -m outreach.audit {run_id}")
    return lines


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(sys.argv[1])
    else:
        main()
