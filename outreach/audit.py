import json
import os
import re
import sys

from outreach.database import execute, fetch, latest_run_id, now
from outreach.guardrail import PHONE_PATTERN

RESULTS_FOLDER = "results"


def mask(text):
    text = re.sub(r"[A-Za-z0-9._%+-]+@", "***@", text)
    return re.sub(PHONE_PATTERN, "***phone***", text)


def log_step(run_id, step, thought, action, action_input, observation, tokens=0):
    execute("INSERT INTO audit_trail (run_id, timestamp, step, thought, action, action_input, observation, tokens) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (run_id, now(), step, thought, action, mask(json.dumps(action_input)), mask(json.dumps(observation)),
             tokens))


def get_audit(run_id):
    steps = fetch("SELECT * FROM audit_trail WHERE run_id = ? ORDER BY id", (run_id,))
    for step in steps:
        step["action_input"] = json.loads(step["action_input"])
        step["observation"] = json.loads(step["observation"])
    return steps


def main(run_id=None):
    run_id = run_id or latest_run_id()
    steps = get_audit(run_id)
    if len(steps) == 0:
        print("No audit steps found. Run python -m outreach.research first.")
        return None
    tokens = sum(step["tokens"] for step in steps)
    print(f"Audit trail for {run_id} - steps: {len(steps)}, tokens: {tokens}")
    for number, step in enumerate(steps, start=1):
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
    main(sys.argv[1] if len(sys.argv) > 1 else None)
