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


def main(run_id=None, count=5):
    if run_id is None:
        run_id = latest_run_id()
    drafts = get_drafts(run_id, status="DRAFT")[:count]
    if not drafts:
        print("No drafts found. Run python -m outreach.drafts first.")
        return None

    print("Rate each draft from 1 (bad) to 5 (very good).")
    print("relevance = fits this company, tone = friendly and professional, accuracy = only true facts\n")
    rows = []
    for draft in drafts:
        print(f"--- {draft['company']} ({draft['contact_name']})")
        print(f"Subject: {draft['subject']}\n{draft['body']}\n")
        scores = {}
        for criterion in CRITERIA:
            scores[criterion] = ask_score(criterion)
        note = input("  note (optional): ").strip().replace("|", "/")
        rows.append({"company": draft["company"], "scores": scores, "note": note})

    lines = [f"# Rating table ({run_id})", "", "| # | Company | Relevance | Tone | Accuracy | Note |",
             "|---|---|---|---|---|---|"]
    totals = {"relevance": 0, "tone": 0, "accuracy": 0}
    number = 0
    for row in rows:
        number = number + 1
        scores = row["scores"]
        lines.append(f"| {number} | {row['company']} | {scores['relevance']} | {scores['tone']} | "
                     f"{scores['accuracy']} | {row['note']} |")
        for criterion in CRITERIA:
            totals[criterion] = totals[criterion] + scores[criterion]
    averages = []
    for criterion in CRITERIA:
        averages.append(str(round(totals[criterion] / len(rows), 1)))
    lines.append(f"| | **Average** | {averages[0]} | {averages[1]} | {averages[2]} | |")

    os.makedirs(os.path.dirname(RATINGS_FILE), exist_ok=True)
    with open(RATINGS_FILE, "w", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nSaved {RATINGS_FILE}")
    return rows


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(sys.argv[1])
    else:
        main()
