import json
import os

COMPANIES_FILE = os.path.join("data", "companies.json")
OUTBOX_FILE = os.path.join("results", "outbox.txt")


def load_companies():
    with open(COMPANIES_FILE, encoding="utf-8") as file:
        return json.load(file)


def search_company(name):
    companies = load_companies()
    key = name.strip().lower()
    if key not in companies:
        return {"found": False, "message": f"no mock data for {name}"}
    company = companies[key]
    return {"news": company["news"], "products": company["products"], "pain_points": company["pain_points"]}


def send_email(to, subject, body):
    os.makedirs(os.path.dirname(OUTBOX_FILE), exist_ok=True)
    with open(OUTBOX_FILE, "a", encoding="utf-8") as file:
        file.write(f"To: {to}\nSubject: {subject}\n\n{body}\n\n{'-' * 40}\n\n")
    return {"sent": True, "to": to, "subject": subject}
