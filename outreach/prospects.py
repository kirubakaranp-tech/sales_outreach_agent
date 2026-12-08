import csv
import os
import re

PROSPECTS_FILE = os.path.join("data", "prospects.csv")
REQUIRED_FIELDS = ["company", "contact_name", "email", "industry", "size"]
EMAIL_PATTERN = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"


def check_row(row):
    for field in REQUIRED_FIELDS:
        if not row.get(field, "").strip():
            return f"missing {field}"
    if not re.match(EMAIL_PATTERN, row["email"].strip()):
        return f"invalid email: {row['email']}"
    if not row["size"].strip().isdigit():
        return f"size must be a number: {row['size']}"
    return None


def load_prospects(path=PROSPECTS_FILE):
    prospects = []
    invalid = []
    with open(path, encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        for field in REQUIRED_FIELDS:
            if field not in (reader.fieldnames or []):
                raise ValueError(f"the column {field} is missing in {path}")

        row_number = 1
        for row in reader:
            row_number = row_number + 1
            problem = check_row(row)
            if problem:
                invalid.append({"row": row_number, "problem": problem, "data": row})
                continue
            prospects.append({
                "company": row["company"].strip(),
                "contact_name": row["contact_name"].strip(),
                "email": row["email"].strip(),
                "industry": row["industry"].strip(),
                "size": int(row["size"]),
            })
    return prospects, invalid


def main():
    prospects, invalid = load_prospects()
    for row in invalid:
        print(f"Invalid row {row['row']}: {row['problem']} -> {row['data']}")
    print(f"Loaded {len(prospects)} prospects ({len(invalid)} invalid row skipped)")
    return prospects, invalid


if __name__ == "__main__":
    main()
