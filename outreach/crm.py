import sys

from outreach.approval import check_move, move
from outreach.audit import log_step
from outreach.database import get_crm_activity, get_decisions, get_drafts, latest_run_id, save_crm_activity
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
        args = {"to": draft["email"], "subject": draft["subject"], "body": draft["body"],
                "message_id": f"{draft['run_id']}-{draft['id']}"}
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
            sent.append((draft["company"], send_and_log(draft["id"], "agent")))
        except CRMDownError as error:
            print(f"  stopped: {error}. Run it again when the CRM is back.")
    return sent


def crm_summary(run_id):
    total = {"approved": 0, "rejected": 0, "edited and approved": 0}
    logged = {"approved": 0, "rejected": 0, "edited and approved": 0}
    for draft in get_drafts(run_id):
        row = get_crm_activity(run_id, draft["email"])
        for decision in get_decisions(draft["id"]):
            action = decision["action"]
            if action in total:
                total[action] += 1
                if row is not None and row["body"] == draft["body"]:
                    logged[action] += 1

    rejected = "no CRM row" if logged["rejected"] == 0 else f"{logged['rejected']} CRM rows (this is wrong)"
    edited = "logged with edited body"
    if logged["edited and approved"] != total["edited and approved"]:
        edited = f"only {logged['edited and approved']} logged with edited body"
    return [f"Approved {total['approved']} -> sent + logged {logged['approved']} rows",
            f"Rejected {total['rejected']} -> {rejected}",
            f"Edited {total['edited and approved']} -> {edited}"]


def main(run_id=None):
    run_id = run_id or latest_run_id()
    if run_id is None:
        print("No research run found. Run python -m outreach.research first.")
        return None
    sent = send_approved(run_id)
    for company, crm_id in sent:
        print(f"  {company:<18} sent (mock) and logged as CRM row {crm_id}")
    if not sent:
        print("  Nothing new to send.")
    lines = crm_summary(run_id)
    print("\n".join(lines))
    return lines


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
