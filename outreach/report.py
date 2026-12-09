import os
import sys
from datetime import datetime

from outreach import audit
from outreach.audit import get_audit
from outreach.database import get_crm_activities, get_decisions, get_drafts, get_research, latest_run_id


def seconds_between(first, last):
    return (datetime.fromisoformat(last) - datetime.fromisoformat(first)).total_seconds()


def summary_rows(run_id):
    steps = get_audit(run_id)
    research = get_research(run_id)
    drafts = get_drafts(run_id)

    tokens = 0
    cost = 0.0
    llm_calls = 0
    guard_blocks = 0
    research_end = steps[0]["timestamp"]
    draft_times = []
    for step in steps:
        tokens = tokens + step["tokens"]
        if step["action"] == "llm_write_email":
            llm_calls = llm_calls + 1
            cost = cost + step["observation"].get("cost_usd", 0)
        if step["step"] == "guard" and step["observation"].get("blocked"):
            guard_blocks = guard_blocks + 1
        if step["action"] == "finish_run":
            research_end = step["timestamp"]
        if step["step"] == "draft" or step["action"] in ["injection_guard", "output_guard"]:
            draft_times.append(step["timestamp"])

    researched = 0
    for row in research:
        if row["status"] == "researched":
            researched = researched + 1

    blocked = 0
    no_research = 0
    actions = {"approved": 0, "edited and approved": 0, "rejected": 0, "sent": 0}
    for draft in drafts:
        if draft["status"] == "BLOCKED":
            blocked = blocked + 1
        if draft["status"] == "NO_RESEARCH":
            no_research = no_research + 1
        for decision in get_decisions(draft["id"]):
            actions[decision["action"]] = actions[decision["action"]] + 1

    return [
        ("Run id", run_id),
        ("Prospects", len(research)),
        ("Researched", f"{researched} ({len(research) - researched} no result)"),
        ("Research time", f"{seconds_between(steps[0]['timestamp'], research_end):.0f} s"),
        ("Drafting time", f"{seconds_between(draft_times[0], draft_times[-1]):.0f} s" if draft_times else "0 s"),
        ("Total time (with human review)", f"{seconds_between(steps[0]['timestamp'], steps[-1]['timestamp']):.0f} s"),
        ("LLM calls", llm_calls),
        ("Tokens", tokens),
        ("Cost (USD)", f"${cost:.4f}"),
        ("Drafts written", len(drafts) - blocked - no_research),
        ("Drafts blocked by guards", blocked),
        ("Guard events", guard_blocks),
        ("Approved", actions["approved"]),
        ("Edited and approved", actions["edited and approved"]),
        ("Rejected", actions["rejected"]),
        ("Sent (mock)", actions["sent"]),
        ("CRM rows", len(get_crm_activities(run_id))),
        ("Audit steps", len(steps)),
    ]


def main(run_id=None):
    if run_id is None:
        run_id = latest_run_id()
    if run_id is None or len(get_audit(run_id)) == 0:
        print("No run found. Run python -m outreach.research first.")
        return None

    lines = [f"# Run summary ({run_id})", "", "| Metric | Value |", "|---|---|"]
    for name, value in summary_rows(run_id):
        lines.append(f"| {name} | {value} |")
    text = "\n".join(lines) + "\n"
    print(text)

    os.makedirs(audit.RESULTS_FOLDER, exist_ok=True)
    path = os.path.join(audit.RESULTS_FOLDER, f"run_summary_{run_id}.md")
    with open(path, "w", encoding="utf-8") as file:
        file.write(text)
    print(f"Saved {path}")
    return text


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(sys.argv[1])
    else:
        main()
