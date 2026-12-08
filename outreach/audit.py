import json
import re
import sys

from outreach.database import connect, now


def mask(text):
    return re.sub(r"[A-Za-z0-9._%+-]+@", "***@", text)


def log_step(run_id, step, detail):
    conn = connect()
    conn.execute("INSERT INTO audit_log (run_id, created_at, step, detail) VALUES (?, ?, ?, ?)",
                 (run_id, now(), step, mask(json.dumps(detail))))
    conn.commit()
    conn.close()


def get_audit(run_id):
    conn = connect()
    rows = conn.execute("SELECT * FROM audit_log WHERE run_id = ? ORDER BY id", (run_id,)).fetchall()
    conn.close()
    steps = []
    for row in rows:
        step = dict(row)
        step["detail"] = json.loads(step["detail"])
        steps.append(step)
    return steps


def main(run_id):
    steps = get_audit(run_id)
    print(f"Audit trail for {run_id}: {len(steps)} steps")
    for step in steps:
        print(f"{step['created_at']}  {step['step']:<16} {step['detail']}")


if __name__ == "__main__":
    main(sys.argv[1])
