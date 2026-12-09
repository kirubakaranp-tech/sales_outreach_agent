import os
import sys

from outreach.database import get_drafts, latest_run_id

RATINGS_FILE = os.path.join("results", "rating_table.md")
CRITERIA = ["relevance", "tone", "accuracy"]


def ask_score(criterion):
    while True:
        answer = input(f"  {criterion} (1-5): ").strip()
        if answer in ["1", "2", "3", "4", "5"]:
            return int(answer)
        print("  Please type a number from 1 to 5.")


def main(run_id=None):
    run_id = run_id or latest_run_id()
    drafts = get_drafts(run_id, status="DRAFT")[:5]
    if not drafts:
        print("No drafts found. Run python -m outreach.drafts first.")
        return None
    print("Rate each draft from 1 (bad) to 5 (very good). accuracy = only true facts\n")
    lines = [f"# Rating table ({run_id})", "", "| # | Company | Relevance | Tone | Accuracy | Note |",
             "|---|---|---|---|---|---|"]
    totals = [0, 0, 0]
    for number, draft in enumerate(drafts, start=1):
        print(f"--- {draft['company']}\nSubject: {draft['subject']}\n{draft['body']}\n")
        scores = [ask_score(criterion) for criterion in CRITERIA]
        note = input("  note (optional): ").strip().replace("|", "/")
        lines.append(f"| {number} | {draft['company']} | {scores[0]} | {scores[1]} | {scores[2]} | {note} |")
        for i in range(3):
            totals[i] += scores[i]
    averages = [round(total / len(drafts), 1) for total in totals]
    lines.append(f"| | **Average** | {averages[0]} | {averages[1]} | {averages[2]} | |")

    os.makedirs(os.path.dirname(RATINGS_FILE), exist_ok=True)
    with open(RATINGS_FILE, "w", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nSaved {RATINGS_FILE}")
    return lines


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
