from flask import Flask, jsonify, redirect, render_template, request, url_for

from outreach.approval import STATUSES, approve, edit_and_approve, list_drafts, reject
from outreach.crm import CRMDownError, send_and_log
from outreach.database import count_by_status, get_draft, latest_run_id

app = Flask(__name__)


def go_to_list(status, reviewer, message="", error=""):
    response = redirect(url_for("index", status=status, message=message, error=error))
    response.set_cookie("reviewer", reviewer)
    return response


@app.get("/")
def index():
    status = request.args.get("status", "DRAFT")
    if status not in STATUSES:
        status = "DRAFT"
    run_id = latest_run_id()
    return render_template("drafts.html", run_id=run_id, status=status, statuses=STATUSES,
                           drafts=list_drafts(status, run_id), counts=count_by_status(run_id),
                           reviewer=request.cookies.get("reviewer", ""),
                           message=request.args.get("message", ""), error=request.args.get("error", ""))


@app.post("/drafts/<int:draft_id>/decide")
def decide(draft_id):
    reviewer = request.form.get("reviewer", "").strip()
    reason = request.form.get("reason", "").strip()
    try:
        if request.form.get("action") == "reject":
            draft = reject(draft_id, reviewer, reason)
            message = f"{draft['company']} rejected"
        else:
            draft = approve(draft_id, reviewer, reason)
            message = f"{draft['company']} approved"
    except ValueError as error:
        return go_to_list("DRAFT", reviewer, error=str(error))
    return go_to_list("DRAFT", reviewer, message=message)


@app.get("/drafts/<int:draft_id>/edit")
def edit(draft_id):
    draft = get_draft(draft_id)
    if draft is None or draft["status"] != "DRAFT":
        return redirect(url_for("index", error="only DRAFT emails can be edited"))
    return render_template("edit.html", draft=draft, subject=draft["subject"], body=draft["body"],
                           reviewer=request.cookies.get("reviewer", ""), reason="", error="")


@app.post("/drafts/<int:draft_id>/edit")
def save_edit(draft_id):
    draft = get_draft(draft_id)
    if draft is None:
        return redirect(url_for("index", error="this draft does not exist"))
    reviewer = request.form.get("reviewer", "").strip()
    subject = request.form.get("subject", "").strip()
    body = request.form.get("body", "").replace("\r\n", "\n").strip()
    reason = request.form.get("reason", "").strip()
    try:
        edit_and_approve(draft_id, reviewer, subject, body, reason)
    except ValueError as error:
        return render_template("edit.html", draft=draft, subject=subject, body=body, reviewer=reviewer,
                               reason=reason, error=str(error))
    return go_to_list("DRAFT", reviewer, message=f"{draft['company']} edited and approved")


@app.post("/drafts/<int:draft_id>/send")
def send_draft(draft_id):
    reviewer = request.form.get("reviewer", "").strip()
    try:
        send_and_log(draft_id, reviewer)
    except (ValueError, CRMDownError) as error:
        return go_to_list("APPROVED", reviewer, error=str(error))
    draft = get_draft(draft_id)
    return go_to_list("APPROVED", reviewer, message=f"{draft['company']} sent (mock) and logged in the CRM")


@app.post("/api/drafts/<int:draft_id>/send")
def api_send(draft_id):
    data = request.get_json(silent=True) or {}
    reviewer = data.get("reviewer", "")
    try:
        crm_id = send_and_log(draft_id, reviewer)
    except CRMDownError as error:
        return jsonify({"sent": False, "error": str(error)}), 503
    except ValueError as error:
        return jsonify({"sent": False, "error": str(error)}), 403
    return jsonify({"sent": True, "crm_id": crm_id}), 200


if __name__ == "__main__":
    app.run()
