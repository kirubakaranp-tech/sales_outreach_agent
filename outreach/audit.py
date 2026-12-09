import json
import os
import re
import sys

from outreach.database import connect, latest_run_id, now
from outreach.guardrail import PHONE_PATTERN

RESULTS_FOLDER = "results"


def mask(text):
    text = re.sub(r"[A-Za-z0-9._%+-]+@", "***@", text)
    return re.sub(PHONE_PATTERN, "***phone***", text)


def log_step(run_id, step, thought, action, action_input, observation, tokens=0):
    conn = connect()
    conn.execute("INSERT INTO audit_trail (run_id, timestamp, step, thought, action, action_input, observation, "
                 "tokens) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                 (run_id, now(), step, thought, action, mask(json.dumps(action_input)),
                  mask(json.dumps(observation)), tokens))
    conn.commit()
    conn.close()


def get_audit(run_id):
    conn = connect()
    rows = conn.execute("SELECT * FROM audit_trail WHERE run_id = ? ORDER BY id", (run_id,)).fetchall()
    conn.close()
    steps = []
    for row in rows:
        step = dict(row)
        step["action_input"] = json.loads(step["action_input"])
        step["observation"] = json.loads(step["observation"])
        steps.append(step)
    return steps


def main(run_id=None):
    if run_id is None:
        run_id = latest_run_id()
    if run_id is None:
        print("No run found. Run python -m outreach.research first.")
        return None

    steps = get_audit(run_id)
    total_tokens = 0
    for step in steps:
        total_tokens = total_tokens + step["tokens"]
    print(f"Audit trail for {run_id} - steps: {len(steps)}, tokens: {total_tokens}")

    number = 0
    for step in steps:
        number = number + 1
        print(f"{number}. {step['timestamp']} | {step['step']} | {step['action']} | tokens: {step['tokens']}")
        print(f"   thought: {step['thought']}")
        print(f"   action_input: {json.dumps(step['action_input'])}")
        print(f"   observation: {json.dumps(step['observation'])}")

    os.makedirs(RESULTS_FOLDER, exist_ok=True)
    path = os.path.join(RESULTS_FOLDER, f"audit_{run_id}.json")
    with open(path, "w", encoding="utf-8") as file:
        json.dump(steps, file, indent=2)
    print(f"Saved the audit trail in {path}")
    return steps


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(sys.argv[1])
    else:
        main()
