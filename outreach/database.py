import json
import os
import sqlite3
from datetime import datetime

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
    conn.execute("""CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT,
        created_at TEXT,
        step TEXT,
        detail TEXT)""")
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
    conn.execute("DELETE FROM drafts WHERE run_id = ?", (run_id,))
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
        draft = dict(row)
        draft["personalisation_points"] = json.loads(draft["personalisation_points"])
        draft["problems"] = json.loads(draft["problems"])
        drafts.append(draft)
    return drafts
