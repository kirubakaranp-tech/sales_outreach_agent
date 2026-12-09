import json
import os
import sqlite3
from datetime import datetime, timedelta

DB_FILE = os.path.join("data", "outreach.db")


def now():
    return datetime.now().isoformat(timespec="seconds")


def connect():
    os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS runs (
        run_id TEXT PRIMARY KEY,
        started_at TEXT,
        finished_at TEXT,
        researched INTEGER,
        no_result INTEGER)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS research (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT,
        company TEXT,
        contact_name TEXT,
        email TEXT,
        status TEXT,
        notes TEXT,
        created_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS audit_trail (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT,
        timestamp TEXT,
        step TEXT,
        thought TEXT,
        action TEXT,
        action_input TEXT,
        observation TEXT,
        tokens INTEGER)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS user_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user TEXT,
        run_id TEXT,
        started_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS drafts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT,
        company TEXT,
        contact_name TEXT,
        email TEXT,
        subject TEXT,
        body TEXT,
        personalisation_points TEXT,
        status TEXT,
        problems TEXT,
        created_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS decisions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        draft_id INTEGER,
        run_id TEXT,
        company TEXT,
        action TEXT,
        status TEXT,
        reviewer TEXT,
        reason TEXT,
        created_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS crm_activities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        prospect_id TEXT,
        email_subject TEXT,
        body TEXT,
        sent_at TEXT,
        run_id TEXT,
        UNIQUE (run_id, prospect_id))""")
    return conn


def start_run():
    year = datetime.now().year
    conn = connect()
    count = conn.execute("SELECT COUNT(*) FROM runs WHERE run_id LIKE ?", (f"run_{year}_%",)).fetchone()[0]
    run_id = f"run_{year}_{count + 1:03d}"
    conn.execute("INSERT INTO runs (run_id, started_at) VALUES (?, ?)", (run_id, now()))
    conn.commit()
    conn.close()
    return run_id


def finish_run(run_id, researched, no_result):
    conn = connect()
    conn.execute("UPDATE runs SET finished_at = ?, researched = ?, no_result = ? WHERE run_id = ?",
                 (now(), researched, no_result, run_id))
    conn.commit()
    conn.close()


def save_research(run_id, prospect, status, notes):
    conn = connect()
    conn.execute("INSERT INTO research (run_id, company, contact_name, email, status, notes, created_at) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?)",
                 (run_id, prospect["company"], prospect["contact_name"], prospect["email"], status, notes, now()))
    conn.commit()
    conn.close()


def get_research(run_id):
    conn = connect()
    rows = conn.execute("SELECT * FROM research WHERE run_id = ? ORDER BY id", (run_id,)).fetchall()
    conn.close()
    research = []
    for row in rows:
        research.append(dict(row))
    return research


def latest_run_id():
    conn = connect()
    row = conn.execute("SELECT run_id FROM runs WHERE finished_at IS NOT NULL "
                       "ORDER BY started_at DESC, run_id DESC LIMIT 1").fetchone()
    conn.close()
    if row is None:
        return None
    return row["run_id"]


def delete_drafts(run_id):
    conn = connect()
    conn.execute("DELETE FROM drafts WHERE run_id = ? AND status IN ('DRAFT', 'BLOCKED', 'NO_RESEARCH')", (run_id,))
    conn.commit()
    conn.close()


def save_draft(run_id, prospect, draft, status, problems):
    subject = ""
    body = ""
    points = []
    if draft is not None:
        subject = draft.subject
        body = draft.body
        points = draft.personalisation_points
    conn = connect()
    conn.execute("INSERT INTO drafts (run_id, company, contact_name, email, subject, body, personalisation_points, "
                 "status, problems, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (run_id, prospect["company"], prospect["contact_name"], prospect["email"], subject, body,
                  json.dumps(points), status, json.dumps(problems), now()))
    conn.commit()
    conn.close()


def to_draft(row):
    draft = dict(row)
    draft["personalisation_points"] = json.loads(draft["personalisation_points"])
    draft["problems"] = json.loads(draft["problems"])
    return draft


def get_drafts(run_id, status=None):
    conn = connect()
    if status is None:
        rows = conn.execute("SELECT * FROM drafts WHERE run_id = ? ORDER BY id", (run_id,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM drafts WHERE run_id = ? AND status = ? ORDER BY id",
                            (run_id, status)).fetchall()
    conn.close()
    drafts = []
    for row in rows:
        drafts.append(to_draft(row))
    return drafts


def get_draft(draft_id):
    conn = connect()
    row = conn.execute("SELECT drafts.*, research.notes FROM drafts LEFT JOIN research "
                       "ON research.run_id = drafts.run_id AND research.company = drafts.company "
                       "WHERE drafts.id = ?", (draft_id,)).fetchone()
    conn.close()
    if row is None:
        return None
    return to_draft(row)


def get_drafts_by_status(run_id, status):
    conn = connect()
    rows = conn.execute("SELECT drafts.*, research.notes FROM drafts LEFT JOIN research "
                        "ON research.run_id = drafts.run_id AND research.company = drafts.company "
                        "WHERE drafts.run_id = ? AND drafts.status = ? ORDER BY drafts.id", (run_id, status)).fetchall()
    conn.close()
    drafts = []
    for row in rows:
        drafts.append(to_draft(row))
    return drafts


def count_by_status(run_id):
    conn = connect()
    rows = conn.execute("SELECT status, COUNT(*) AS total FROM drafts WHERE run_id = ? GROUP BY status",
                        (run_id,)).fetchall()
    conn.close()
    counts = {}
    for row in rows:
        counts[row["status"]] = row["total"]
    return counts


def update_email(draft_id, subject, body):
    conn = connect()
    conn.execute("UPDATE drafts SET subject = ?, body = ? WHERE id = ?", (subject, body, draft_id))
    conn.commit()
    conn.close()


def save_decision(draft, action, status, reviewer, reason):
    conn = connect()
    conn.execute("UPDATE drafts SET status = ? WHERE id = ?", (status, draft["id"]))
    conn.execute("INSERT INTO decisions (draft_id, run_id, company, action, status, reviewer, reason, created_at) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                 (draft["id"], draft["run_id"], draft["company"], action, status, reviewer, reason, now()))
    conn.commit()
    conn.close()


def get_decisions(draft_id):
    conn = connect()
    rows = conn.execute("SELECT * FROM decisions WHERE draft_id = ? ORDER BY id", (draft_id,)).fetchall()
    conn.close()
    decisions = []
    for row in rows:
        decisions.append(dict(row))
    return decisions


def save_crm_activity(prospect_id, subject, body, run_id):
    conn = connect()
    cursor = conn.execute("INSERT OR IGNORE INTO crm_activities (prospect_id, email_subject, body, sent_at, run_id) "
                          "VALUES (?, ?, ?, ?, ?)", (prospect_id, subject, body, now(), run_id))
    conn.commit()
    crm_id = None
    if cursor.rowcount == 1:
        crm_id = cursor.lastrowid
    conn.close()
    return crm_id


def get_crm_activity(run_id, prospect_id):
    conn = connect()
    row = conn.execute("SELECT * FROM crm_activities WHERE run_id = ? AND prospect_id = ?",
                       (run_id, prospect_id)).fetchone()
    conn.close()
    if row is None:
        return None
    return dict(row)


def get_crm_activities(run_id):
    conn = connect()
    rows = conn.execute("SELECT * FROM crm_activities WHERE run_id = ? ORDER BY id", (run_id,)).fetchall()
    conn.close()
    activities = []
    for row in rows:
        activities.append(dict(row))
    return activities


def save_user_run(user, run_id):
    conn = connect()
    conn.execute("INSERT INTO user_runs (user, run_id, started_at) VALUES (?, ?, ?)", (user, run_id, now()))
    conn.commit()
    conn.close()


def count_recent_runs(user, minutes):
    since = (datetime.now() - timedelta(minutes=minutes)).isoformat(timespec="seconds")
    conn = connect()
    row = conn.execute("SELECT COUNT(*) AS total FROM user_runs WHERE user = ? AND started_at > ?",
                       (user, since)).fetchone()
    conn.close()
    return row["total"]
