import json
import os
import sqlite3
from datetime import datetime, timedelta

DB_FILE = os.path.join("data", "outreach.db")

TABLES = """
CREATE TABLE IF NOT EXISTS runs (run_id TEXT PRIMARY KEY, started_at TEXT, finished_at TEXT, researched INTEGER,
    no_result INTEGER);
CREATE TABLE IF NOT EXISTS user_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT, run_id TEXT, started_at TEXT);
CREATE TABLE IF NOT EXISTS research (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, company TEXT,
    contact_name TEXT, email TEXT, status TEXT, notes TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS drafts (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, company TEXT,
    contact_name TEXT, email TEXT, subject TEXT, body TEXT, personalisation_points TEXT, status TEXT,
    problems TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS decisions (id INTEGER PRIMARY KEY AUTOINCREMENT, draft_id INTEGER, run_id TEXT,
    company TEXT, action TEXT, status TEXT, reviewer TEXT, reason TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS crm_activities (id INTEGER PRIMARY KEY AUTOINCREMENT, prospect_id TEXT,
    email_subject TEXT, body TEXT, sent_at TEXT, run_id TEXT, UNIQUE (run_id, prospect_id));
CREATE TABLE IF NOT EXISTS audit_trail (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, timestamp TEXT,
    step TEXT, thought TEXT, action TEXT, action_input TEXT, observation TEXT, tokens INTEGER);
"""

DRAFT_SQL = ("SELECT drafts.*, research.notes FROM drafts LEFT JOIN research "
             "ON research.run_id = drafts.run_id AND research.company = drafts.company ")


def now():
    return datetime.now().isoformat(timespec="seconds")


def connect():
    os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.executescript(TABLES)
    return conn


def execute(sql, params=()):
    conn = connect()
    cursor = conn.execute(sql, params)
    conn.commit()
    conn.close()
    return cursor


def fetch(sql, params=()):
    conn = connect()
    rows = [dict(row) for row in conn.execute(sql, params).fetchall()]
    conn.close()
    return rows


def start_run():
    year = datetime.now().year
    count = len(fetch("SELECT run_id FROM runs WHERE run_id LIKE ?", (f"run_{year}_%",)))
    run_id = f"run_{year}_{count + 1:03d}"
    execute("INSERT INTO runs (run_id, started_at) VALUES (?, ?)", (run_id, now()))
    return run_id


def finish_run(run_id, researched, no_result):
    execute("UPDATE runs SET finished_at = ?, researched = ?, no_result = ? WHERE run_id = ?",
            (now(), researched, no_result, run_id))


def latest_run_id():
    rows = fetch("SELECT run_id FROM runs WHERE finished_at IS NOT NULL ORDER BY started_at DESC, run_id DESC")
    if len(rows) == 0:
        return None
    return rows[0]["run_id"]


def save_user_run(user, run_id):
    execute("INSERT INTO user_runs (user, run_id, started_at) VALUES (?, ?, ?)", (user, run_id, now()))


def count_recent_runs(user, minutes):
    since = (datetime.now() - timedelta(minutes=minutes)).isoformat(timespec="seconds")
    return len(fetch("SELECT id FROM user_runs WHERE user = ? AND started_at > ?", (user, since)))


def save_research(run_id, prospect, status, notes):
    execute("INSERT INTO research (run_id, company, contact_name, email, status, notes, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (run_id, prospect["company"], prospect["contact_name"], prospect["email"], status, notes, now()))


def get_research(run_id):
    return fetch("SELECT * FROM research WHERE run_id = ? ORDER BY id", (run_id,))


def save_draft(run_id, prospect, draft, status, problems):
    subject, body, points = "", "", []
    if draft is not None:
        subject, body, points = draft.subject, draft.body, draft.personalisation_points
    execute("INSERT INTO drafts (run_id, company, contact_name, email, subject, body, personalisation_points, "
            "status, problems, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (run_id, prospect["company"], prospect["contact_name"], prospect["email"], subject, body,
             json.dumps(points), status, json.dumps(problems), now()))


def read_drafts(where, params):
    drafts = fetch(DRAFT_SQL + where + " ORDER BY drafts.id", params)
    for draft in drafts:
        draft["personalisation_points"] = json.loads(draft["personalisation_points"])
        draft["problems"] = json.loads(draft["problems"])
    return drafts


def get_drafts(run_id, status=None):
    if status is None:
        return read_drafts("WHERE drafts.run_id = ?", (run_id,))
    return read_drafts("WHERE drafts.run_id = ? AND drafts.status = ?", (run_id, status))


def get_draft(draft_id):
    drafts = read_drafts("WHERE drafts.id = ?", (draft_id,))
    if len(drafts) == 0:
        return None
    return drafts[0]


def count_by_status(run_id):
    counts = {}
    for row in fetch("SELECT status, COUNT(*) AS total FROM drafts WHERE run_id = ? GROUP BY status", (run_id,)):
        counts[row["status"]] = row["total"]
    return counts


def delete_drafts(run_id):
    execute("DELETE FROM drafts WHERE run_id = ? AND status IN ('DRAFT', 'BLOCKED', 'NO_RESEARCH')", (run_id,))


def update_email(draft_id, subject, body):
    execute("UPDATE drafts SET subject = ?, body = ? WHERE id = ?", (subject, body, draft_id))


def save_decision(draft, action, status, reviewer, reason):
    conn = connect()
    conn.execute("UPDATE drafts SET status = ? WHERE id = ?", (status, draft["id"]))
    conn.execute("INSERT INTO decisions (draft_id, run_id, company, action, status, reviewer, reason, created_at) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                 (draft["id"], draft["run_id"], draft["company"], action, status, reviewer, reason, now()))
    conn.commit()
    conn.close()


def get_decisions(draft_id):
    return fetch("SELECT * FROM decisions WHERE draft_id = ? ORDER BY id", (draft_id,))


def save_crm_activity(prospect_id, subject, body, run_id):
    cursor = execute("INSERT OR IGNORE INTO crm_activities (prospect_id, email_subject, body, sent_at, run_id) "
                     "VALUES (?, ?, ?, ?, ?)", (prospect_id, subject, body, now(), run_id))
    if cursor.rowcount == 0:
        return None
    return cursor.lastrowid


def get_crm_activities(run_id):
    return fetch("SELECT * FROM crm_activities WHERE run_id = ? ORDER BY id", (run_id,))


def get_crm_activity(run_id, prospect_id):
    rows = fetch("SELECT * FROM crm_activities WHERE run_id = ? AND prospect_id = ?", (run_id, prospect_id))
    if len(rows) == 0:
        return None
    return rows[0]
