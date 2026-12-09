import os
import sys
from datetime import datetime

from outreach import audit
from outreach.database import get_crm_activities, get_decisions, get_drafts, get_research, latest_run_id


def seconds(first, last):
    return round((datetime.fromisoformat(last) - datetime.fromisoformat(first)).total_seconds())


def main(run_id=None):
    run_id = run_id or latest_run_id()
    steps = audit.get_audit(run_id)
    if len(steps) == 0:
        print("No run found. Run python -m outreach.research first.")
        return None

    research = get_research(run_id)
    drafts = get_drafts(run_id)
    research_end = steps[0]["timestamp"]
    for step in steps:
        if step["action"] == "finish_run":
            research_end = step["timestamp"]
    statuses = [draft["status"] for draft in drafts]
    actions = []
    for draft in drafts:
        actions += [decision["action"] for decision in get_decisions(draft["id"])]

    rows = [
        ("Run id", run_id),
        ("Prospects", len(research)),
        ("Researched", len([row for row in research if row["status"] == "researched"])),
        ("Research time", f"{seconds(steps[0]['timestamp'], research_end)} s"),
        ("Total time (with human review)", f"{seconds(steps[0]['timestamp'], steps[-1]['timestamp'])} s"),
        ("LLM calls", len([step for step in steps if step["tokens"] > 0])),
        ("Tokens", sum(step["tokens"] for step in steps)),
        ("Cost (USD)", f"${sum(step['observation'].get('cost_usd', 0) for step in steps):.4f}"),
        ("Drafts written", len(drafts) - statuses.count("BLOCKED") - statuses.count("NO_RESEARCH")),
        ("Drafts blocked by guards", statuses.count("BLOCKED")),
        ("Approved", actions.count("approved")),
        ("Edited and approved", actions.count("edited and approved")),
        ("Rejected", actions.count("rejected")),
        ("Sent (mock)", actions.count("sent")),
        ("CRM rows", len(get_crm_activities(run_id))),
    ]
    text = f"# Run summary ({run_id})\n\n| Metric | Value |\n|---|---|\n"
    for name, value in rows:
        text += f"| {name} | {value} |\n"
    print(text)

    os.makedirs(audit.RESULTS_FOLDER, exist_ok=True)
    path = os.path.join(audit.RESULTS_FOLDER, f"run_summary_{run_id}.md")
    with open(path, "w", encoding="utf-8") as file:
        file.write(text)
    print(f"Saved {path}")
    return text


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
