import os
import shutil

from flask import Flask, jsonify, redirect, render_template, request, url_for

from outreach import prospects
from outreach.approval import STATUSES, approve, edit_and_approve, list_drafts, reject
from outreach.crm import CRMDownError, send_and_log
from outreach.database import count_by_status, get_draft, latest_run_id
from outreach.guardrail import check_csv_file

app = Flask(__name__)


def back(status="DRAFT", message="", error=""):
    return redirect(url_for("index", status=status, message=message, error=error))


@app.get("/")
def index():
    status = request.args.get("status", "DRAFT")
    run_id = latest_run_id()
    return render_template("drafts.html", run_id=run_id, status=status, statuses=STATUSES,
                           drafts=list_drafts(status, run_id), counts=count_by_status(run_id),
                           message=request.args.get("message"), error=request.args.get("error"))


@app.post("/upload")
def upload():
    file = request.files.get("csv_file")
    if file is None or not file.filename.lower().endswith(".csv"):
        return back(error="please choose a .csv file")
    check_path = os.path.join("data", "upload_check.csv")
    file.save(check_path)
    problem = check_csv_file(check_path)
    if problem is not None:
        os.remove(check_path)
        return back(error=f"the input guard blocked {file.filename}: {problem}")
    try:
        shutil.copyfile(check_path, prospects.PROSPECTS_FILE)
    except PermissionError:
        return back(error="data/prospects.csv is open in another program (like Excel). Close it and upload again.")
    finally:
        os.remove(check_path)
    valid, invalid = prospects.load_prospects(prospects.PROSPECTS_FILE)
    return back(message=f"Uploaded {file.filename}: {len(valid)} prospects, {len(invalid)} invalid rows skipped. "
                        "Now run python -m outreach.research")


@app.post("/drafts/<int:draft_id>/decide")
def decide(draft_id):
    reviewer = request.form.get("reviewer", "")
    reason = request.form.get("reason", "")
    try:
        if request.form.get("action") == "reject":
            draft = reject(draft_id, reviewer, reason)
        else:
            draft = approve(draft_id, reviewer, reason)
    except ValueError as error:
        return back(error=str(error))
    return back(message=f"Saved your decision for {draft['company']}")


@app.route("/drafts/<int:draft_id>/edit", methods=["GET", "POST"])
def edit(draft_id):
    draft = get_draft(draft_id)
    if draft is None or draft["status"] != "DRAFT":
        return back(error="only DRAFT emails can be edited")
    if request.method == "GET":
        return render_template("edit.html", draft=draft, error="")
    draft["subject"] = request.form.get("subject", "").strip()
    draft["body"] = request.form.get("body", "").replace("\r\n", "\n").strip()
    try:
        edit_and_approve(draft_id, request.form.get("reviewer", ""), draft["subject"], draft["body"],
                         request.form.get("reason", ""))
    except ValueError as error:
        return render_template("edit.html", draft=draft, error=str(error))
    return back(message=f"{draft['company']} edited and approved")


@app.post("/drafts/<int:draft_id>/send")
def send_draft(draft_id):
    try:
        send_and_log(draft_id, request.form.get("reviewer", ""))
    except (ValueError, CRMDownError) as error:
        return back("APPROVED", error=str(error))
    return back("APPROVED", message="Sent (mock) and logged in the CRM")


@app.post("/api/drafts/<int:draft_id>/send")
def api_send(draft_id):
    data = request.get_json(silent=True) or {}
    try:
        crm_id = send_and_log(draft_id, data.get("reviewer"))
    except CRMDownError as error:
        return jsonify({"sent": False, "error": str(error)}), 503
    except ValueError as error:
        return jsonify({"sent": False, "error": str(error)}), 403
    return jsonify({"sent": True, "crm_id": crm_id})


if __name__ == "__main__":
    app.run()
